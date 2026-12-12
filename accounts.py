"""Verified Mini App identities, live drops and reserved manual payouts."""

import hashlib
import hmac
import json
import re
import time
from urllib.parse import parse_qsl

from wallet import RuleError


def verify(raw, token):
    try:
        pairs = parse_qsl(raw, strict_parsing=True, max_num_fields=40)
        data = dict(pairs)
        if not token or len(data) != len(pairs):
            raise ValueError
        signature = data.pop("hash")
        check = "\n".join(k + "=" + v for k, v in sorted(data.items()))
        secret = hmac.digest(b"WebAppData", token.encode(), "sha256")
        if not hmac.compare_digest(
            signature, hmac.new(secret, check.encode(), hashlib.sha256).hexdigest()
        ):
            raise ValueError
        if not -30 <= time.time() - int(data["auth_date"]) <= 3600:
            raise ValueError
        user = json.loads(data["user"])
        if type(user["id"]) != int or not 0 < user["id"] < 2**53 or user.get("is_bot"):
            raise ValueError
        return user
    except (ValueError, TypeError, KeyError, AttributeError):
        raise PermissionError from None


def register(g, user):
    uid = user["id"]
    name = ("@" + user["username"] if user.get("username") else user.get("first_name")) or "Игрок"
    name = re.sub(r"[^\w @.\-]", "", name).strip()[:40] or "Игрок"
    g.db.execute(
        "INSERT INTO profiles VALUES(?,?) ON CONFLICT(uid) DO UPDATE SET nick=excluded.nick WHERE nick<>excluded.nick",
        (uid, name),
    )
    return name


def feed(g):
    return [
        dict(r)
        for r in g.db.execute(
            """SELECT i.id, i.icon-12 AS icon,i.value,coalesce(p.nick,'Игрок') AS nick FROM items i LEFT JOIN profiles p ON i.uid=p.uid WHERE i.icon BETWEEN 12 AND 23 ORDER BY i.id DESC LIMIT 20"""
        )
    ]


def reserve(g, uid, amount, event, bot=None):
    if type(amount) != int or not 1 <= amount <= 100000:
        raise RuleError("Укажи сумму от 1 до 100 000 ⭐.")
    with g.transaction():
        r = g.db.execute("SELECT * FROM payouts WHERE event=?", (event,)).fetchone()
        if r:
            if (r["uid"], r["amount"]) != (uid, amount):
                raise RuleError("Заявка уже существует.")
            if r["status"] != "approved":
                return f"Заявка №{r['id']} закрыта."
            n = r["id"]
        else:
            n = g.db.execute(
                "INSERT INTO payouts(uid,amount,event) VALUES(?,?,?)", (uid, amount, event)
            ).lastrowid
            g._post(uid, -amount, f"Резерв на вывод №{n}", f"reserve:{n}")
        text = f"Заявка №{n} одобрена. Зарезервировано {amount} ⭐. Для вывода напишите менеджеру @caude и укажите номер заявки. Выплата ещё не выполнена."
        if bot:
            bot.queue(f"payout:{n}", "sendMessage", chat_id=uid, text=text)
        return text


def finish(g, n, status):
    with g.transaction():
        r = g.db.execute("SELECT * FROM payouts WHERE id=? AND status='approved'", (n,)).fetchone()
        if not r or status not in ("paid", "returned"):
            raise RuleError("Нет открытой заявки.")
        if status == "returned":
            g._post(r["uid"], r["amount"], f"Возврат по заявке №{n}", f"release:{n}")
        g.db.execute("UPDATE payouts SET status=? WHERE id=?", (status, n))


if __name__ == "__main__":
    import os
    import sys

    from game import GiftBattle

    g = GiftBattle(os.environ["BATTLE_DB"])
    if len(sys.argv) == 3:
        finish(g, int(sys.argv[2]), sys.argv[1])
    else:
        for row in g.db.execute(
            "SELECT id,uid,amount,created FROM payouts WHERE status='approved'"
        ):
            print(*row)
