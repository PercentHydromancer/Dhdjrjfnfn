"""One persistent Mini App and Bot API process. No guest access to paid accounts."""

import hashlib
import json
import os
import re
import secrets
import sqlite3
import threading
from contextlib import contextmanager
from http.client import HTTPException
from http.cookies import SimpleCookie
from http.server import ThreadingHTTPServer

import admin
import benefits
import treasury
from accounts import authenticate, feed, register, reserve
from bot import Bot, RemoteError, play
from demo import ROOT, Handler, snapshot
from game import GiftBattle, RuleError


def handle(bot, user, req, guest=False):
    g = bot.game
    uid = user["id"]
    cmd = req.get("cmd", "")
    if not isinstance(cmd, str) or len(cmd) > 100:
        raise ValueError
    if cmd == "/flight":
        return g.live_round(uid)
    g.expire()
    if cmd == "/live":
        return {
            "feed": feed(g),
            "balance": g.balance(uid),
            "perks": None if guest else benefits.updates(g, uid),
        }
    if cmd == "/rooms":
        return {
            "ids": [
                r[0]
                for r in g.db.execute(
                    "SELECT id FROM battles WHERE status='open' ORDER BY id DESC LIMIT 50"
                )
            ],
            "pending": bool(g.db.execute("SELECT 1 FROM alerts WHERE uid=?", (uid,)).fetchone()),
        }
    start = user.get("start_param")
    nick = (
        benefits.enter(bot, user, "/start " + start)
        if not guest and not cmd and isinstance(start, str)
        else register(g, user)
    )
    event = req.get("event", "")
    if cmd and not re.fullmatch("[a-zA-Z0-9-]{12,64}", event):
        raise ValueError
    key = f"web:{uid}:{event}"
    notice = ""
    clip = None
    args = cmd.split()
    if args and args[0] == "/invite":
        if guest or len(args) != 2 or not re.fullmatch("[a-f0-9]{24}", args[1]):
            raise RuleError("Проверь приглашение.")
        with g.transaction():
            notice = benefits.attach(bot, uid, nick, args[1])
    elif args and args[0] in ("/daily", "/promo"):
        if guest:
            raise RuleError("Войди через Mechagram.")
        notice = (
            benefits.daily(bot, user)
            if cmd == "/daily"
            else benefits.redeem(g, uid, cmd.partition(" ")[2])
        )
    elif args and args[0] in ("/deposit", "/withdraw"):
        if len(args) != 2 or not re.fullmatch("[0-9]{1,6}", args[1]):
            raise RuleError("Укажи целую сумму.")
        amount = int(args[1])
        if guest:
            raise RuleError("Платежи доступны при входе через бота Mechagram.")
        if args[0] == "/deposit":
            invoice = bot.orders.invoice(uid, amount, key)
            invoice.pop("chat_id")
            link = bot.api.call("createInvoiceLink", **invoice)
            if not isinstance(link, str) or not link.startswith("https://"):
                raise ValueError
            return {"invoice": link}
        notice = reserve(g, uid, amount, key, bot)
    elif cmd:
        if not cmd.startswith("/") or not args:
            raise ValueError
        for who, text in play(g, uid, cmd, key):
            if who != uid:
                if not guest:
                    match = g.show(uid, g.clip(uid, key))
                    due = (
                        match["starts"] + len(match["keys"]) * 4.6
                        if match and "starts" in match
                        else 0
                    )
                    bot.queue(f"win:{key}", "sendMessage", chat_id=who, text=text, due=due)
            else:
                notice = text
        clip = g.clip(uid, key)
    else:
        with g.transaction():
            alert = g.db.execute(
                "SELECT action FROM alerts WHERE uid=? ORDER BY rowid LIMIT 1", (uid,)
            ).fetchone()
            if alert:
                key = alert[0]
                clip = g.clip(uid, key)
                g.db.execute("DELETE FROM alerts WHERE uid=? AND action=?", (uid, key))
    data = snapshot(g, uid, cmd, clip, notice, key)
    ids = {uid, *[b["owner"] for b in data["battles"]]}
    if data["show"]:
        ids.update(data["show"]["players"])
    names = {
        r[0]: r[1]
        for r in g.db.execute(
            "SELECT uid,nick FROM profiles WHERE uid IN (" + ",".join("?" * len(ids)) + ")",
            tuple(ids),
        )
    }
    data.update(
        me={"id": uid, "nick": nick},
        guest=guest,
        benefits=None if guest else benefits.profile(g, uid),
        portraits={
            r[0]: r[1]
            for r in g.db.execute(
                "SELECT uid,url FROM portraits WHERE uid IN (" + ",".join("?" * len(ids)) + ")",
                tuple(ids),
            )
        },
        names=names,
        balance=g.balance(uid),
        feed=feed(g),
        payouts=[
            dict(r)
            for r in g.db.execute(
                "SELECT id,amount,status FROM payouts WHERE uid=? ORDER BY id DESC LIMIT 5", (uid,)
            )
        ],
    )
    return data


@contextmanager
def closing_db(path):
    game = GiftBattle(path)
    try:
        yield game
    finally:
        game.db.close()


class Web(Handler):
    demo = False

    def log_message(self, *args):
        pass

    def resolve(self, req):
        return "bot", self.game

    def owner(self, req, user):
        if not self.server.token or not os.getenv("GB_ADMIN_HASH"):
            raise PermissionError
        uid = user["id"]
        if not benefits.allowed(self.game, uid):
            raise PermissionError
        g = self.game
        status, data = self.access.check(
            req, self.headers.get("X-GB-Session", ""), "owner", str(uid)
        )
        if status == 200 and req.get("op") == "login":
            benefits.bind(g, uid)
        if data is not None:
            return self.reply(status, data)
        op = req.get("op")
        if op == "stars":
            return self.reply(
                200, {"amount": treasury.amount_of(self.server.api.call("getMyStarBalance"))}
            )
        if op == "withdrawOwner":
            return self.reply(200, treasury.withdraw(g, self.server.api, uid, req))
        if op in ("newPromo", "closePromo"):
            benefits.change(g, req)
        elif op != "view":
            admin.change(g, req)
        self.reply(
            200,
            {**admin.snapshot(g, req), **treasury.summary(g, req), "promos": benefits.listing(g)},
        )

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/health":
            return self.reply(200, {"ok": True})
        if path == "/":
            page = (ROOT / "index.html").read_text()
            if self.server.token:
                page = page.replace(
                    '<script src="/art.js">',
                    '<script src="https://telegram.org/js/telegram-web-app.js"></script><script src="/art.js">',
                )
            return self.reply(200, page.encode(), "text/html; charset=utf-8")
        if path == "/admin" and os.getenv("GB_ADMIN_HASH") and self.server.token:
            return admin.AdminHandler.do_GET(self)
        if path == "/admin" and not os.getenv("GB_ADMIN_FILE"):
            return self.send_error(404)
        return super().do_GET()

    def do_POST(self):
        try:
            self.connection.settimeout(12)
            if (
                self.path not in ("/play", "/api/admin", "/api/owner")
                or self.headers.get("Content-Type") != "application/json"
            ):
                raise ValueError
            with closing_db(self.server.path) as g:
                self.game = g
                if self.path == "/api/admin":
                    if self.server.token or not os.getenv("GB_ADMIN_FILE"):
                        raise PermissionError
                    return super().do_POST()
                size = int(self.headers.get("Content-Length", 0))
                if not 0 < size <= 16384:
                    raise ValueError
                req = json.loads(self.rfile.read(size))
                if not isinstance(req, dict):
                    raise TypeError
                token = self.server.token
                if token:
                    user, ticket = authenticate(g, req, token)
                else:
                    cookie = SimpleCookie(self.headers.get("Cookie", "")).get("gbvisitor")
                    raw = cookie.value if cookie else ""
                    if not re.fullmatch("[0-9a-f]{48}", raw):
                        raw = secrets.token_hex(24)
                    self.visitor = raw
                    uid = int(hashlib.sha256(raw.encode()).hexdigest()[:12], 16) + 1
                    user = {"id": uid, "first_name": "Гость " + str(uid)[-5:]}
                    g.credit_confirmed(uid, 100, f"guest:{uid}")
                if self.path == "/api/owner":
                    return self.owner(req, user)
                bot = Bot(g, self.server.api)
                result = handle(bot, user, req, not token)
                if token and not req.get("cmd"):
                    bot.clear_greetings(user["id"])
                    if ticket:
                        result["access"] = ticket
                if "me" in result:
                    result["adminEnabled"] = bool(
                        token and os.getenv("GB_ADMIN_HASH") and benefits.allowed(g, user["id"])
                    )
                if result.get("show"):
                    result["serverTime"] = g.clock()
                self.reply(200, result)
        except PermissionError:
            self.reply(401, {"error": "Не удалось подтвердить вход через Mechagram."})
        except RuleError as error:
            self.reply(400, {"error": str(error)})
        except (ValueError, TypeError, KeyError):
            self.reply(400, {"error": "Проверь данные запроса."})
        except (OSError, sqlite3.Error, RemoteError, HTTPException):
            self.reply(503, {"error": "Проверь историю операций перед повтором."})

    def end_headers(self):
        if self.path == "/admin":
            self.send_header("Content-Security-Policy", "frame-ancestors 'self'")
        if hasattr(self, "visitor"):
            self.send_header(
                "Set-Cookie",
                f"gbvisitor={self.visitor}; HttpOnly; SameSite=Lax; Path=/; Max-Age=31536000",
            )
        super().end_headers()


def round_worker(path):
    import time

    with closing_db(path) as game:
        while True:
            try:
                with game.transaction():
                    game.schedule(game.clock())
                game.expire()
            except sqlite3.OperationalError:
                time.sleep(1)
            time.sleep(0.35)


def start(path, api=None, token=None):
    with closing_db(path) as game, game.transaction():
        game.db.execute("CREATE TABLE IF NOT EXISTS storage_check(id INTEGER PRIMARY KEY)")
    if not token and os.getenv("GB_GUEST") != "1":
        raise SystemExit("Set BOT_TOKEN and MINI_APP_URL")
    http = ThreadingHTTPServer(("0.0.0.0", int(os.getenv("PORT", "3000"))), Web)
    threading.Thread(target=round_worker, args=(path,), daemon=True).start()
    http.path = path
    http.api = api
    http.token = token
    if token:
        threading.Thread(target=http.serve_forever, daemon=True).start()
    else:
        http.serve_forever()


if __name__ == "__main__":
    if os.getenv("GB_GUEST") == "1":
        start(os.getenv("GUEST_DB", "visitors.sqlite"))
    else:
        from bot import main

        if not os.getenv("MINI_APP_URL"):
            raise SystemExit("Set MINI_APP_URL")
        main()
