"""Server-timed flights. Amounts are integer stars, multipliers are hundredths."""

import math
import secrets

from prizes import number
from wallet import RuleError

RULE = "Забери ставку с множителем до крушения. После него ставка сгорает. Автовыход срабатывает на выбранной отметке. Шанс дойти до ×2 — 50%, до ×5 — 20%, до ×10 — 10%. Выплата округляется вниз."
TARGETS = (150, 200, 300, 500, 1000)


def factor(elapsed):
    return int(100 * math.exp(min(72, max(0, elapsed)) / 5))


class Flights:
    def setup_flights(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS flights(
         id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, stake INTEGER NOT NULL,
         start REAL NOT NULL, target INTEGER NOT NULL, ceiling INTEGER NOT NULL,
         stop INTEGER, paid INTEGER, summary TEXT, sent INTEGER DEFAULT 0);
        CREATE UNIQUE INDEX IF NOT EXISTS active_flight ON flights(uid) WHERE stop IS NULL;
        CREATE INDEX IF NOT EXISTS player_flights ON flights(uid,id);
        """)

    def flight(self, uid):
        row = self.db.execute(
            "SELECT id,stake,start,target,stop,paid,summary FROM flights WHERE uid=? ORDER BY id DESC LIMIT 1",
            (uid,),
        ).fetchone()
        if not row:
            return None
        data = dict(row)
        elapsed = self.clock() - data.pop("start")
        data["elapsed"] = elapsed
        data["factor"] = row["stop"] or min(row["target"] or 100000001, factor(elapsed))
        return data

    def settle_flight(self, row, take=False):
        elapsed = self.clock() - row["start"]
        current = factor(elapsed)
        target, limit, stake, uid, bid = (
            row[k] for k in ("target", "ceiling", "stake", "uid", "id")
        )
        if target and current >= target and target <= limit:
            stop = target
            result = "Автовыход"
        elif current > limit:
            stop = limit + 1
            result = "Крушение"
        elif take and elapsed >= 0:
            stop = current
            result = "Забрано"
        else:
            return
        amount = stake * stop // 100 if stop <= limit else 0
        if amount:
            self._post(uid, amount, "Краш · выплата", f"flight-win:{bid}")
        msg = f"Краш #{bid} · {result} ×{stop / 100:.2f}\nСтавка {stake} ⭐ · Выплата {amount} ⭐\nИтог {amount - stake:+} ⭐ · Баланс {self.balance(uid)} ⭐"
        self.db.execute(
            "UPDATE flights SET stop=?,paid=?,summary=? WHERE id=?", (stop, amount, msg, bid)
        )
        self._record(uid, f"flight:{bid}", "crash-" + str(stop), msg)

    def flight_command(self, uid, args, action):
        row = self.db.execute(
            "SELECT * FROM flights WHERE uid=? ORDER BY id DESC LIMIT 1", (uid,)
        ).fetchone()
        if args[0].lower() == "/take":
            if not row or len(args) != 2 or number(args[1]) != row["id"]:
                raise RuleError("Выбери текущий полёт.")
            if row["stop"] is None:
                self.settle_flight(row, True)
            f = self.flight(uid)
            if f["summary"]:
                self.db.execute("UPDATE flights SET sent=1 WHERE id=?", (row["id"],))
                return f["summary"]
            return "Идёт обратный отсчёт. Забрать можно после старта."
        if row and row["stop"] is None:
            return f"Уже идёт полёт #{row['id']} · /take {row['id']}"
        if len(args) == 1:
            return RULE + "\nВыбери ставку."
        stake = number(args[1])
        if not 1 <= stake <= 100000:
            raise RuleError("Ставка от 1 до 100 000 ⭐.")
        if len(args) == 2:
            return f"Ставка {stake} ⭐. Выбери автовыход. Свой порог ×2,35 — /crash {stake} 235. Без автовыхода — /crash {stake} 0."
        if len(args) != 3 or ((target := number(args[2])) != 0 and not 101 <= target <= 1000):
            raise RuleError("Выбери автовыход в /crash.")
        self._post(uid, -stake, "Краш · ставка", "flight:" + action)
        # Uniform draw gives P(reach x) = floor(100,000,000 / x) / 1,000,000.
        limit = 100000000 // (secrets.randbelow(1000000) + 1)
        bid = self.db.execute(
            "INSERT INTO flights(uid,stake,start,target,ceiling) VALUES(?,?,?,?,?)",
            (uid, stake, self.clock() + 1.5, target, limit),
        ).lastrowid
        label = f"×{target / 100:g}" if target else "выключен"
        return f"🚀 Краш #{bid} · {stake} ⭐\nСтарт через 1,5 с. Автовыход {label}. До ×2 примерно 3,5 с после старта.\nЗабрать раньше · /take {bid}"
