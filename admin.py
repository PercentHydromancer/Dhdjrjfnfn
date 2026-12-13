"""Private localhost console. The demo supplies an isolated game per browser."""

import functools
import getpass
import hashlib
import hmac
import json
import os
import re
import secrets
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

from game import GiftBattle, RuleError
from prizes import MODES

ROOT = Path(__file__).resolve().parent
PASSWORD_FILE = Path(os.environ.get("GB_ADMIN_FILE", ROOT / ".admin-password"))
USERS = "SELECT uid FROM ledger UNION SELECT uid FROM actions UNION SELECT uid FROM profiles"
LIFETIME = 1800


def derive(password, salt):
    return hashlib.pbkdf2_hmac("sha256", password.encode(), salt, 600000)


def configure(password):
    if not password.strip() or len(password) > 256:
        raise ValueError("Пароль должен содержать от 1 до 256 символов.")
    salt = secrets.token_bytes(16)
    temp = PASSWORD_FILE.with_name("." + secrets.token_hex(12))
    with open(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), "wb") as file:
        file.write(salt + derive(password, salt))
    os.replace(temp, PASSWORD_FILE)


def synchronized(fn):
    lock = threading.Lock()

    @functools.wraps(fn)
    def protected(*args, **kwargs):
        with lock:
            return fn(*args, **kwargs)

    return protected


class Access:
    def __init__(self):
        self.sessions = {}
        self.attempts = {}

    @synchronized
    def check(self, req, header, address, scope):
        now = time.monotonic()
        self.sessions = {key: value for key, value in self.sessions.items() if value[0] > now}
        op = req.get("op")
        if op == "login":
            self.attempts = {k: v for k, v in self.attempts.items() if v[0] > now}
            until, n = self.attempts.get(address, (now + 60, 0))
            if n >= 5:
                return 429, {"error": "Слишком много попыток. Попробуй через минуту."}
            try:
                raw = (
                    bytes.fromhex(os.environ["GB_ADMIN_HASH"])
                    if address == "owner" and os.getenv("GB_ADMIN_HASH")
                    else PASSWORD_FILE.read_bytes()
                )
                if len(raw) != 48:
                    raise OSError
            except (OSError, ValueError):
                return 503, {
                    "error": "Сначала настрой пароль на сервере через python3 admin.py --setup."
                }
            password = req.get("password")
            if (
                not isinstance(password, str)
                or not 1 <= len(password) <= 256
                or not hmac.compare_digest(derive(password, raw[:16]), raw[16:])
            ):
                self.attempts[address] = (until, n + 1)
                return 401, {"error": "Неверный пароль."}
            self.attempts.pop(address, None)
            token = secrets.token_urlsafe(32)
            if len(self.sessions) >= 128:
                del self.sessions[next(iter(self.sessions))]
            self.sessions[token] = (now + LIFETIME, scope)
            return 200, {"token": token}
        key = header.removeprefix("Bearer ") if header.startswith("Bearer ") else ""
        if self.sessions.get(key, (None, None))[1] != scope or not key:
            return 401, {"error": "Войди в панель заново."}
        if op == "logout":
            self.sessions.pop(key, None)
            return 200, {"success": True}
        self.sessions[key] = (now + LIFETIME, scope)
        return 200, None


def snapshot(g, req):
    q = req.get("search", "")
    if not isinstance(q, str) or not re.fullmatch(r"[0-9]{0,18}", q):
        raise RuleError("Укажи ID цифрами.")
    offset = req.get("playerPage", 0)
    if type(offset) != int or not 0 <= offset <= 1000000:
        raise RuleError("Проверь страницу.")
    players = [
        dict(r)
        for r in g.db.execute(
            f"""SELECT uid,(SELECT nick FROM profiles WHERE uid=p.uid) AS nick,
        (SELECT coalesce(sum(amount),0) FROM ledger l WHERE l.uid=p.uid) as balance,
        (SELECT count(*) FROM rounds r WHERE r.uid=p.uid) as rounds
        FROM ({USERS}) p WHERE ?='' OR CAST(uid AS TEXT) LIKE ? ORDER BY uid=? DESC,uid LIMIT 51 OFFSET ?""",
            (q, q + "%", int(q or 0), offset * 50),
        )
    ]
    totals = g.db.execute(f"""SELECT (SELECT count(*) FROM ({USERS})),
        (SELECT coalesce(sum(amount),0) FROM ledger),
        (SELECT count(*) FROM rounds),
        (SELECT count(*) FROM battles WHERE status='open')""").fetchone()
    return {
        "players": players[:50],
        "playerPage": offset,
        "morePlayers": len(players) > 50,
        "totals": list(totals),
        "modes": MODES,
        "disabled": g.disabled(),
        "log": [
            dict(r)
            for r in g.db.execute("SELECT created,detail FROM admin_log ORDER BY id DESC LIMIT 40")
        ],
    }


def change(g, req):
    op, ref = req.get("op"), req.get("ref")
    if not isinstance(ref, str) or not re.fullmatch(r"[0-9a-f]{32}", ref):
        raise RuleError("Обнови панель.")
    with g.transaction():
        if g.db.execute("SELECT 1 FROM admin_log WHERE ref=?", (ref,)).fetchone():
            return
        if op == "toggle":
            mode = req.get("mode")
            enabled = req.get("enabled")
            if not isinstance(mode, str) or mode not in MODES or type(enabled) != bool:
                raise RuleError("Неизвестный режим.")
            if enabled:
                g.db.execute("DELETE FROM paused WHERE mode=?", (mode,))
            else:
                g.db.execute("INSERT OR IGNORE INTO paused VALUES(?)", (mode,))
            detail = MODES[mode] + (" · доступно" if enabled else " · на паузе")
        elif op == "balance":
            uid, amount, reason = req.get("uid"), req.get("amount"), req.get("reason")
            if (
                type(uid) != int
                or not 0 < uid < 2**53
                or not g.db.execute(f"SELECT 1 FROM ({USERS}) WHERE uid=?", (uid,)).fetchone()
            ):
                raise RuleError("Нет такого игрока.")
            if type(amount) != int or not 1 <= abs(amount) <= 1000000:
                raise RuleError("Укажи целую сумму от 1 до 1 000 000 ⭐ со знаком.")
            if (
                not isinstance(reason, str)
                or not 3 <= len(reason.strip()) <= 100
                or not reason.isprintable()
            ):
                raise RuleError("Нужна причина длиной от 3 до 100 символов.")
            g._post(uid, amount, "Администратор · " + reason.strip(), "admin:" + ref)
            detail = f"ID {uid} · {amount:+} ⭐ · {reason.strip()}"
        else:
            raise RuleError("Неизвестная операция.")
        g.db.execute("INSERT INTO admin_log(ref,detail) VALUES(?,?)", (ref, detail))


class AdminHandler(BaseHTTPRequestHandler):
    access = Access()
    demo = False

    def resolve(self, req):
        return "bot", self.server.game

    def reply(self, status, data, mime="application/json"):
        body = data if isinstance(data, bytes) else json.dumps(data).encode()
        self.send_response(status)
        self.send_header("Content-Type", mime)
        self.send_header("Cache-Control", "no-store")
        self.send_header("Referrer-Policy", "no-referrer")
        self.send_header("X-Content-Type-Options", "nosniff")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self):
        if self.path not in ("/", "/admin"):
            return self.send_error(404)
        page = (
            (ROOT / "admin.html")
            .read_bytes()
            .replace(b"__DEMO__", b"true" if self.demo else b"false")
        )
        self.reply(200, page, "text/html; charset=utf-8")

    def do_POST(self):
        if self.path != "/api/admin" or self.headers.get("Content-Type") != "application/json":
            return self.send_error(400)
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n < 4096:
                raise ValueError
            req = json.loads(self.rfile.read(n))
            if not isinstance(req, dict):
                raise TypeError
            scope, game = self.resolve(req)
            if not game:
                return self.reply(409, {"error": "Зайди в игру и открой панель из настроек."})
            status, data = self.access.check(
                req, self.headers.get("X-GB-Session", ""), self.client_address[0], scope
            )
            if data is not None:
                return self.reply(status, data)
            if req.get("op") != "view":
                change(game, req)
            self.reply(200, snapshot(game, req))
        except RuleError as error:
            self.reply(400, {"error": str(error)})
        except (ValueError, TypeError, KeyError, RecursionError):
            self.reply(400, {"error": "Проверь данные запроса."})


if __name__ == "__main__":
    if sys.argv[1:] == ["--setup"]:
        configure(getpass.getpass("Новый пароль панели: "))
        print("Пароль установлен. Перезапусти панель для закрытия старых сеансов.")
    else:
        if not PASSWORD_FILE.is_file():
            raise SystemExit("Сначала выполни python3 admin.py --setup")
        path = Path(os.getenv("BATTLE_DB", "gift-battle.sqlite"))
        if not path.is_file():
            raise SystemExit("Сначала запусти bot.py и проверь путь BATTLE_DB.")
        server = HTTPServer(("127.0.0.1", int(os.getenv("ADMIN_PORT", "3010"))), AdminHandler)
        server.game = GiftBattle(path)
        server.serve_forever()
