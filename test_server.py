import hashlib
import hmac
import json
import time
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock
from urllib.parse import urlencode

from accounts import finish, verify
from server import Bot, GiftBattle, RuleError, handle


class MiniApp(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = Path(tmp.name) / "db"
        self.user = {"id": 111, "username": "player"}
        self.open()

    def open(self):
        self.g = GiftBattle(self.path)
        self.addCleanup(self.g.db.close)
        self.api = Mock()
        self.bot = Bot(self.g, self.api)

    def request(self, cmd="", event="test-event-1234"):
        return handle(self.bot, self.user, {"cmd": cmd, "event": event, "uid": 222})

    def test_auth(self):
        def signed(age):
            data = {"user": json.dumps(self.user), "auth_date": str(int(time.time()) - age)}
            text = "auth_date=" + data["auth_date"] + "\nuser=" + data["user"]
            secret = hmac.digest(b"WebAppData", b"test", "sha256")
            data["hash"] = hmac.new(secret, text.encode(), hashlib.sha256).hexdigest()
            return urlencode(data)

        raw = signed(1)
        self.assertEqual(verify(raw, "test"), self.user)
        for bad in (raw.replace("111", "222"), signed(3700), raw + "&user=0", ""):
            with self.assertRaises(PermissionError):
                verify(bad, "test")
        self.assertEqual(self.request()["me"], {"id": 111, "nick": "@player"})

    def test_order(self):
        self.api.call.return_value = "https://t.me/$test"
        self.assertIn("invoice", self.request("/deposit 37"))
        inv = self.api.call.call_args.kwargs
        self.assertNotIn("chat_id", inv)
        self.assertEqual(self.api.call.call_args.args, ("createInvoiceLink",))
        pay = {"total_amount": 37, "currency": "XTR", "invoice_payload": inv["payload"]}
        self.assertFalse(self.bot.orders.validate(222, pay))
        self.bot.process({"pre_checkout_query": dict(pay, id="id", **{"from": self.user})})
        self.assertEqual(self.g.balance(111), 0)
        for i in [3, 4]:
            self.bot.process(
                {
                    "update_id": i,
                    "message": {
                        "chat": {"id": 111, "type": "private"},
                        "from": self.user,
                        "message_id": i,
                        "successful_payment": dict(pay, telegram_payment_charge_id="check"),
                    },
                }
            )
        self.assertEqual(self.g.balance(111), 37)
        for n in (0, 100001):
            with self.assertRaises(RuleError):
                self.request("/deposit " + str(n))

    def test_persistence(self):
        self.g.credit_confirmed(111, 100, "c")
        self.request("/case 4 2")
        for _ in range(2):
            self.assertIn("@caude", self.request("/withdraw 37", "test-payout-111")["notice"])
        with self.assertRaises(RuleError):
            self.request("/withdraw 50", "test-payout-112")
        self.g.db.close()
        self.open()
        state = self.request()
        self.assertEqual(state["balance"], 43)
        self.assertEqual(len(state["items"]), 2)
        self.assertEqual(len(state["payouts"]), 1)
        self.assertEqual(self.g.db.execute("SELECT COUNT(*) FROM outbox").fetchone()[0], 1)
        other = handle(self.bot, {"id": 222}, {"cmd": "/live"})
        self.assertEqual(other["feed"][0]["nick"], "@player")
        self.assertNotIn("uid", other["feed"][0])
        finish(self.g, 1, "returned")
        self.assertEqual(self.g.balance(111), 80)
        self.request("/withdraw 20", "test-payout-113")
        finish(self.g, 2, "paid")
        with self.assertRaises(RuleError):
            finish(self.g, 2, "returned")
        self.assertEqual(self.g.balance(111), 60)

    def test_guest(self):
        for cmd in ["/deposit 1", "/withdraw 1"]:
            with self.assertRaises(RuleError):
                handle(self.bot, self.user, {"cmd": cmd, "event": "test-guest-112"}, True)
