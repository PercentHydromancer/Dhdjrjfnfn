"""Демо не читает BOT_TOKEN и не обращается к Mechagram."""

import io
import json
import os
import secrets
import time
import zipfile
from http.cookies import SimpleCookie
from http.server import HTTPServer
from pathlib import Path

from admin import AdminHandler
from bot import GiftBattle, command, play
from payments import Orders
from prizes import RULES, catalog, item_name, target_icon

ROOT = Path(__file__).parent
sessions = {}


class Demo:
    def __init__(self):
        self.game = GiftBattle(":memory:")
        self.orders = Orders(self.game)
        self.logs = {1: [], 2: []}
        for uid in (1, 2):
            self.game.credit_confirmed(uid, 100, f"demo-start-{uid}")
        self.pocket = {1: 0, 2: 0}
        self.pending = {}
        self.counter = 0

    def send(self, uid, cmd):
        g = self.game
        g.expire()
        if cmd == "/rooms":
            return {
                "ids": [
                    r[0]
                    for r in g.db.execute(
                        "SELECT id FROM battles WHERE status='open' ORDER BY id DESC LIMIT 50"
                    )
                ],
                "pending": uid in self.pending,
            }
        if cmd == "/flight":
            return g.live_round(uid)
        clip = None
        notice = ""
        if cmd:
            self.counter += 1
            key = f"demo:{self.counter}"
            if not cmd.startswith("/") and cmd != "demo":
                cmd = "/help"
            if cmd == "demo":
                bill = self.orders.invoice(uid, 100, key)
                pay = {
                    "invoice_payload": bill["payload"],
                    "currency": "XTR",
                    "total_amount": 100,
                    "telegram_payment_charge_id": key,
                }
                assert self.orders.validate(uid, pay)
                notice = self.orders.settle(uid, pay)
                self.logs[uid].append(["bot", notice])
            elif cmd.split()[:1] in (["/cashout"], ["/return"]):
                parts = cmd.split()
                outgoing = parts[0] == "/cashout"
                available = g.balance(uid) if outgoing else self.pocket[uid]
                n = (
                    int(parts[1])
                    if len(parts) == 2 and parts[1].isascii() and parts[1].isdigit()
                    else 0
                )
                if not 1 <= n <= available:
                    notice = "Укажи целую сумму в пределах доступного баланса."
                else:
                    delta = -n if outgoing else n
                    reason = "Вывод в игровой кошелёк" if outgoing else "Из игрового кошелька"
                    with g.transaction():
                        g._post(uid, delta, reason, "pocket:" + key)
                    self.pocket[uid] -= delta
                    notice = f"{reason} · {delta:+} ⭐"
            elif cmd.startswith("/"):
                cmd = command(cmd)
                self.logs[uid].append(["me", cmd])
                for receiver, text in play(g, uid, cmd, key):
                    self.logs[receiver].append(["bot", text])
                    if receiver != uid:
                        self.pending[receiver] = (g.clip(receiver, key), text)
                    else:
                        clip, notice = g.clip(uid, key), text
        elif uid in self.pending:
            clip, notice = self.pending.pop(uid)
        for i in [1, 2]:
            self.logs[i] = self.logs[i][-40:]
        data = snapshot(g, uid, cmd, clip, notice, key if cmd else None)
        data.update(
            pocket=self.pocket[uid], balances=[g.balance(i) for i in (1, 2)], log=self.logs[uid]
        )
        return data


def snapshot(g, uid, cmd, clip, notice, key):
    items = g.held(uid)
    for item in items:
        item["name"] = item_name(item["icon"])
        item["targets"] = {m: target_icon(item["icon"], m) for m in (2, 3, 5)}
    return {
        "stats": g.stats(uid),
        "drop": g.drop(uid, key) if cmd and clip else None,
        "flight": g.flight(uid),
        "album": g.album(uid),
        "rules": RULES,
        "disabled": g.disabled(),
        "rounds": [
            row[0]
            for row in g.db.execute(
                "SELECT summary FROM rounds WHERE uid=? ORDER BY id DESC LIMIT 10", (uid,)
            )
        ],
        "recent": [
            row[0]
            for row in g.db.execute(
                "SELECT clip FROM rounds WHERE uid=? AND clip LIKE 'stars-%' ORDER BY id DESC LIMIT 6",
                (uid,),
            )
        ],
        "history": [dict(r) for r in g.history(uid)],
        "items": items,
        "cases": catalog(),
        "clip": clip,
        "show": g.show(uid, clip),
        "notice": notice,
        "now": int(time.time()),
        "battles": [
            dict(r, keys=g.plan(r["id"]))
            for r in g.db.execute(
                "SELECT id,owner,stake,deadline FROM battles WHERE status='open' ORDER BY id DESC LIMIT 50"
            )
        ],
    }


class Handler(AdminHandler):
    demo = True

    def resolve(self, req):
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("gbdemo")
        key = cookie.value if cookie else req.get("demoKey")
        found = sessions.get(key) if isinstance(key, str) else None
        return key, found.game if found else None

    def respond(self, body, mime, cookie=None):
        self.send_response(200)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        if cookie:
            self.send_header("Set-Cookie", f"gbdemo={cookie}; HttpOnly; SameSite=Lax; Path=/")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        path = self.path.split("?")[0]
        if path == "/admin":
            return super().do_GET()
        if path in (
            "/media/covers.png",
            "/media/gb.png",
            "/media/welcome.png",
            *[f"/media/gift{i}.png" for i in range(12)],
            "/media/arcade.png",
        ):
            data = (ROOT / path[1:]).read_bytes()
            self.send_response(200)
            self.send_header("Content-Type", "image/png")
            self.send_header("Cache-Control", "private, max-age=3600")
            self.send_header("Content-Length", str(len(data)))
            self.end_headers()
            self.wfile.write(data)
            return
        if path in ("/", "/art.js"):
            name, mime = (
                ("index.html", "text/html") if path == "/" else ("art.js", "text/javascript")
            )
            return self.respond((ROOT / name).read_bytes(), mime + "; charset=utf-8")
        if path == "/gift-battle.zip":
            out = io.BytesIO()
            files = [
                "README.md",
                "LOCAL.md",
                "accounts.py",
                "server.py",
                "test_server.py",
                "init_volume.py",
                "railway.json",
                "Dockerfile",
                ".dockerignore",
                "gifts.json",
                "admin.py",
                "benefits.py",
                "test_benefits.py",
                "treasury.py",
                "test_treasury.py",
                "admin.html",
                "test_v5.py",
                "bot.py",
                "game.py",
                "arena.py",
                "test_arena.py",
                "crash.py",
                "test_flight.py",
                "wallet.py",
                "demo.py",
                "index.html",
                "art.js",
                "menu.py",
                "payments.py",
                "prizes.py",
                "test_bot.py",
                "test_game.py",
                "test_wallet.py",
                "test_new.py",
            ]
            with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as z:
                for name in files:
                    z.write(ROOT / name, "gift-battle/" + name)
                from prizes import MULT

                clips = [f"drop-{i}" for i in range(12)]
                clips.extend(f"upgrade-{m}-{i}" for m in MULT for i in range(2))
                for kind, start, count in (
                    ("dice", 1, 6),
                    ("duel", 0, 2),
                    ("plinko", 0, 16),
                    ("wheel", 0, 10),
                ):
                    clips.extend(f"{kind}-{i}" for i in range(start, start + count))
                assets = [
                    "arcade.png",
                    "covers.png",
                    "catalog.jpg",
                    "gb.png",
                    "welcome.png",
                    *[f"gift{i}.png" for i in range(12)],
                    "games.jpg",
                    "launch.mp4",
                ] + [f"list-{n}.jpg" for n in range(1, 7)]
                for name in assets + [c + ".mp4" for c in clips]:
                    clip = ROOT / "media" / name
                    z.write(
                        clip, "gift-battle/media/" + clip.name, compress_type=zipfile.ZIP_STORED
                    )
            return self.respond(out.getvalue(), "application/zip")
        self.send_error(404)

    def do_POST(self):
        if self.path == "/api/admin":
            return super().do_POST()
        if self.path != "/play" or self.headers.get("Content-Type") != "application/json":
            return self.send_error(400)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n < 2048:
                raise ValueError
            req = json.loads(self.rfile.read(n))
            uid, cmd = req["uid"], req["cmd"]
            if type(uid) != int or uid not in [1, 2] or type(cmd) != str or len(cmd) > 100:
                raise ValueError
        except (ValueError, TypeError, KeyError):
            return self.send_error(400)
        cookie = SimpleCookie(self.headers.get("Cookie", "")).get("gbdemo")
        key = cookie.value if cookie else None
        if key is None and isinstance(req.get("demoKey"), str):
            key = req["demoKey"]
        if key not in sessions or cmd == "reset":
            if key in sessions:
                sessions.pop(key).game.db.close()
            if len(sessions) >= 64:
                sessions.pop(next(iter(sessions))).game.db.close()
            key = secrets.token_hex(16)
            sessions[key] = Demo()
        state = sessions[key].send(uid, cmd if cmd != "reset" else "")
        state["demoKey"] = key
        return self.respond(json.dumps(state).encode(), "application/json", key)


if __name__ == "__main__":
    HTTPServer(
        (os.getenv("DEMO_HOST", "127.0.0.1"), int(os.getenv("DEMO_PORT", "3000"))), Handler
    ).serve_forever()
