"""XTR приватки. Заказ, чек и начисление хранятся в одной базе."""

import secrets

import benefits
from wallet import RuleError

PACKS = (25, 50, 100, 250, 500)


class Orders:
    def __init__(self, game):
        self.game = game
        self.db = game.db
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS orders(
            payload TEXT PRIMARY KEY, event TEXT UNIQUE NOT NULL, uid INTEGER NOT NULL,
            amount INTEGER NOT NULL, charge TEXT UNIQUE, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS payment_review(
            charge TEXT PRIMARY KEY, uid INTEGER, payload TEXT, amount INTEGER);
        """)

    def invoice(self, uid, amount, event):
        if type(amount) != int or not 1 <= amount <= 100000:
            raise RuleError("Выбери пакет в /deposit.")
        with self.game.transaction():
            self.db.execute(
                """INSERT OR IGNORE INTO orders(payload,event,uid,amount)
                              VALUES(?,?,?,?)""",
                ("gb_" + secrets.token_hex(12), event, uid, amount),
            )
            order = self.db.execute("SELECT * FROM orders WHERE event=?", (event,)).fetchone()
            if order["uid"] != uid or order["amount"] != amount or order["charge"]:
                raise RuleError("Счёт уже использован.")
        return {
            "chat_id": uid,
            "title": "Gift Battle · пополнение",
            "description": f"{amount} игровых звёзд. Заявки на вывод обрабатывает @caude.",
            "currency": "XTR",
            "payload": order["payload"],
            "provider_token": "",
            "prices": [{"label": "Игровые звёзды", "amount": amount}],
        }

    def validate(self, uid, p):
        key = p.get("invoice_payload")
        if type(uid) != int or uid <= 0 or type(key) != str or type(p.get("total_amount")) != int:
            return False
        r = self.db.execute("SELECT * FROM orders WHERE payload=?", (key,)).fetchone()
        return bool(
            r
            and r["uid"] == uid
            and r["charge"] is None
            and p.get("currency") == "XTR"
            and p["total_amount"] == r["amount"]
            and 1 <= r["amount"] <= 100000
        )

    def settle(self, uid, p):
        charge = p.get("telegram_payment_charge_id")
        if type(charge) != str or not charge.strip():
            return "В платеже нет номера чека. Обратись в /paysupport."
        with self.game.transaction():
            key = p.get("invoice_payload")
            old = self.db.execute("SELECT * FROM orders WHERE charge=?", (charge,)).fetchone()
            if old and old["uid"] == uid and old["payload"] == key:
                return "Платёж уже зачислен. Проверь /balance."
            if old or not self.validate(uid, p):
                self.db.execute(
                    "INSERT OR IGNORE INTO payment_review VALUES(?,?,?,?)",
                    (charge, uid, str(key), str(p.get("total_amount"))),
                )
                return "Платёж требует сверки. См. /paysupport."
            amount = p["total_amount"]
            self.db.execute("UPDATE orders SET charge=? WHERE payload=?", (charge, key))
            self.game._post(uid, amount, "Пополнение XTR", "xtr:" + charge)
            benefits.commission(self.game, uid, amount, charge)
            extra = benefits.award(self.game, uid, amount, charge)
            return f"Зачислено {amount} ⭐.{extra} Баланс {self.game.balance(uid)} ⭐."

    def support(self, uid, contact):
        rows = self.db.execute(
            """SELECT payload,amount,charge FROM orders WHERE uid=?
                                ORDER BY rowid DESC LIMIT 5""",
            (uid,),
        )
        return (
            "По вопросам оплаты напиши "
            + contact
            + " и укажи номер заказа.\n"
            + "\n".join(
                f"{r[0]} · {r[1]} ⭐ · " + ("зачислено" if r[2] else "ожидает оплаты") for r in rows
            )
        )
