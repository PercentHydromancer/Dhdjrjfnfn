"""Persistent rewards and administrator binding."""

import os
import re
import secrets
from http.client import HTTPException

from accounts import register
from wallet import RuleError

TAG = "@GiftBattllesBot"
DAY = 86400


def setup(db):
    db.executescript("""
    CREATE TABLE IF NOT EXISTS first_admin(id INTEGER PRIMARY KEY CHECK(id=1),uid INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS daily(uid INTEGER PRIMARY KEY,claimed INTEGER NOT NULL);
    CREATE TABLE IF NOT EXISTS promos(code TEXT PRIMARY KEY,amount INTEGER NOT NULL,uses INTEGER NOT NULL,enabled INTEGER NOT NULL DEFAULT 1);
    CREATE TABLE IF NOT EXISTS redemptions(code TEXT,uid INTEGER,PRIMARY KEY(code,uid));
    CREATE TABLE IF NOT EXISTS links(uid INTEGER PRIMARY KEY,token TEXT UNIQUE NOT NULL);
    CREATE TABLE IF NOT EXISTS invites(uid INTEGER PRIMARY KEY,parent INTEGER NOT NULL,volume INTEGER NOT NULL DEFAULT 0,CHECK(uid<>parent));
    CREATE INDEX IF NOT EXISTS parents ON invites(parent);
    """)


def allowed(g, uid):
    fixed = os.getenv("GB_ADMIN_ID")
    if fixed:
        return fixed == str(uid)
    row = g.db.execute("SELECT uid FROM first_admin WHERE id=1").fetchone()
    return row is None or row[0] == uid


def bind(g, uid):
    with g.transaction():
        if not allowed(g, uid):
            raise PermissionError
        g.db.execute("INSERT OR IGNORE INTO first_admin VALUES(1,?)", (uid,))


def enter(bot, sender, text):
    g = bot.game
    uid = sender["id"]
    match = re.fullmatch(r"/start(?:@\w+)?\s+gb_([a-f0-9]{24})", text.strip(), re.IGNORECASE)
    if not match:
        return register(g, sender)
    with g.transaction():
        existing = g.db.execute("SELECT 1 FROM profiles WHERE uid=?", (uid,)).fetchone()
        nick = register(g, sender)
        parent = g.db.execute("SELECT uid FROM links WHERE token=?", (match[1].lower(),)).fetchone()
        if parent and not existing and parent[0] != uid:
            g.db.execute("INSERT INTO invites(uid,parent) VALUES(?,?)", (uid, parent[0]))
            bot.queue(
                f"invite:{uid}",
                "sendMessage",
                chat_id=parent[0],
                text=f"По вашей ссылке в Gift Battle зашёл {nick}. Вам начисляется 20% от его пополнений.",
            )
        return nick


def commission(g, uid, amount, charge):
    row = g.db.execute("SELECT parent,volume FROM invites WHERE uid=?", (uid,)).fetchone()
    if row:
        parent, total = row
        reward = (total + amount) // 5 - total // 5
        g.db.execute("UPDATE invites SET volume=volume+? WHERE uid=?", (amount, uid))
        if reward:
            g._post(parent, reward, "Бонус за приглашение · 20%", "invite-pay:" + charge)


def profile(g, uid):
    row = g.db.execute("SELECT token FROM links WHERE uid=?", (uid,)).fetchone()
    if not row:
        g.db.execute("INSERT OR IGNORE INTO links VALUES(?,?)", (uid, secrets.token_hex(12)))
        row = g.db.execute("SELECT token FROM links WHERE uid=?", (uid,)).fetchone()
    username = os.getenv("GB_BOT_USERNAME", "GiftBattlesBot")
    count, earned = g.db.execute(
        "SELECT count(*),coalesce(sum(volume/5),0) FROM invites WHERE parent=?", (uid,)
    ).fetchone()
    last = g.db.execute("SELECT claimed FROM daily WHERE uid=?", (uid,)).fetchone()
    return {
        "link": f"https://t.me/{username}?start=gb_{row[0]}",
        "friends": count,
        "earned": earned,
        "tag": TAG,
        "ready": last[0] + DAY if last else 0,
    }


def daily(bot, user):
    g = bot.game
    uid = user["id"]

    def tagged(person):
        return any(
            re.search(re.escape(TAG) + r"(?![a-z0-9_])", str(person.get(k, "")), re.IGNORECASE)
            for k in ("first_name", "last_name")
        )

    if not tagged(user):
        try:
            chat = bot.api.call("getChat", chat_id=uid)
        except (RuntimeError, OSError, HTTPException, ValueError):
            raise RuleError(
                f"Не удалось проверить имя. Добавь {TAG} и открой приложение заново через бота."
            ) from None
        if not isinstance(chat, dict) or chat.get("id") != uid or not tagged(chat):
            raise RuleError(f"Добавь {TAG} в имя Mechagram и заново открой приложение.")
    with g.transaction():
        now = int(g.clock())
        last = g.db.execute("SELECT claimed FROM daily WHERE uid=?", (uid,)).fetchone()
        if last and now < last[0] + DAY:
            raise RuleError("Бонус уже получен. Следующий доступен через 24 часа после получения.")
        g.db.execute("INSERT OR REPLACE INTO daily VALUES(?,?)", (uid, now))
        g._post(uid, 50, "Бонус за приписку", f"tag:{uid}:{now}")
    return "За приписку начислено 50 ⭐."


def code_of(value):
    if not isinstance(value, str) or not re.fullmatch(
        r"[a-zA-Zа-яА-ЯёЁ0-9_-]{3,24}", value.strip()
    ):
        raise RuleError("Промокод — от 3 до 24 букв, цифр, дефисов или подчёркиваний.")
    return value.strip().upper()


def change(g, req):
    code = code_of(req.get("code"))
    with g.transaction():
        if req["op"] == "newPromo":
            amount, uses = req.get("amount"), req.get("uses")
            if not all(type(v) == int and 1 <= v <= 100000 for v in (amount, uses)):
                raise RuleError("Сумма и лимит должны быть от 1 до 100 000.")
            if not g.db.execute(
                "INSERT OR IGNORE INTO promos(code,amount,uses) VALUES(?,?,?)", (code, amount, uses)
            ).rowcount:
                raise RuleError("Такой промокод уже существует.")
            detail = f"Создан {code} · {amount} ⭐ · лимит {uses}"
        else:
            if not g.db.execute(
                "UPDATE promos SET enabled=0 WHERE code=? AND enabled=1", (code,)
            ).rowcount:
                raise RuleError("Промокод уже выключен.")
            detail = f"Отключён {code}"
        g.db.execute(
            "INSERT INTO admin_log(ref,detail) VALUES(?,?)", (req["op"] + ":" + code, detail)
        )


def listing(g):
    return [
        dict(r)
        for r in g.db.execute(
            "SELECT *, (SELECT count(*) FROM redemptions r WHERE r.code=p.code) AS used FROM promos p ORDER BY rowid DESC"
        )
    ]


def redeem(g, uid, value):
    code = code_of(value)
    with g.transaction():
        row = g.db.execute(
            "SELECT amount,uses FROM promos WHERE code=? AND enabled=1", (code,)
        ).fetchone()
        if not row:
            raise RuleError("Промокод не найден или отключён.")
        if g.db.execute("SELECT 1 FROM redemptions WHERE code=? AND uid=?", (code, uid)).fetchone():
            raise RuleError("Ты уже активировал этот промокод.")
        if (
            g.db.execute("SELECT count(*) FROM redemptions WHERE code=?", (code,)).fetchone()[0]
            >= row["uses"]
        ):
            raise RuleError("Лимит активаций исчерпан.")
        g.db.execute("INSERT INTO redemptions VALUES(?,?)", (code, uid))
        g._post(uid, row["amount"], "Промокод " + code, f"promo:{uid}:{code}")
    return f"Промокод {code} · +{row['amount']} ⭐"
