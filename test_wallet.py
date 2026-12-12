import unittest

from wallet import RuleError, Wallet


class WalletTests(unittest.TestCase):
    def setUp(self):
        self.w = Wallet(":memory:")
        self.addCleanup(self.w.db.close)

    def test_zero_on_start(self):
        self.assertEqual(self.w.balance(100), 0)

    def test_confirmation(self):
        self.assertTrue(self.w.credit_confirmed(10, 50, "abc"))
        self.assertFalse(self.w.credit_confirmed(10, 50, "abc"))
        with self.assertRaises(RuleError):
            self.w.credit_confirmed(11, 50, "abc")
        self.assertEqual(self.w.balance(10), 50)
        self.assertEqual(self.w.balance(11), 0)
        self.assertEqual(len(self.w.history(10)), 1)

    def test_invalid_amount(self):
        for amount in (True, 1.5, 0, -20, "5", 10**12):
            with self.assertRaises(RuleError):
                self.w.credit_confirmed(10, amount, "abc")

    def test_atomic_hold(self):
        self.w.credit_confirmed(10, 100, "abc")
        with self.assertRaises(RuleError), self.w.transaction():
            self.w._post(10, -70, "Ставка", "one")
            self.w._post(20, -70, "Ставка", "two")
        self.assertEqual(self.w.balance(10), 100)
