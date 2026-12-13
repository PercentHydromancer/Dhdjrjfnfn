import json
import os
from concurrent.futures import ThreadPoolExecutor
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

import benefits
from server import Bot, GiftBattle, RuleError, handle


class Benefits(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path = tmp.name + "/db"
        self.now = 100
        self.g = GiftBattle(self.path, lambda: self.now)
        self.addCleanup(self.g.db.close)
        self.bot = Bot(self.g, Mock())
        self.user = {"id": 111, "username": "One"}

    def test_tag(self):
        self.bot.api.call.return_value = {"id": 111, "first_name": "no"}
        with self.assertRaises(RuleError):
            benefits.daily(self.bot, dict(self.user, first_name=benefits.TAG + "X"))
        who = dict(self.user, last_name="Gb " + benefits.TAG)
        benefits.daily(self.bot, who)
        self.now += 86399
        with self.assertRaises(RuleError):
            benefits.daily(self.bot, who)
        self.now += 1
        self.bot.api.call.return_value = {"id": 111, "first_name": benefits.TAG}
        benefits.daily(self.bot, self.user)
        self.assertEqual(self.g.balance(111), 100)

    def test_invite_and_payment(self):
        key = handle(self.bot, self.user, {})["benefits"]["link"].split("?start=")[1]
        for i, uid in enumerate([111, 222, 222]):
            self.bot.process(
                {
                    "update_id": i,
                    "message": {
                        "chat": {"type": "private", "id": uid},
                        "from": {"id": uid, "username": "Sample"},
                        "text": "/start " + key,
                        "message_id": i + 1,
                    },
                }
            )
        events = self.g.db.execute("SELECT body FROM outbox WHERE event LIKE 'invite:%'").fetchall()
        self.assertEqual(len(events), 1)
        notice = json.loads(events[0][0])[1]
        self.assertEqual(notice["chat_id"], 111)
        self.assertIn("@Sample", notice["text"])
        for n in [3, 2, 100]:
            bill = self.bot.orders.invoice(222, n, str(n))
            for _ in range(2):
                self.bot.orders.settle(
                    222,
                    {
                        "invoice_payload": bill["payload"],
                        "currency": "XTR",
                        "total_amount": n,
                        "telegram_payment_charge_id": str(n),
                    },
                )
        self.assertEqual(self.g.balance(222), 105)
        self.assertEqual(self.g.balance(111), 21)
        stats = benefits.profile(self.g, 111)
        self.assertEqual((stats["friends"], stats["earned"]), (1, 21))

    def test_admin_race(self):
        def login(uid):
            g = GiftBattle(self.path)
            try:
                benefits.bind(g, uid)
                return True
            except PermissionError:
                return False
            finally:
                g.db.close()

        with patch.dict(os.environ, {"GB_ADMIN_ID": ""}), ThreadPoolExecutor(2) as pool:
            result = list(pool.map(login, [111, 222]))
            self.assertEqual(sum(result), 1)
            self.assertEqual([benefits.allowed(self.g, k) for k in (111, 222)], result)
            self.assertTrue(login([111, 222][result.index(True)]))

    def test_codes(self):
        req = {"op": "newPromo", "code": "подарок", "amount": 42, "uses": 2}
        benefits.change(self.g, req)
        with self.assertRaises(RuleError):
            benefits.change(self.g, req)
        for uid in [111, 222]:
            benefits.redeem(self.g, uid, "ПоДарок")
            with self.assertRaises(RuleError):
                benefits.redeem(self.g, uid, "подарок")
            self.assertEqual(self.g.balance(uid), 42)
        with self.assertRaises(RuleError):
            benefits.redeem(self.g, 333, "ПОДАРОК")
        self.assertEqual(benefits.listing(self.g)[0]["used"], 2)
        benefits.change(self.g, dict(req, code="other"))
        benefits.change(self.g, {"op": "closePromo", "code": "other"})
        with self.assertRaises(RuleError):
            benefits.redeem(self.g, 333, "other")

    def test_fair_after_rounding(self):
        self.g.credit_confirmed(111, 500, "seed")
        for i in range(30):
            with patch("prizes.secrets.randbelow", return_value=i) as draw:
                self.g.execute(111, "/boost 13 2.35", str(i))
                draw.assert_called_once_with(30)
        self.assertEqual(self.g.balance(111), 500)
