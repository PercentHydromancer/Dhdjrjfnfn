from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from demo import Demo
from game import GiftBattle
from menu import keyboard


class FlightTest(TestCase):
    def setUp(self):
        self.now = 100
        self.g = GiftBattle(":memory:", lambda: self.now)
        self.addCleanup(self.g.db.close)
        self.g.credit_confirmed(1, 100, "test")

    def launch(self, draw=0):
        with patch("crash.secrets.randbelow", return_value=draw):
            text = self.g.execute(1, "/crash 20 200", "go")
            self.assertEqual(self.g.execute(1, "/crash 20 200", "go"), text)
        self.assertEqual(self.g.balance(1), 80)
        self.assertNotIn("ceiling", self.g.flight(1))

    def test_manual(self):
        self.launch()
        self.g.execute(1, "/take 1", "early")
        self.g.execute(2, "/take 1", "other")
        self.g.execute(1, "/crash 10 150", "again")
        self.assertEqual(self.g.balance(1), 80)
        self.now = 115.6
        self.g.execute(1, "/take 1", "take")
        self.g.execute(1, "/take 1", "repeat")
        self.assertEqual(self.g.balance(1), 106)
        self.assertEqual(self.g.stats(1)["rounds"], 1)
        self.assertEqual(self.g.flight(1)["stop"], 134)

    def test_late_cashout_and_exact_boundary(self):
        self.launch(499999)
        self.now = 120
        self.g.execute(1, "/take 1", "late")
        self.assertEqual(self.g.balance(1), 120)
        self.assertEqual(self.g.flight(1)["stop"], 200)
        self.assertEqual(self.g.stats(1)["rounds"], 1)

    def test_loss(self):
        self.launch(500000)
        self.now = 120
        self.g.expire()
        self.g.execute(1, "/take 1", "late")
        self.assertEqual(self.g.balance(1), 80)
        self.assertEqual(self.g.flight(1)["paid"], 0)
        self.assertEqual(self.g.stats(1)["rounds"], 1)

    def test_invalid_and_paused(self):
        for cmd in (
            "/crash 20",
            "/crash 0 200",
            "/crash 200 200",
            "/crash 20 100",
            "/crash abc 300",
        ):
            self.g.execute(1, cmd, cmd)
        self.assertEqual(self.g.balance(1), 100)
        self.launch()
        self.g.db.execute("INSERT INTO paused VALUES('crash')")
        self.now = 115.6
        self.g.execute(1, "/take 1", "collect")
        self.assertEqual(self.g.balance(1), 106)
        self.g.execute(1, "/crash 10 200", "pause")
        self.assertEqual(self.g.balance(1), 106)

    def test_racing_settlements(self):
        with TemporaryDirectory() as td:
            path = Path(td) / "test.sqlite"
            game = GiftBattle(path, lambda: self.now)
            game.credit_confirmed(1, 100, "seed")
            with patch("crash.secrets.randbelow", return_value=0):
                game.execute(1, "/crash 20 200", "start")
            self.now = 117

            def race(i):
                g = GiftBattle(path, lambda: self.now)
                try:
                    if i:
                        g.execute(1, "/take 1", f"req{i}")
                    else:
                        g.expire()
                finally:
                    g.db.close()

            with ThreadPoolExecutor(max_workers=3) as pool:
                list(pool.map(race, range(3)))
            self.assertEqual(game.balance(1), 120)
            self.assertEqual(game.stats(1)["rounds"], 1)
            game.db.close()

    def test_gift_upgrade_receipt(self):
        demo = Demo()
        self.addCleanup(demo.game.db.close)
        with patch("prizes.secrets.randbelow", return_value=0):
            initial = demo.send(1, "/case 1")["drop"]
            won = demo.send(1, "/upgrade 1 3")
        self.assertEqual(won["drop"]["cost"], initial["value"])
        self.assertEqual(won["drop"]["value"], 30)
        self.assertEqual(
            keyboard(demo.game, 1, "/upgrade 1 3", "demo:2")["inline_keyboard"][0][0][
                "callback_data"
            ],
            "/sell 2",
        )
        demo.send(1, "/sell 2")
        demo.send(1, "/sell 2")
        self.assertEqual(demo.game.balance(1), 110)

    def test_spectators_and_history(self):
        with patch("crash.secrets.randbelow", return_value=499999):
            initial = self.g.live_round(1)
            self.assertEqual(initial["people"], [])
            self.assertEqual(initial["history"], [])
            self.now = initial["start"] + 1
            spectator = self.g.live_round(2)
            self.assertEqual(spectator["phase"], "live")
            self.assertEqual(spectator["history"], [])
            self.assertNotIn("ceiling", str(spectator))
            self.now += 1
            self.assertEqual(self.g.live_round(2)["history"], [201])
            self.now += 2
            next_round = self.g.live_round(2)
            self.assertEqual(next_round["start"], initial["start"] + 15)
            self.assertEqual(next_round["phase"], "open")
            self.assertEqual(self.g.balance(1), 100)

    def test_same_launch_and_late_bet(self):
        from accounts import register

        register(self.g, {"id": 1, "username": "One"})
        register(self.g, {"id": 2, "username": "Two"})
        self.g.credit_confirmed(2, 100, "test2")
        self.launch(499999)
        self.g.execute(2, "/crash 11 0 115", "two")
        self.now = 115.2
        data = self.g.live_round(1)
        self.assertEqual(
            [(r["nick"], r["stake"]) for r in data["people"]], [("@One", 20), ("@Two", 11)]
        )
        self.assertEqual(data["start"], self.g.live_round(2)["start"])
        self.g.credit_confirmed(3, 100, "test3")
        self.g.execute(3, "/crash 25 0 115", "late")
        self.now = 119
        self.g.execute(3, "/crash 25 0 115", "stale")
        self.assertEqual(self.g.balance(3), 100)
        self.assertEqual(self.g.balance(1), 120)
        self.assertEqual(self.g.balance(2), 89)
        self.assertEqual(self.g.flight(2)["stop"], 201)

    def test_automatic_cap(self):
        with patch("crash.secrets.randbelow", return_value=0):
            self.g.execute(1, "/crash 10 0", "cap")
        self.now = 125
        data = self.g.live_round(1)
        self.assertTrue(data["capped"])
        self.assertEqual(data["flight"]["paid"], 1000)
        self.assertEqual(data["history"], [10000])

    def test_custom_upgrade(self):
        self.g.credit_confirmed(1, 100001, "large")
        with patch("prizes.secrets.randbelow", return_value=99) as rng:
            self.g.execute(1, "/boost 100001 2,35", "win")
            rng.assert_called_once_with(235002)
            self.assertEqual(self.g.balance(1), 235102)
            self.assertEqual(self.g.clip(1, "win"), "upgrade-2.35-1")
        with patch("prizes.secrets.randbelow", return_value=100):
            self.g.execute(1, "/boost 10 2.35", "loss")
        for value in ["1", "0", "NaN", "-1", "1.025", "1e4", "1.01"]:
            self.g.execute(1, "/boost 10 " + value, "bad" + value)
        self.assertEqual(self.g.balance(1), 235092)
