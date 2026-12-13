from unittest import TestCase
from unittest.mock import patch

from demo import Demo
from game import GiftBattle
from menu import keyboard


class ArenaTest(TestCase):
    def setUp(self):
        self.now = 100
        self.g = GiftBattle(":memory:", lambda: self.now)
        self.addCleanup(self.g.db.close)
        for u in (1, 2):
            self.g.credit_confirmed(u, 100, str(u))

    def test_set(self):
        g = self.g
        for _ in range(2):
            g.execute(1, "/case 4 3", "one")
        self.assertEqual((g.balance(1), len(g.held(1)), g.stats(1)["cases"]), (70, 3, 3))
        value = sum(x["value"] for x in g.held(1))
        self.assertIsNone(g.show(2, g.clip(1, "one")))
        g.execute(2, "/sellset 1", "bad")
        self.assertEqual(g.balance(2), 100)
        for a in ("sale", "sale2"):
            g.execute(1, "/sellset 1", a)
        self.assertEqual((g.balance(1), len(g.held(1))), (70 + value, 0))

    def test_rounds(self):
        g = self.g
        g.execute(1, "/versus 4 1", "a")
        with patch("arena.secrets.randbelow", side_effect=[0, 0, 99, 99]):
            g.execute(2, "/join 1", "b")
        g.execute(2, "/join 1", "c")
        self.assertEqual([g.balance(i) for i in (1, 2)], [70, 70])
        self.assertEqual([len(g.held(i)) for i in (1, 2)], [0, 4])
        self.assertEqual(g.stats(2), {"rounds": 1, "cases": 2, "wins": 1})
        self.assertIn("Батл #1", g.execute(1, "/result 1", "d"))
        self.assertEqual(g.clip(1, "b"), g.clip(2, "b"))

    def test_tie(self):
        d = Demo()
        self.addCleanup(d.game.db.close)
        d.send(1, "/versus 4 4 4 4 4")
        with (
            patch("arena.secrets.randbelow", return_value=0),
            patch("arena.secrets.choice", return_value=1),
        ):
            m = d.send(2, "/join 1")
        self.assertTrue(d.send(1, "/rooms")["pending"])
        self.assertEqual(d.send(1, "")["show"], m["show"])
        self.assertEqual(len(d.game.held(1)), 10)

    def test_validation(self):
        g = self.g
        for i, c in enumerate(["/case 4 4", "/case 6 3", "/versus 4 4 4 4 4 4", "/versus 7"]):
            g.execute(1, c, str(i))
        self.assertEqual(g.balance(1), 100)
        g.execute(1, "/versus 4 4", "new")
        self.assertEqual(g.balance(1), 80)
        g.db.execute("INSERT INTO paused(mode) VALUES ('case4')")
        g.execute(2, "/join 1", "paused")
        g.execute(2, "/case 4 2", "blocked")
        self.now += 601
        g.expire()
        self.assertEqual([g.balance(i) for i in (1, 2)], [100, 100])

    def test_flight_and_buttons(self):
        g = self.g
        with patch("crash.secrets.randbelow", return_value=100000):
            g.execute(1, "/crash 13 235", "start")
            g.execute(2, "/crash 13 0", "manual")
        self.now += 17
        g.expire()
        self.assertEqual(g.flight(1)["paid"], 30)
        self.assertIsNone(g.flight(2)["stop"])
        self.now += 10
        g.expire()
        self.assertEqual(g.flight(2)["paid"], 0)
        for cmd, expected in [
            ("/draft 4", "/versus 4"),
            ("/crash 13", "/crash 13 0"),
            ("/odds 1", "/case 1 3"),
        ]:
            self.assertIn(
                expected,
                [b["callback_data"] for row in keyboard(g, 1, cmd)["inline_keyboard"] for b in row],
            )
