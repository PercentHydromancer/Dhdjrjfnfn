"""Contract checks for the catalog, arcade modes, bot media, and private panel."""

import json
import secrets
import tempfile
from pathlib import Path
from unittest import TestCase
from unittest.mock import Mock, patch

import admin
from bot import Bot, RemoteError, deliver, multipart
from demo import Demo
from game import GiftBattle, RuleError
from menu import keyboard
from prizes import BINS, COLLECTIBLES, WHEEL, catalog
from test_bot import event

ROOT = Path(__file__).parent


class Arcade(TestCase):
    def setUp(self):
        self.game = GiftBattle(":memory:")
        self.addCleanup(self.game.db.close)
        self.game.credit_confirmed(1, 10000, "first")

    def test_arcs(self):
        for kind, n in [("plinko", 16), ("wheel", 10), ("dice", 6)]:
            for i in range(n):
                for side in [" low", " high"] if kind == "dice" else [""]:
                    amount = {
                        "plinko": BINS[i.bit_count()],
                        "wheel": WHEEL[i % 10],
                        "dice": 2 * int((i >= 3) == (side == " high")),
                    }[kind]
                    ident = kind + str(i) + side
                    cmd = f"/{kind} 10" + side
                    start = self.game.balance(1)
                    with patch("prizes.secrets.randbelow", return_value=i) as draw:
                        result = self.game.execute(1, cmd, ident)
                        self.assertEqual(self.game.execute(1, cmd, ident), result)
                        draw.assert_called_once_with(n)
                    self.assertEqual(self.game.balance(1), start + 10 * (amount - 1))
                    clip = self.game.clip(1, ident)
                    self.assertEqual(clip, f"{kind}-{i + (kind == 'dice')}")
                    path = ROOT / "media" / (clip + ".mp4")
                    self.assertTrue(path.stat().st_size > 10000)
                    with path.open("rb") as f:
                        self.assertIn(b"ftyp", f.read(20))

    def test_bad_stakes(self):
        for cmd in (
            "/plinko 0",
            "/wheel -10",
            "/dice 10 other",
            "/dice 0 low",
            "/dice 30",
            "/plinko 100001",
            "/wheel 20000",
        ):
            self.game.execute(1, cmd, cmd)
        self.assertEqual(self.game.balance(1), 10000)
        self.assertEqual(self.game.stats(1)["rounds"], 0)

    def test_collect(self):
        self.assertEqual(len(catalog()), 6)
        start = 0
        for i, d in enumerate(catalog()[0]["drops"]):
            with patch("prizes.secrets.randbelow", return_value=start):
                for _ in range(2):
                    text = self.game.execute(1, "/case 1", f"id{i}")
                    self.assertIn(COLLECTIBLES[i], text)
            start += d["chance"]
        self.assertEqual([x["count"] for x in self.game.album(1)], [1] * 12)
        self.assertEqual([x["count"] for x in self.game.album(2)], [0] * 12)
        self.assertIn("12 из 12", self.game.execute(1, "/collection", "view"))
        self.assertEqual(start, 100)

    def test_modes(self):
        self.game.execute(1, "/battle 40", "start")
        for mode, cmd in [
            ("case4", "/case 4"),
            ("duel", "/join 1"),
            ("boost", "/boost 10 2"),
            ("dice", "/dice 50 low"),
            ("wheel", "/wheel 100"),
            ("plinko", "/plinko 10"),
        ]:
            admin.change(
                self.game,
                {"op": "toggle", "mode": mode, "ref": secrets.token_hex(16), "enabled": False},
            )
            self.assertIn("отключён", self.game.execute(1, cmd, cmd))
            self.assertEqual(self.game.balance(1), 9960)
        self.assertNotIn("/odds 4", str(keyboard(self.game, 1, "/cases")))
        self.assertNotIn("/plinko", str(keyboard(self.game, 1, "/games")))
        self.game.execute(1, "/cancel 1", "cancel")
        self.assertEqual(self.game.balance(1), 10000)
        admin.change(
            self.game,
            {"op": "toggle", "mode": "case4", "ref": secrets.token_hex(16), "enabled": True},
        )
        self.assertIn("/odds 4", str(keyboard(self.game, 1, "/cases")))

    def test_cards(self):
        api = Mock()
        bot = Bot(self.game, api)
        for i, cmd in enumerate(
            ["/cases", "/games", "/collection"] + ["/odds " + str(i) for i in range(1, 7)], start=1
        ):
            bot.batch([dict(event(1, cmd, i), update_id=i)])
            method, fields = json.loads(
                self.game.db.execute("SELECT body FROM outbox ORDER BY id DESC").fetchone()[0]
            )
            self.assertLessEqual(len(fields["text"]), 1024)
            self.assertEqual(deliver(api, method, fields), 0)
            self.assertEqual(api.call.call_args.args[0], "sendPhoto")
            props = api.call.call_args.kwargs.copy()
            path = props.pop("clip")
            body, mime = multipart(props, path)
            self.assertTrue(b'name="photo"' in body and b"image/" in body)
            self.assertIn("multipart", mime)
            self.assertIn("reply_markup", props)
        self.assertEqual(self.game.balance(1), 10000)
        api.call.side_effect = [RemoteError(400, "BAD_REQUEST"), True]
        deliver(api, method, fields)
        self.assertEqual(api.call.call_args.args[0], "sendMessage")


class Panel(TestCase):
    def setUp(self):
        self.demo = Demo()
        self.g = self.demo.game
        self.addCleanup(self.g.db.close)

    def test_require_login_and_logout(self):
        with (
            tempfile.TemporaryDirectory() as td,
            patch.object(admin, "PASSWORD_FILE", Path(td) / "test.hash"),
        ):
            a = admin.Access()
            rnd = secrets.token_urlsafe(24)
            login = {"op": "login", "password": rnd}
            check = lambda req, auth="", scope="local": a.check(req, auth, "test", scope)
            self.assertEqual(check(login)[0], 503)
            admin.configure(rnd)
            self.assertTrue(rnd.encode() not in admin.PASSWORD_FILE.read_bytes())
            self.assertEqual(admin.PASSWORD_FILE.stat().st_mode & 0o077, 0)
            self.assertEqual(check({"op": "view"})[0], 401)
            self.assertEqual(check({"op": "balance"})[0], 401)
            status, t = check(login)
            self.assertEqual(status, 200)
            header = "Bearer " + t["token"]
            self.assertEqual(check({"op": "view"}, header, "other")[0], 401)
            self.assertEqual(check({"op": "view"}, header), (200, None))
            self.assertEqual(check({"op": "logout"}, header)[0], 200)
            self.assertEqual(check({"op": "view"}, header)[0], 401)
            with patch("admin.time.monotonic", return_value=10):
                h = "Bearer " + check(login)[1]["token"]
            with patch("admin.time.monotonic", return_value=11 + admin.LIFETIME):
                self.assertEqual(check({"op": "view"}, h)[0], 401)
            for _ in range(5):
                self.assertEqual(check({"op": "login"})[0], 401)
            self.assertEqual(check(login)[0], 429)

    def test_adjustment(self):
        body = {
            "op": "balance",
            "uid": 1,
            "reason": "Тестовая коррекция",
            "amount": 50,
            "ref": secrets.token_hex(16),
        }
        for _ in range(2):
            admin.change(self.g, body)
        self.assertEqual(self.g.balance(1), 150)
        for change in (
            {"reason": " "},
            {"amount": -151},
            {"amount": True},
            {"uid": 3},
            {"amount": 0},
            {"amount": 1000001},
        ):
            with self.assertRaises(RuleError):
                admin.change(self.g, {**body, **change, "ref": secrets.token_hex(16)})
        self.assertEqual(self.g.balance(1), 150)
        self.assertEqual(self.g.balance(2), 100)
        rollup = admin.snapshot(self.g, {"search": "1"})
        self.assertEqual(rollup["totals"], [2, 250, 0, 0])
        self.assertEqual(len(rollup["players"]), 1)
        self.assertEqual(len(rollup["log"]), 1)
        self.assertIn(body["reason"], rollup["log"][0]["detail"])


class ProfileAndDrops(TestCase):
    def setUp(self):
        self.demo = Demo()
        self.g = self.demo.game
        self.addCleanup(self.g.db.close)

    def test_test_wallet(self):
        for bad in ["-10", "0", "2.5", "120", "NaN"]:
            self.demo.send(1, "/cashout " + bad)
        self.assertEqual(self.g.balance(1), 100)
        self.assertEqual(self.demo.send(1, "/cashout 75")["pocket"], 75)
        self.assertEqual(self.g.balance(1), 25)
        self.assertEqual(self.demo.send(2, "/return 75")["pocket"], 0)
        self.assertEqual(self.g.balance(2), 100)
        self.assertEqual(self.demo.send(1, "/return 76")["pocket"], 75)
        self.assertEqual(self.demo.send(1, "/return 75")["pocket"], 0)
        self.assertEqual(self.g.balance(1), 100)
        self.assertIn("недоступен", self.g.execute(1, "/withdraw", "real"))
        self.assertEqual(self.g.balance(1), 100)

    def test_drop_menu_and_sale(self):
        for roll, value in [(0, 10), (60, 20), (99, 100)]:
            with patch("prizes.secrets.randbelow", return_value=roll):
                before = self.g.balance(1)
                state = self.demo.send(1, "/case 1")
                item = state["drop"]
                self.assertEqual((item["cost"], item["value"]), (20, value))
                self.assertIn(f"итог {value - 20:+}", state["notice"])
                key = f"demo:{self.demo.counter}"
                self.assertIsNone(self.g.drop(2, key))
                buttons = keyboard(self.g, 1, "/case 1", key)["inline_keyboard"][0]
                cmd = f"/sell {item['id']}"
                self.assertEqual([x["callback_data"] for x in buttons], [cmd, "/inventory"])
                self.demo.send(2, cmd)
                self.assertEqual(self.g.balance(1), before - 20)
                self.demo.send(1, cmd)
                self.demo.send(1, cmd)
                self.assertIsNone(self.g.drop(1, key))
                self.assertEqual(self.g.balance(1), before - 20 + value)
