"""Owner-only Mechagram transfers, separate from player reservations."""

import re
import threading
from http.client import HTTPException

from wallet import RuleError

transfer_lock = threading.Lock()


def setup(g):
    g.db.execute("""CREATE TABLE IF NOT EXISTS owner_operations(
        ref TEXT PRIMARY KEY, actor INTEGER NOT NULL, amount INTEGER NOT NULL,
        state TEXT NOT NULL DEFAULT 'pending', owner INTEGER, remaining INTEGER,
        created TEXT DEFAULT CURRENT_TIMESTAMP)""")


def amount_of(balance):
    if not isinstance(balance, dict) or type(balance.get("amount")) != int or balance["amount"] < 0:
        raise RuleError("Не удалось проверить баланс Mechagram.")
    return balance["amount"]


def summary(g, req):
    setup(g)
    page = req.get("page", 0)
    if type(page) != int or not 0 <= page <= 1000000:
        raise RuleError("Проверь номер страницы.")
    stats = g.db.execute("""SELECT count(DISTINCT uid),count(*),coalesce(sum(amount),0)
       FROM orders WHERE charge IS NOT NULL""").fetchone()
    receipts = [
        dict(r)
        for r in g.db.execute(
            """SELECT o.uid,p.nick,o.amount,l.created AS paid
        FROM orders o LEFT JOIN profiles p ON p.uid=o.uid
        LEFT JOIN ledger l ON l.ref='xtr:'||o.charge AND l.uid=o.uid
        WHERE o.charge IS NOT NULL ORDER BY l.id DESC,o.rowid DESC LIMIT 20 OFFSET ?""",
            (20 * page,),
        )
    ]
    pending = g.db.execute(
        "SELECT ref,amount FROM owner_operations WHERE state='pending'"
    ).fetchone()
    return {
        "payments": receipts,
        "paymentTotals": list(stats),
        "page": page,
        "reserved": g.db.execute(
            "SELECT coalesce(sum(amount),0) FROM payouts WHERE status='approved'"
        ).fetchone()[0],
        "pending": dict(pending) if pending else None,
        "transfers": [
            dict(r)
            for r in g.db.execute(
                "SELECT amount,created,owner,state FROM owner_operations ORDER BY rowid DESC LIMIT 10"
            )
        ],
    }


def withdraw(g, api, actor, req):
    ref = req.get("ref")
    amount = req.get("amount")
    if (
        not isinstance(ref, str)
        or not re.fullmatch("[a-f0-9]{32}", ref)
        or type(amount) != int
        or not 0 < amount < 2**53
        or req.get("confirmed") is not True
    ):
        raise RuleError("Подтверди целую сумму вывода.")
    if not transfer_lock.acquire(blocking=False):
        raise RuleError("Перевод уже выполняется. Дождись результата.")
    try:
        setup(g)
        row = g.db.execute("SELECT * FROM owner_operations WHERE ref=?", (ref,)).fetchone()
        if row:
            if row["actor"] != actor or row["amount"] != amount:
                raise RuleError("Данные операции не совпадают.")
            if row["state"] == "paid":
                return dict(row)
            if row["state"] != "pending":
                raise RuleError("Перевод отклонён.")
        else:
            if g.db.execute("SELECT 1 FROM owner_operations WHERE state='pending'").fetchone():
                raise RuleError("Сначала проверь предыдущую операцию.")
            if amount > amount_of(api.call("getMyStarBalance")):
                raise RuleError("Недостаточно звёзд на счёте бота.")
            g.db.execute(
                "INSERT INTO owner_operations(ref,actor,amount) VALUES(?,?,?)", (ref, actor, amount)
            )
        try:
            result = api.call("withdrawStarBalance", amount=amount, request_id=ref)
            if (
                not isinstance(result, dict)
                or result.get("amount") != amount
                or type(result.get("owner_user_id")) != int
                or result["owner_user_id"] <= 0
            ):
                raise ValueError
            remaining = amount_of(result.get("balance"))
        except (OSError, HTTPException, ValueError, RuntimeError) as err:
            if getattr(err, "status", 0) in (400, 401, 403, 404) and not row:
                g.db.execute("UPDATE owner_operations SET state='rejected' WHERE ref=?", (ref,))
                raise RuleError("Mechagram отклонил вывод. Проверь баланс и права бота.") from None
            raise RuleError(
                "Ответ не получен. Нажми «Повторить перевод» для сверки с тем же номером."
            ) from None
        with g.transaction():
            g.db.execute(
                "UPDATE owner_operations SET state='paid',owner=?,remaining=? WHERE ref=?",
                (result["owner_user_id"], remaining, ref),
            )
            g.db.execute(
                "INSERT INTO admin_log(ref,detail) VALUES(?,?)",
                (
                    "owner:" + ref,
                    f"Вывод владельцу ID {result['owner_user_id']} · {amount} ⭐ · администратор {actor}",
                ),
            )
        return dict(g.db.execute("SELECT * FROM owner_operations WHERE ref=?", (ref,)).fetchone())
    finally:
        transfer_lock.release()
