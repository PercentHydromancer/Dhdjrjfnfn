import unittest
from unittest.mock import Mock, call, patch

import admin
import treasury
from accounts import register
from game import GiftBattle
from payments import Orders
from wallet import RuleError


class OwnerTests(unittest.TestCase):
    def setUp(self):
        self.g = GiftBattle(":memory:")
        self.addCleanup(self.g.db.close)
        self.orders = Orders(self.g)
        self.req = {"amount": 17, "confirmed": True, "ref": "a" * 32}
        self.api = Mock()
        self.result = {"amount": 17, "owner_user_id": 987654, "balance": {"amount": 106}}

    def test_receipts(self):
        register(self.g, {"id": 123, "username": "Sample"})
        self.orders.invoice(456, 50, "pending")
        for ref in ("one", "two"):
            bill = self.orders.invoice(123, 37, ref)
            self.orders.settle(
                123,
                {
                    "currency": "XTR",
                    "invoice_payload": bill["payload"],
                    "total_amount": 37,
                    "telegram_payment_charge_id": ref,
                },
            )
        data = treasury.summary(self.g, {})
        self.assertEqual(data["paymentTotals"], [1, 2, 74])
        self.assertEqual(data["payments"][0]["nick"], "@Sample")
        self.assertTrue(data["payments"][0]["paid"])

    def test_owner_only_once(self):
        self.api.call.side_effect = [{"amount": 123}, self.result]
        for _ in range(2):
            self.assertEqual(treasury.withdraw(self.g, self.api, 123, self.req)["owner"], 987654)
        self.assertEqual(
            self.api.call.call_args_list,
            [call("getMyStarBalance"), call("withdrawStarBalance", amount=17, request_id="a" * 32)],
        )
        self.assertEqual(self.g.balance(123), 0)
        with self.assertRaises(RuleError):
            treasury.withdraw(self.g, self.api, 456, self.req)

    def test_timeout(self):
        self.api.call.side_effect = [{"amount": 123}, TimeoutError(), self.result]
        for ref in ["a", "b"]:
            with self.assertRaises(RuleError):
                treasury.withdraw(self.g, self.api, 123, dict(self.req, ref=ref * 32))
        self.assertEqual(treasury.summary(self.g, {})["pending"]["ref"], "a" * 32)
        self.assertEqual(treasury.withdraw(self.g, self.api, 123, self.req)["state"], "paid")
        self.assertEqual(self.api.call.call_args_list[1], self.api.call.call_args_list[2])
        self.assertIsNone(treasury.summary(self.g, {})["pending"])

    def test_invalid(self):
        for changes in [{"confirmed": False}, {"amount": -1}, {"amount": True}, {"amount": 0}]:
            with self.assertRaises(RuleError):
                treasury.withdraw(self.g, self.api, 123, dict(self.req, **changes))
        self.api.call.assert_not_called()
        self.api.call.return_value = {"amount": 16}
        with self.assertRaises(RuleError):
            treasury.withdraw(self.g, self.api, 123, self.req)
        self.api.call.assert_called_once_with("getMyStarBalance")

    def test_session(self):
        a = admin.Access()
        salt = bytes(16)
        with patch.dict(
            "os.environ", {"GB_ADMIN_HASH": (salt + admin.derive("local-test", salt)).hex()}
        ):
            self.assertEqual(
                a.check({"op": "login", "password": "wrong"}, "", "owner", "123")[0], 401
            )
            status, data = a.check({"op": "login", "password": "local-test"}, "", "owner", "123")
            self.assertEqual(status, 200)
            header = "Bearer " + data["token"]
            self.assertEqual(a.check({}, header, "owner", "456")[0], 401)
            self.assertEqual(a.check({}, header, "owner", "123")[0], 200)
