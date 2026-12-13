import json
from unittest import TestCase
from unittest.mock import Mock, patch

from bot import ROOT, Bot, RemoteError, deliver, multipart, send_job
from game import GiftBattle
from menu import keyboard
from prizes import MULT, catalog
from test_bot import event


class Games(TestCase):
    def setUp(self):
        self.g = GiftBattle(":memory:")
        self.addCleanup(self.g.db.close)
        self.g.credit_confirmed(1, 1000, "seed")

    def test_table(self):
        for c in catalog():
            self.assertEqual(sum(d["chance"] for d in c["drops"]), 100)
            self.assertEqual(sum(d["chance"] * d["value"] for d in c["drops"]), 100 * c["cost"])

    def test_all_600_rolls(self):
        for case in catalog():
            case_id = case["id"]
            bins = {}
            for roll in range(100):
                with patch("prizes.secrets.randbelow", return_value=roll):
                    ref = f"{case_id}.{roll}"
                    self.g.credit_confirmed(1, case["cost"], ref)
                    start = self.g.balance(1)
                    self.g.execute(1, f"/case {case_id}", ref)
                    self.assertEqual(self.g.balance(1), start - case["cost"])
                    value = self.g.held(1)[0]["value"]
                    bins[value] = bins.get(value, 0) + 1
                    self.assertEqual(self.g.clip(1, ref), f"stars-{case_id}-{value}")
            self.assertEqual(bins, {x["value"]: x["chance"] for x in case["drops"]})
        self.assertEqual(len(self.g.held(1)), 600)

    def test_cheap(self):
        cheap = catalog()[0]
        self.assertEqual(cheap["cost"], 20)
        self.assertEqual(cheap["drops"][-1], {"value": 100, "chance": 1})
        self.assertEqual(sum(d["chance"] for d in cheap["drops"] if 10 <= d["value"] <= 20), 85)
        with patch("prizes.secrets.randbelow", return_value=99):
            first = self.g.execute(1, "/case 1", "one")
            self.assertEqual(first, self.g.execute(1, "/case 1", "one"))
        self.assertEqual(self.g.balance(1), 980)
        self.g.execute(1, "/sell 1", "sell")
        self.g.execute(1, "/sell 1", "again")
        self.assertEqual(self.g.balance(1), 1080)
        self.assertEqual(self.g.stats(1)["cases"], 1)

    def test_legacy_exchange(self):
        self.g._give(1, 1, 20)
        self.g.execute(2, "/sell 1", "theirs")
        self.g.execute(2, "/upgrade 1 5", "other")
        self.assertEqual(self.g.balance(2), 0)
        self.g.execute(1, "/sell 1", "mine")
        self.g.execute(1, "/sell 1", "again")
        self.g.execute(1, "/upgrade 1 2", "used")
        self.assertEqual(self.g.balance(1), 1020)
        self.assertFalse(self.g.held(1))

    def test_boost(self):
        for factor in MULT:
            for draw in (0, 1):
                start = self.g.balance(1)
                with patch("prizes.secrets.randbelow", return_value=draw) as rng:
                    for _ in range(2):
                        self.g.execute(1, f"/boost 10 {factor}", f"test{factor}-{draw}")
                    rng.assert_called_once_with(factor)
                self.assertEqual(self.g.balance(1), start - 10 + (10 * factor if draw == 0 else 0))
        self.assertIn("Недостаточно", self.g.execute(2, "/boost 25 3", "empty"))
        self.assertEqual(self.g.balance(2), 0)

    def test_profile_and_navigation(self):
        for name in ("/profile", "/cases", "/games", "/settings"):
            self.assertNotIn("Список команд", self.g.execute(1, name, name))
            rows = keyboard(self.g, 1, name)["inline_keyboard"]
            self.assertEqual(
                [x["callback_data"] for row in rows[-2:] for x in row],
                ["/profile", "/cases", "/games", "/settings"],
            )
        self.g.execute(1, "/motion 0", "change")
        self.assertFalse(self.g.motion(1))
        self.assertTrue(self.g.motion(2))

    def test_case_rollback(self):
        with (
            patch.object(self.g, "_record", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            self.g.execute(1, "/case 1", "error")
        self.assertEqual(self.g.balance(1), 1000)
        self.assertEqual(self.g.stats(1)["cases"], 0)

    def test_demo_start(self):
        from demo import Demo

        demo = Demo()
        self.addCleanup(demo.game.db.close)
        self.assertEqual(demo.send(1, "")["balances"], [100, 100])
        with patch("prizes.secrets.randbelow", return_value=0):
            self.assertEqual(demo.send(1, "/case 3")["balances"], [0, 100])
        self.assertIn("ещё 100", demo.send(1, "/case 3")["notice"])
        self.assertEqual(demo.send(1, "demo")["balances"], [100, 100])
        self.assertTrue(demo.send(1, "/case 3")["clip"].startswith("stars-3-"))
        self.assertEqual(self.g.balance(2), 0)

    def test_no_stake(self):
        self.g.execute(2, "/case 1", "test")
        self.assertFalse(self.g.held(2))
        self.assertIsNone(self.g.clip(2, "test"))
        self.g.execute(1, "/case 0", "invalid")
        self.assertEqual(self.g.balance(1), 1000)

    def test_upgrade(self):
        for factor in MULT:
            for draw in (0, 1):
                key = f"{factor}/{draw}"
                self.g._give(1, 2, 20)
                item = self.g.held(1)[0]
                cmd = f"/upgrade {item['id']} {factor}"
                self.g.execute(1, f"/upgrade {item['id']} 4", "bad" + key)
                self.assertEqual(self.g.held(1)[0], item)
                with patch("prizes.secrets.randbelow", return_value=draw) as random:
                    self.g.execute(1, cmd, "roll" + key)
                    self.g.execute(1, cmd, "roll" + key)
                    self.g.execute(1, cmd, "retry" + key)
                    random.assert_called_once_with(factor)
                self.assertEqual(self.g.clip(1, "roll" + key), f"upgrade-{factor}-{1 - draw}")
                if draw == 0:
                    new = self.g.held(1)[0]
                    self.assertEqual(new["value"], item["value"] * factor)
                    self.g.execute(1, f"/sell {new['id']}", "s" + key)
                self.assertFalse(self.g.held(1))

    def test_media(self):
        clips = (
            [f"drop-{i}" for i in range(12)]
            + [f"upgrade-{m}-{i}" for m in MULT for i in (0, 1)]
            + ["duel-0", "duel-1"]
        )
        for name in clips:
            data = (ROOT / "media" / (name + ".mp4")).read_bytes()
            self.assertIn(b"ftyp", data[:24])
            self.assertIn(b"mdat", data)
            self.assertLess(len(data), 25 * 1024**2)


class Integration(TestCase):
    def setUp(self):
        self.g = GiftBattle(":memory:")
        self.addCleanup(self.g.db.close)
        self.api = Mock()
        self.bot = Bot(self.g, self.api)
        self.order = self.bot.orders.invoice(5, 100, "test")
        self.pay = {
            "currency": "XTR",
            "total_amount": 100,
            "invoice_payload": self.order["payload"],
        }
        self.cb = {
            "id": "aa",
            "message": event(5, "", 40)["message"],
            "from": {"id": 5},
            "data": "/case 1",
        }

    def paid(self, who=5, mid=20, charge="ch", **overrides):
        u = event(who, "", mid)
        u["update_id"] = mid
        u["message"].pop("text")
        u["message"]["successful_payment"] = {
            **self.pay,
            "telegram_payment_charge_id": charge,
            **overrides,
        }
        self.bot.batch([u])

    @patch.dict("os.environ", {"MINI_APP_URL": "https://example.org/game"})
    def test_welcome(self):
        for i, text in enumerate(("/start", "/start invite", "/start@GiftBattleBot"), 1):
            self.bot.process(dict(event(5, text, i), update_id=i))
        rows = self.g.db.execute("SELECT body FROM outbox WHERE event LIKE 'update:%'").fetchall()
        self.assertEqual(
            self.g.db.execute("SELECT count(*) FROM outbox WHERE event LIKE 'erase:%'").fetchone()[
                0
            ],
            3,
        )
        self.assertEqual(len(rows), 3)
        for row in rows:
            method, fields = json.loads(row[0])
            deliver(self.api, method, fields)
            self.assertEqual(self.api.call.call_args.args, ("sendPhoto",))
            args = self.api.call.call_args.kwargs
            self.assertEqual(args["clip"].name, "welcome.png")
            self.assertIn("Добро пожаловать", args["caption"])
            self.assertEqual(
                args["reply_markup"]["inline_keyboard"],
                [[{"text": "Открыть Gift Battle", "web_app": {"url": "https://example.org/game"}}]],
            )

    def test_invoice(self):
        u = event(6, "/deposit 50", 1)
        self.bot.batch([dict(u, update_id=10)])
        method, inv = json.loads(self.g.db.execute("SELECT body FROM outbox").fetchone()[0])
        self.assertEqual(method, "sendInvoice")
        self.assertEqual(inv["currency"], "XTR")
        self.assertEqual([x["amount"] for x in inv["prices"]], [50])
        self.assertLessEqual(len(inv["payload"].encode()), 128)
        self.assertEqual(self.g.balance(6), 0)

    def test_checkout(self):
        for overrides, ok in [
            ({}, True),
            ({"total_amount": 50}, False),
            ({"currency": "EUR"}, False),
            ({"from": {"id": 6}}, False),
            ({"invoice_payload": "no"}, False),
        ]:
            q = {**self.pay, "id": "1", "from": {"id": 5}, **overrides}
            self.bot.batch([{"update_id": 5, "pre_checkout_query": q}])
            self.assertEqual(self.api.call.call_args.args[0], "answerPreCheckoutQuery")
            self.assertEqual(self.api.call.call_args.kwargs["ok"], ok)
            self.assertEqual(self.g.balance(5), 0)

    def test_match_and_duplicates(self):
        self.paid()
        self.paid(mid=21)
        self.paid(mid=22, charge="ch2")
        other = self.bot.orders.invoice(6, 100, "other")
        self.paid(6, 23, invoice_payload=other["payload"])
        self.assertEqual(self.g.balance(5), 100)
        self.assertEqual(self.g.balance(6), 0)
        self.assertFalse(self.bot.orders.validate(5, self.pay))
        self.assertEqual(self.g.db.execute("SELECT offset FROM cursor_state").fetchone()[0], 24)

    def test_mismatch_and_missing(self):
        self.paid(6)
        self.paid(mid=21, total_amount=101)
        self.paid(mid=22, currency="USD")
        self.paid(mid=23, charge="")
        self.paid(mid=24, invoice_payload="unknown")
        self.assertEqual(self.g.balance(5) + self.g.balance(6), 0)
        self.assertTrue(self.bot.orders.validate(5, self.pay))

    def test_atomic_payment(self):
        with (
            patch.object(self.g, "_post", side_effect=RuntimeError),
            self.assertRaises(RuntimeError),
        ):
            self.paid()
        self.assertTrue(self.bot.orders.validate(5, self.pay))
        self.assertEqual(self.g.db.execute("SELECT offset FROM cursor_state").fetchone()[0], 0)
        self.paid()
        self.assertEqual(self.g.balance(5), 100)

    def test_button_once(self):
        self.paid()
        for i in (22, 23):
            self.bot.batch([{"update_id": i, "callback_query": {**self.cb, "id": str(i)}}])
        self.assertEqual(self.g.stats(5)["cases"], 1)
        self.assertEqual(self.g.balance(5), 80)
        self.assertEqual(self.api.call.call_count, 2)
        self.assertEqual(self.api.call.call_args.args[0], "answerCallbackQuery")
        for cmd in ["/inventory", "/item 1", "/cases", "/deposit", "/list"]:
            for row in keyboard(self.g, 5, cmd)["inline_keyboard"]:
                for b in row:
                    self.assertLessEqual(len(b["callback_data"].encode()), 64)

    def test_animations_and_fallback(self):
        self.paid()
        self.bot.batch([{"update_id": 22, "callback_query": self.cb}])
        method, args = json.loads(
            self.g.db.execute("SELECT body FROM outbox ORDER BY id DESC").fetchone()[0]
        )
        api = Mock()
        api.call.side_effect = [RemoteError(404, "METHOD_NOT_FOUND"), True]
        deliver(api, method, args)
        first, last = api.call.call_args_list
        self.assertEqual(first.args[0], "sendAnimation")
        self.assertEqual(last.args[0], "sendMessage")
        self.assertNotEqual(first.kwargs["caption"], last.kwargs["text"])
        self.assertNotIn("reply_markup", first.kwargs)
        self.assertEqual(last.kwargs["text"], args["text"])
        post = first.kwargs.copy()
        path = post.pop("clip")
        body, mime = multipart(post, path)
        self.assertIn("multipart/form-data", mime)
        self.assertIn(b'name="animation"', body)
        self.assertNotIn(b"inline_keyboard", body[:500])
        self.assertIn(b"video/mp4", body)

    def test_queued_reveal(self):
        for clip, seconds in [("stars-1-100", 5.2), ("upgrade-3-0", 5.2), ("duel-1", 3.2)]:
            api = Mock()
            fields = {
                "chat_id": 5,
                "text": "private result 100",
                "animation_name": clip,
                "reply_markup": {"inline_keyboard": []},
            }
            self.bot.queue(clip, "sendMessage", **fields)
            jid = self.g.db.execute("SELECT id FROM outbox WHERE event=?", (clip,)).fetchone()[0]
            with patch("bot.time.time", return_value=1000):
                send_job(self.g.db, api, jid, "sendMessage", fields)
            self.assertEqual(api.call.call_count, 1)
            first = api.call.call_args
            self.assertEqual(first.args[0], "sendAnimation")
            self.assertNotIn("100", first.kwargs["caption"])
            self.assertNotIn("reply_markup", first.kwargs)
            row = self.g.db.execute(
                "SELECT due,status,body FROM outbox WHERE id=?", (jid,)
            ).fetchone()
            self.assertEqual(row["status"], "pending")
            self.assertAlmostEqual(row["due"], 1000 + seconds)
            method, args = json.loads(row["body"])
            self.assertNotIn("animation_name", args)
            send_job(self.g.db, api, jid, method, args)
            self.assertEqual(api.call.call_args.args[0], "sendMessage")
            self.assertEqual(api.call.call_args.kwargs["text"], fields["text"])
            self.assertEqual(api.call.call_args.kwargs["reply_markup"], fields["reply_markup"])
            self.assertEqual(
                self.g.db.execute("SELECT status FROM outbox WHERE id=?", (jid,)).fetchone()[0],
                "sent",
            )

    def test_motion_off_direct_text(self):
        self.paid()
        self.g.execute(5, "/motion 0", "hide")
        self.bot.batch([{"update_id": 22, "callback_query": self.cb}])
        method, fields = json.loads(
            self.g.db.execute("SELECT body FROM outbox ORDER BY id DESC").fetchone()[0]
        )
        self.assertIsNone(fields["animation_name"])
        api = Mock()
        self.assertEqual(deliver(api, method, fields), 0)
        self.assertEqual(api.call.call_args.args[0], "sendMessage")

    def test_both_duel_animations(self):
        for i, cmd in [(1, "/battle 10"), (2, "/join 1")]:
            self.g.credit_confirmed(i, 10, str(i))
            self.bot.batch([dict(event(i, cmd, i), update_id=i)])
        clips = [
            json.loads(r[0])[1]["animation_name"]
            for r in self.g.db.execute("SELECT body FROM outbox ORDER BY id DESC LIMIT 2")
        ]
        self.assertEqual(sorted(clips), ["duel-0", "duel-1"])


class LaunchFlow(TestCase):
    def setUp(self):
        self.game = GiftBattle(":memory:")
        self.addCleanup(self.game.db.close)
        self.api = Mock()
        self.bot = Bot(self.game, self.api)

    def test_removal(self):
        self.bot.process(dict(event(42, "/start", 123), update_id=10))
        jobs = self.game.db.execute("SELECT id,body FROM outbox ORDER BY id").fetchall()
        self.api.call.return_value = {"message_id": 124}
        for jid, body in jobs:
            send_job(self.game.db, self.api, jid, *json.loads(body))
        self.api.call.assert_any_call("deleteMessage", chat_id=42, message_id=123)
        self.bot.clear_greetings(43)
        self.assertEqual(self.game.db.execute("SELECT COUNT(*) FROM greetings").fetchone()[0], 1)
        self.bot.clear_greetings(42)
        self.bot.clear_greetings(42)
        pending = self.game.db.execute("SELECT body FROM outbox WHERE status='pending'").fetchall()
        self.assertEqual(
            [json.loads(r[0]) for r in pending],
            [["deleteMessage", {"chat_id": 42, "message_id": 124}]],
        )

    def test_login(self):
        from accounts import authenticate

        self.bot.process(dict(event(42, "/login", 124), update_id=11))
        body = self.game.db.execute("SELECT body FROM outbox WHERE event='update:11'").fetchone()[0]
        code = json.loads(body)[1]["text"].splitlines()[2]
        req = {"loginCode": code, "uid": 99}
        with self.assertRaises(PermissionError):
            authenticate(self.game, dict(req, cmd="/case 1"), "test")
        user, ticket = authenticate(self.game, req, "test")
        self.assertEqual(user["id"], 42)
        with self.assertRaises(PermissionError):
            authenticate(self.game, req, "test")
        self.assertEqual(authenticate(self.game, {"access": ticket}, "test")[0]["id"], 42)
        initial = self.game.clock()
        self.game.clock = lambda: initial + 3700
        with self.assertRaises(PermissionError):
            authenticate(self.game, {"access": ticket}, "test")
