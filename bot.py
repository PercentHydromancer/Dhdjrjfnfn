"""Gift Battle · Mechagram Bot API, polling и отдельная очередь для анимаций."""

import http.client
import json
import os
import re
import secrets
import sqlite3
import subprocess
import tempfile
import threading
import time
from pathlib import Path
from urllib.parse import urlsplit

import benefits
from accounts import login_code, reserve
from game import GiftBattle, RuleError
from menu import keyboard
from payments import Orders
from prizes import DROPS

ROOT = Path(__file__).parent
UPDATES = ["message", "callback_query", "pre_checkout_query"]
COMMANDS = {
    "login": "Получить код для входа",
    "start": "Открыть Gift Battle",
    "cases": "Кейсы и шансы",
    "profile": "Профиль",
    "inventory": "Инвентарь",
    "crash": "Краш",
    "games": "Игры",
    "plinko": "Плинко",
    "dice": "Кубик",
    "wheel": "Колесо",
    "settings": "Настройки",
    "list": "Батлы",
    "deposit": "Пополнить баланс",
    "balance": "Баланс",
    "history": "Операции",
    "rounds": "Последние раунды",
    "paysupport": "Помощь с оплатой",
}


def action_key(uid, msg, callback, cmd):
    if callback:
        if (cmd.split()[0].lower() in ("/boost", "/dice", "/crash") and len(cmd.split()) == 3) or (
            len(cmd.split()) > 1
            and cmd.split()[0].lower()
            in (
                "/withdraw",
                "/battle",
                "/versus",
                "/sellset",
                "/plinko",
                "/wheel",
                "/case",
                "/upgrade",
                "/sell",
                "/join",
                "/cancel",
            )
        ):
            return f"button:{uid}:{msg['message_id']}"
        return f"tap:{uid}:{callback['id']}"
    return f"msg:{uid}:{msg['message_id']}"


def play(game, uid, cmd, action):
    reply = game.execute(uid, cmd, action)
    out = [(uid, reply)]
    if game.clip(uid, action) in ("duel-0", "duel-1") or (
        cmd.split()[0].lower() == "/join" and game.show(uid, game.clip(uid, action))
    ):
        bid = int(cmd.split()[1])
        owner = game.db.execute("SELECT owner FROM battles WHERE id=?", (bid,)).fetchone()[0]
        out.append((owner, game.execute(owner, f"/result {bid}", f"notify:{bid}")))
    return out


def handle(game, update):
    """Адаптер текстовых сообщений для локальных проверок."""
    msg = update.get("message") or {}
    chat, sender = msg.get("chat", {}), msg.get("from", {})
    uid, text = sender.get("id"), msg.get("text")
    if not valid_user(chat, sender) or not isinstance(text, str):
        return []
    cmd = command(text)
    return play(game, uid, cmd, action_key(uid, msg, None, cmd))


def valid_user(chat, sender):
    uid = sender.get("id")
    return (
        chat.get("type") == "private"
        and type(uid) == int
        and uid > 0
        and uid == chat.get("id")
        and not sender.get("is_bot")
    )


def command(text):
    text = text.strip()
    return text if text.startswith("/") and len(text) <= 100 else "/help"


class RemoteError(RuntimeError):
    def __init__(self, status, code):
        self.status = status
        self.code = code if re.fullmatch("[A-Z_]{1,60}", code) else "API_ERROR"
        super().__init__(self.code)


def multipart(fields, clip):
    boundary = secrets.token_hex(18)
    chunks = []
    for name, value in fields.items():
        data = value if isinstance(value, str) else json.dumps(value, ensure_ascii=False)
        chunks.append(
            f'--{boundary}\r\nContent-Disposition: form-data; name="{name}"\r\n\r\n{data}\r\n'.encode()
        )
    photo = clip.suffix in (".png", ".jpg")
    field = "photo" if photo else "animation"
    content = {".jpg": "image/jpeg", ".png": "image/png", ".mp4": "video/mp4"}[clip.suffix]
    chunks.append(
        (
            f'--{boundary}\r\nContent-Disposition: form-data; name="{field}"; '
            f'filename="battle{clip.suffix}"\r\nContent-Type: {content}\r\n\r\n'
        ).encode()
    )
    chunks.extend([clip.read_bytes(), f"\r\n--{boundary}--\r\n".encode()])
    return b"".join(chunks), "multipart/form-data; boundary=" + boundary


class API:
    def __init__(self, base, token):
        url = urlsplit(base)
        host = (url.hostname or "").lower().rstrip(".")
        if (
            url.scheme != "https"
            or not host
            or host == "telegram.org"
            or host.endswith(".telegram.org")
            or url.username
            or url.password
            or url.query
            or url.fragment
        ):
            raise ValueError("Укажи доверенный HTTPS-адрес приватного Bot API Mechagram.")
        if not re.fullmatch(r"[0-9]+:[A-Za-z0-9_-]+", token):
            raise ValueError("Проверь формат BOT_TOKEN.")
        self.host, self.port = host, url.port
        self.prefix = url.path.rstrip("/") + "/bot" + token + "/"

    def call(self, method, clip=None, **payload):
        timeout = 40 if method in ("getUpdates", "sendAnimation", "sendPhoto") else 5
        connection = http.client.HTTPSConnection(self.host, self.port, timeout=timeout)
        try:
            body, mime = (
                multipart(payload, clip)
                if clip
                else (json.dumps(payload).encode(), "application/json")
            )
            connection.request("POST", self.prefix + method, body, {"Content-Type": mime})
            response = connection.getresponse()
            data = json.loads(response.read())
            if response.status != 200 or not data.get("ok"):
                raise RemoteError(
                    data.get("error_code", response.status),
                    data.get("description", "").split(":")[0],
                )
            return data["result"]
        finally:
            connection.close()


class Bot:
    def __init__(self, game, api):
        self.game, self.api = game, api
        self.orders = Orders(game)
        self.db = game.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS cursor_state(id INTEGER PRIMARY KEY, offset INTEGER);
        INSERT OR IGNORE INTO cursor_state VALUES(1,0);
        CREATE TABLE IF NOT EXISTS outbox(
          id INTEGER PRIMARY KEY, event TEXT UNIQUE, body TEXT, tries INTEGER DEFAULT 0,
          due INTEGER DEFAULT 0, status TEXT DEFAULT 'pending');
        """)

    def queue(self, key, method, *, due=0, **payload):
        self.db.execute(
            "INSERT OR IGNORE INTO outbox(event,body,due) VALUES(?,?,?)",
            (key, json.dumps([method, payload]), due),
        )

    def clear_greetings(self, uid):
        with self.game.transaction():
            for r in self.db.execute("SELECT mid FROM greetings WHERE uid=?", (uid,)).fetchall():
                self.queue(f"remove:{uid}:{r[0]}", "deleteMessage", chat_id=uid, message_id=r[0])
            self.db.execute("DELETE FROM greetings WHERE uid=?", (uid,))

    def ack(self, method, **fields):
        try:
            self.api.call(method, **fields)
        except RemoteError as err:
            if err.status != 400:
                raise

    def checkout(self, q):
        ok = self.orders.validate((q.get("from") or {}).get("id"), q)
        args = {} if ok else {"error_message": "Заказ недоступен. Создай новый через /deposit."}
        self.ack("answerPreCheckoutQuery", pre_checkout_query_id=q["id"], ok=ok, **args)

    def process(self, update):
        if "pre_checkout_query" in update:
            self.checkout(update["pre_checkout_query"])
            return
        cb = update.get("callback_query")
        msg = (cb.get("message") if cb else update.get("message")) or {}
        sender = (cb or msg).get("from") or {}
        chat = msg.get("chat") or {}
        uid = sender.get("id")
        if cb:
            self.ack("answerCallbackQuery", callback_query_id=cb["id"])
        if not valid_user(chat, sender) or type(msg.get("message_id")) != int:
            return
        nick = benefits.enter(self, sender, "" if cb else str(msg.get("text", "")))
        event = f"update:{update['update_id']}"
        cmd = "/balance"
        action = None
        if not cb and isinstance(msg.get("successful_payment"), dict):
            out = [(uid, self.orders.settle(uid, msg["successful_payment"]))]
        else:
            text = cb.get("data") if cb else msg.get("text")
            if not isinstance(text, str):
                return
            cmd = command(text)
            if cmd.split()[0].lower().split("@")[0] == "/start":
                cmd = "/start"
            if not cb and cmd == "/start":
                self.queue(
                    "erase:" + event, "deleteMessage", chat_id=uid, message_id=msg["message_id"]
                )
                self.clear_greetings(uid)
            if not cb and cmd.strip().lower() == "/login":
                code = login_code(self.game, sender, event)
                if code:
                    self.queue(
                        event,
                        "sendMessage",
                        chat_id=uid,
                        text=f"Код входа в Gift Battle на 5 минут\n\n{code}\n\nВведи его только в Gift Battle. Никому не передавай код.",
                        reply_markup=keyboard(self.game, uid, "/start"),
                    )
                return
            action = action_key(uid, msg, cb, cmd)
            args = cmd.split()
            try:
                if args[0] == "/withdraw":
                    if len(args) == 1:
                        out = [
                            (
                                uid,
                                "Укажи сумму, например /withdraw 25. Звёзды резервируются до выплаты через @caude.",
                            )
                        ]
                    elif len(args) == 2 and re.fullmatch(r"[0-9]{1,6}", args[1]):
                        out = [(uid, reserve(self.game, uid, int(args[1]), action))]
                    else:
                        raise RuleError("Пример — /withdraw 25")
                elif args[0] == "/deposit":
                    if len(args) == 1:
                        out = [
                            (
                                uid,
                                "Пополнение · 1 XTR = 1 игровая ⭐. Выбери сумму или отправь /deposit 37 для своей суммы.",
                            )
                        ]
                    else:
                        if len(args) != 2 or not re.fullmatch(r"[0-9]{1,6}", args[1]):
                            raise RuleError("Выбери пакет в /deposit.")
                        key = f"bill:{uid}:{msg['message_id']}" if cb else action
                        invoice = self.orders.invoice(uid, int(args[1]), key)
                        self.queue("invoice:" + key, "sendInvoice", **invoice)
                        return
                elif args[0] == "/paysupport":
                    contact = os.getenv("PAY_SUPPORT", "@caude")
                    out = [(uid, self.orders.support(uid, contact))]
                else:
                    if (
                        cb
                        and self.db.execute(
                            "SELECT 1 FROM actions WHERE action_id=?", (action,)
                        ).fetchone()
                    ):
                        raise RuleError("Кнопка уже использована. Проверь /rounds или /history.")
                    out = play(self.game, uid, cmd, action)
            except RuleError as error:
                action = None
                out = [(uid, str(error))]
        for user, reply in out:
            clip = self.game.clip(user, action) if action and self.game.motion(user) else None
            photo = {
                "/cases": "catalog.jpg",
                "/case": "catalog.jpg",
                "/collection": "gift5.png",
                "/start": "welcome.png",
                "/games": "games.jpg",
            }.get(cmd)
            if cmd == "/crash" and self.game.motion(user):
                f = self.game.flight(user)
                if not f or f["stop"]:
                    photo = "launch.mp4"
            if cmd.startswith("/item ") and cmd.split()[-1].isdigit():
                item = next(
                    (x for x in self.game.held(user) if str(x["id"]) == cmd.split()[-1]), None
                )
                if item and item["icon"] >= 12:
                    photo = f"gift{item['icon'] - 12}.png"
            if re.fullmatch(r"/odds [1-6]", cmd):
                photo = "list-" + cmd[-1] + ".jpg"
            self.queue(
                f"{event}:{user}",
                "sendMessage",
                chat_id=user,
                text=(nick + "\n" if cmd == "/profile" else "") + reply,
                reply_markup=keyboard(self.game, user, cmd, action),
                animation_name=clip,
                animation_set=self.game.show(user, clip),
                photo_name=photo,
            )

    def batch(self, updates):
        # Приоритет коротким проверкам заказа. До подтверждения звёзды не начисляются.
        for u in updates:
            if "pre_checkout_query" in u:
                self.checkout(u["pre_checkout_query"])
        for u in updates:
            if "pre_checkout_query" not in u:
                self.process(u)
            self.db.execute("UPDATE cursor_state SET offset=? WHERE id=1", (u["update_id"] + 1,))


def show_video(show, path, user):
    match = len(show["players"]) == 2
    lanes = show["lanes"]
    if match and show["players"][1] == user:
        lanes = lanes[::-1]
    groups = list(zip(*lanes)) if match else lanes
    args = ["ffmpeg", "-v", "error", "-nostdin", "-filter_complex_threads", "1"]
    filters = []
    n = 0
    for i, group in enumerate(groups):
        labels = []
        for d in group:
            source = ROOT / "media" / f"drop-{d['icon']}.mp4"
            args += ["-threads", "1", "-i", str(source)]
            filters.append(f"[{n}:v]scale=450:240,setpts=(PTS-STARTPTS)/2[s{n}]")
            labels.append(f"[s{n}]")
            n += 1
        stack = "hstack" if match else "vstack"
        filters.append("".join(labels) + f"{stack}=inputs={len(group)}[r{i}]")
    filters.append(
        "".join(f"[r{i}]" for i in range(len(groups))) + f"concat=n={len(groups)}:v=1:a=0[out]"
    )
    subprocess.run(
        args
        + [
            "-filter_complex",
            ";".join(filters),
            "-map",
            "[out]",
            "-r",
            "24",
            "-threads",
            "2",
            "-c:v",
            "libx264",
            "-preset",
            "veryfast",
            "-pix_fmt",
            "yuv420p",
            "-movflags",
            "+faststart",
            str(path),
        ],
        check=True,
        timeout=30,
    )
    return 2.5 * len(groups) + 0.2


def deliver(api, method, fields, on_sent=None):
    fields = fields.copy()
    show = fields.pop("animation_set", None)
    photo = fields.pop("photo_name", None)
    if photo and (ROOT / "media" / photo).is_file():
        try:
            result = api.call(
                "sendAnimation" if photo == "launch.mp4" else "sendPhoto",
                clip=ROOT / "media" / photo,
                caption=fields["text"],
                chat_id=fields["chat_id"],
                reply_markup=fields["reply_markup"],
            )
            if on_sent:
                on_sent(result)
            return 0
        except RemoteError as e:
            if e.status not in (400, 404, 413, 415):
                raise
    clip = fields.pop("animation_name", None)
    if show:
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "reels.mp4"
            try:
                delay = show_video(show, path, fields["chat_id"])
                title = (
                    "Батл · твоя лента слева" if len(show["players"]) == 2 else "Открываем кейсы…"
                )
                api.call("sendAnimation", clip=path, caption=title, chat_id=fields["chat_id"])
                return delay
            except (subprocess.SubprocessError, OSError):
                pass
            except RemoteError as e:
                if e.status not in (400, 404, 413, 415):
                    raise
    if clip:
        filename = clip
        if clip.startswith("stars-"):
            _, case, value = clip.split("-")
            if int(value) in DROPS[int(case)]:
                filename = f"drop-{DROPS[int(case)].index(int(value))}"
        path = ROOT / "media" / (filename + ".mp4")
        if path.is_file():
            try:
                # Neither the caption nor balance-dependent buttons may reveal the result.
                kind = clip.split("-", 1)[0]
                title = {
                    "stars": "🎁 Открываем кейс…",
                    "upgrade": "🚀 Апгрейд…",
                    "duel": "🪙 Дуэль…",
                    "plinko": "🔵 Плинко…",
                    "wheel": "🎡 Колесо…",
                    "dice": "🎲 Кубик…",
                }.get(kind, "Gift Battle")
                api.call("sendAnimation", clip=path, caption=title, chat_id=fields["chat_id"])
                return 3.2 if kind == "duel" else 5.2
            except RemoteError as e:
                if e.status not in (400, 404, 413, 415):
                    raise
    result = api.call(method, **fields)
    if on_sent:
        on_sent(result)
    return 0


def send_job(db, api, jid, method, fields):
    """After video delivery, persist the delayed text in the same outbox row."""

    def remember(result):
        if isinstance(result, dict) and type(result.get("message_id")) is int:
            db.execute(
                "INSERT OR IGNORE INTO greetings VALUES(?,?)",
                (fields["chat_id"], result["message_id"]),
            )

    welcome = fields.get("photo_name") == "welcome.png" or (
        method == "sendMessage" and fields.get("text", "").startswith("Код входа в Gift Battle")
    )
    delay = deliver(api, method, fields, remember if welcome else None)
    if delay:
        followup = fields.copy()
        followup.pop("animation_name", None)
        followup.pop("animation_set", None)
        db.execute(
            """UPDATE outbox SET body=?,due=?,tries=0 WHERE id=?""",
            (json.dumps([method, followup]), time.time() + delay, jid),
        )
    else:
        db.execute("UPDATE outbox SET status='sent',body=NULL WHERE id=?", (jid,))


def sender_loop(path, api):
    db = sqlite3.connect(path, isolation_level=None, timeout=10)
    while True:
        job = db.execute(
            """SELECT id,body,tries FROM outbox WHERE status='pending'
                          AND due<=? ORDER BY id LIMIT 1""",
            (time.time(),),
        ).fetchone()
        if job is None:
            time.sleep(0.15)
            continue
        jid, body, tries = job
        method, fields = json.loads(body)
        try:
            send_job(db, api, jid, method, fields)
        except (OSError, http.client.HTTPException, ValueError, RemoteError, KeyError) as err:
            if method == "deleteMessage":
                db.execute("UPDATE outbox SET status='failed',body=NULL WHERE id=?", (jid,))
                continue
            fatal = isinstance(err, RemoteError) and 400 <= err.status < 500 and err.status != 429
            stop = fatal or tries >= 5 or method == "sendInvoice"
            print("Доставка", jid, method, getattr(err, "code", type(err).__name__), flush=True)
            db.execute(
                "UPDATE outbox SET tries=tries+1,due=?,status=? WHERE id=?",
                (time.time() + 2 ** (tries + 1), "failed" if stop else "pending", jid),
            )
            if method == "sendInvoice":
                msg = {
                    "chat_id": fields["chat_id"],
                    "text": "Не удалось подтвердить отправку счёта. Проверь /paysupport.",
                }
                db.execute(
                    "INSERT OR IGNORE INTO outbox(event,body) VALUES(?,?)",
                    (f"error:{jid}", json.dumps(["sendMessage", msg])),
                )


def main():
    token = os.getenv("BOT_TOKEN") or os.getenv("MECHA_TOKEN")
    if not token:
        raise SystemExit("Задай BOT_TOKEN в окружении. Для теста без токена запусти demo.py.")
    api = API(
        os.getenv("BOT_API_BASE") or os.getenv("MECHA_BASE_URL") or "https://mechagram.dev", token
    )
    path = os.getenv("BATTLE_DB", "gift-battle.sqlite")
    game = GiftBattle(path)
    bot = Bot(game, api)
    me = api.call("getMe")
    if not me.get("is_bot") or str(me.get("id")) != token.split(":")[0]:
        raise SystemExit("Проверь данные бота.")
    if re.fullmatch(r"[a-zA-Z0-9_]+", me.get("username", "")):
        os.environ["GB_BOT_USERNAME"] = me["username"]
    game.db.execute("CREATE TABLE IF NOT EXISTS bot_identity(id INTEGER PRIMARY KEY)")
    game.db.execute(
        "INSERT INTO bot_identity SELECT ? WHERE NOT EXISTS(SELECT 1 FROM bot_identity)",
        (me["id"],),
    )
    if game.db.execute("SELECT id FROM bot_identity").fetchone()[0] != me["id"]:
        raise SystemExit("Для другого бота нужна своя BATTLE_DB.")
    api.call(
        "setMyCommands", commands=[{"command": k, "description": v} for k, v in COMMANDS.items()]
    )
    if url := os.getenv("MINI_APP_URL"):
        if not url.startswith("https://"):
            raise SystemExit("Нужен HTTPS")
        api.call(
            "setChatMenuButton",
            menu_button={"type": "web_app", "text": "Gift Battle", "web_app": {"url": url}},
        )
        from server import start

        start(path, api, token)
    threading.Thread(target=sender_loop, args=(path, api), daemon=True).start()
    delay = 1
    while True:
        try:
            game.expire()
            for flight in game.db.execute(
                "SELECT * FROM flights WHERE stop IS NOT NULL AND sent=0"
            ).fetchall():
                bot.queue(
                    f"flight:{flight['id']}",
                    "sendMessage",
                    chat_id=flight["uid"],
                    text=flight["summary"],
                    reply_markup=keyboard(game, flight["uid"], "/crash"),
                )
                game.db.execute("UPDATE flights SET sent=1 WHERE id=?", (flight["id"],))
            active = game.db.execute("SELECT 1 FROM flights WHERE stop IS NULL").fetchone()
            offset = game.db.execute("SELECT offset FROM cursor_state").fetchone()[0]
            bot.batch(
                api.call(
                    "getUpdates",
                    offset=offset,
                    timeout=1 if active else 20,
                    limit=50,
                    allowed_updates=UPDATES,
                )
            )
            delay = 1
        except (OSError, http.client.HTTPException, RemoteError, ValueError, KeyError) as err:
            if isinstance(err, RemoteError) and err.status in (409, 401):
                raise SystemExit(err.code)
            print("Ошибка Bot API", getattr(err, "code", type(err).__name__), flush=True)
            time.sleep(delay)
            delay = min(30, delay * 2)


if __name__ == "__main__":
    main()
