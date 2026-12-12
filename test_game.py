import os
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier

from game import GiftBattle


class BattleTests(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.path = os.path.join(d.name, "test.sqlite")
        self.t = 100
        self.g = GiftBattle(self.path, lambda: self.t)
        self.addCleanup(self.g.db.close)
        for i in [1, 2, 3]:
            self.g.credit_confirmed(i, 100, str(i))
        self.g.execute(1, "/battle 60", "create")

    def test_race(self):
        barrier = Barrier(2)

        def join(uid):
            other = GiftBattle(self.path, lambda: self.t)
            try:
                barrier.wait(timeout=5)
                return other.execute(uid, "/join 1", str(uid))
            finally:
                other.db.close()

        with ThreadPoolExecutor(2) as pool:
            result = list(pool.map(join, [2, 3]))
        self.assertEqual(result.count("Дуэль уже закрыта."), 1)
        self.assertEqual(sorted(self.g.balance(i) for i in (1, 2, 3)), [40, 100, 160])
        self.assertEqual(
            self.g.db.execute("SELECT COUNT(*) FROM ledger WHERE ref='bank:1'").fetchone()[0], 1
        )

    def test_cancel(self):
        self.g.execute(2, "/cancel 1", "other")
        self.assertEqual(self.g.balance(1), 40)
        self.g.execute(1, "/cancel 1", "owner")
        self.g.execute(1, "/cancel 1", "owner2")
        self.assertEqual(self.g.balance(1), 100)

    def test_expire(self):
        self.t += 600
        self.g.execute(2, "/join 1", "late")
        self.g.expire()
        self.assertEqual(self.g.balance(1), 100)
        self.assertEqual(self.g.balance(2), 100)

    def test_refusals(self):
        for i, cmd in enumerate(["/join 1", "/battle 40", "/battle -1", "/battle 0"]):
            self.g.execute(1, cmd, str(i))
        self.assertEqual(self.g.balance(1), 40)
        self.assertIn("Недостаточно", self.g.execute(4, "/join 1", "zero"))
        self.assertIn("Недостаточно", self.g.execute(4, "/battle 1", "zero2"))
        self.assertEqual(self.g.db.execute("SELECT COUNT(*) FROM battles").fetchone()[0], 1)

    def test_replay(self):
        first = self.g.execute(2, "/join 1", "same")
        self.assertEqual(self.g.execute(2, "/join 1", "same"), first)
        self.assertEqual(self.g.balance(1) + self.g.balance(2), 200)
        self.assertEqual(first, self.g.execute(2, "/result 1", "read"))
