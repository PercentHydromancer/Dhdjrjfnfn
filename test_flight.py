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
        self.now = 103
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
        self.now = 103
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
            self.now = 106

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
