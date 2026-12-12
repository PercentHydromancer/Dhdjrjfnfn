"""Журнал операций одного экземпляра Gift Battle."""

import sqlite3
from contextlib import contextmanager


class RuleError(ValueError):
    pass


class Wallet:
    def __init__(self, path):
        self.db = sqlite3.connect(path, isolation_level=None, timeout=10)
        self.db.row_factory = sqlite3.Row
        self.db.executescript("""
        PRAGMA journal_mode=WAL;
        CREATE TABLE IF NOT EXISTS ledger (
          id INTEGER PRIMARY KEY,
          uid INTEGER NOT NULL,
          amount INTEGER NOT NULL CHECK (amount != 0 AND typeof(amount) = 'integer'),
          reason TEXT NOT NULL,
          ref TEXT NOT NULL UNIQUE,
          created TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE INDEX IF NOT EXISTS ledger_user ON ledger(uid, id);
        """)

    @contextmanager
    def transaction(self):
        self.db.execute("BEGIN IMMEDIATE")
        try:
            yield
            self.db.commit()
        except BaseException:
            self.db.rollback()
            raise

    def balance(self, uid):
        return self.db.execute(
            "SELECT COALESCE(SUM(amount),0) FROM ledger WHERE uid=?", (uid,)
        ).fetchone()[0]

    def history(self, uid):
        return self.db.execute(
            """SELECT amount, reason, created FROM ledger
            WHERE uid=? ORDER BY id DESC LIMIT 10""",
            (uid,),
        ).fetchall()

    def _post(self, uid, amount, reason, ref):
        if not self.db.in_transaction:
            raise RuntimeError("Операция вне транзакции")
        if type(uid) is not int or uid <= 0 or type(amount) is not int or not amount:
            raise RuleError("Неверный игрок или сумма.")
        if self.balance(uid) + amount < 0:
            raise RuleError(
                f"Недостаточно звёзд. Нужно ещё {-amount - self.balance(uid)} ⭐. Баланс {self.balance(uid)} ⭐. Пополнение — /deposit."
            )
        self.db.execute(
            "INSERT INTO ledger(uid,amount,reason,ref) VALUES(?,?,?,?)", (uid, amount, reason, ref)
        )

    def credit_confirmed(self, uid, amount, receipt):
        """Вызывать только из доверенного обработчика подтверждений, не из чата."""
        if type(amount) is not int or not 1 <= amount <= 10**9 or not receipt:
            raise RuleError("Некорректное пополнение.")
        with self.transaction():
            ref = f"deposit:{receipt}"
            old = self.db.execute("SELECT uid, amount FROM ledger WHERE ref=?", (ref,)).fetchone()
            if old:
                if tuple(old) != (uid, amount):
                    raise RuleError("Данные подтверждения не совпадают.")
                return False
            self._post(uid, amount, "Пополнение", ref)
            return True
