"""Server-timed flights. Amounts are integer stars, multipliers are hundredths."""

import math
import secrets

from prizes import number
from wallet import RuleError

RULE = "Общий старт каждые 15 секунд. На ×100 полёт завершается с выплатой. Забери ставку с множителем до крушения. После него ставка сгорает. Автовыход срабатывает на выбранной отметке. Шанс дойти до ×2 — 50%, до ×5 — 20%, до ×10 — 10%. Выплата округляется вниз."
TARGETS = (150, 200, 300, 500, 1000)


def factor(elapsed):
    return int(100 * math.exp(min(72, max(0, elapsed)) / 5))


PERIOD = 15
CAP = 10000
PACE = 2


def live_factor(elapsed):
    return min(CAP, int(100 * math.exp(min(10, max(0, elapsed)) / PACE)))


def end_time(row):
    return row["start"] + PACE * math.log(min(CAP, row["ceiling"] + 1) / 100)


class Flights:
    def setup_flights(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS launches(start INTEGER PRIMARY KEY, ceiling INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS flights(
         id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, stake INTEGER NOT NULL,
         start REAL NOT NULL, target INTEGER NOT NULL, ceiling INTEGER NOT NULL,
         stop INTEGER, paid INTEGER, summary TEXT, sent INTEGER DEFAULT 0);
        CREATE UNIQUE INDEX IF NOT EXISTS active_flight ON flights(uid) WHERE stop IS NULL;
        CREATE INDEX IF NOT EXISTS flight_time ON flights(start);
        CREATE INDEX IF NOT EXISTS player_flights ON flights(uid,id);
        """)

    def schedule(self, now):
        """Call inside a write transaction. Never regenerate a scheduled result."""
        last = self.db.execute("SELECT max(start) FROM launches").fetchone()[0]
        if last is None:
            start = int(now) + PERIOD
        elif last <= now:
            start = last + PERIOD * (1 + int((now - last) // PERIOD))
        else:
            start = last
        if start != last:
            limit = min(CAP, 100000000 // (secrets.randbelow(1000000) + 1))
            self.db.execute("INSERT INTO launches VALUES(?,?)", (start, limit))
            self.db.execute(
                "DELETE FROM launches WHERE start<? AND start NOT IN (SELECT start FROM flights WHERE stop IS NULL)",
                (start - 60 * PERIOD,),
            )
        return start

    def live_round(self, uid):
        with self.transaction():
            now = self.clock()
            upcoming = self.schedule(now)
            rows = self.db.execute(
                "SELECT * FROM launches WHERE start<=? ORDER BY start DESC LIMIT 17", (now,)
            ).fetchall()
            last = rows[0] if rows else None
            phase = "open"
            start = upcoming
            if last and now < end_time(last) + 1.4:
                start = last["start"]
                phase = "live" if now < end_time(last) else "ended"
            for bet in self.db.execute(
                "SELECT * FROM flights WHERE stop IS NULL AND start<=?", (now,)
            ).fetchall():
                self.settle_flight(bet, now=now)
            people = [
                dict(r)
                for r in self.db.execute(
                    """SELECT f.uid=? AS me,p.nick,f.stake,f.stop,f.paid
                FROM flights f LEFT JOIN profiles p ON p.uid=f.uid WHERE f.start=? ORDER BY me DESC,f.id""",
                    (uid, start),
                )
            ]
            history = [min(CAP, r["ceiling"] + 1) for r in rows if now >= end_time(r)][:16]
            return {
                "start": start,
                "elapsed": now - start,
                "phase": phase,
                "capped": phase == "ended" and last["ceiling"] == CAP,
                "history": history,
                "people": people,
                "flight": self.flight(uid),
                "balance": self.balance(uid),
                "paused": "crash" in self.disabled(),
            }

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
        data["launch"] = row["start"]
        compute = (
            live_factor
            if self.db.execute("SELECT 1 FROM launches WHERE start=?", (row["start"],)).fetchone()
            else factor
        )
        data["factor"] = row["stop"] or min(row["target"] or 100000001, compute(elapsed))
        return data

    def settle_flight(self, row, take=False, now=None):
        elapsed = (self.clock() if now is None else now) - row["start"]
        if elapsed < 0:
            return
        shared = self.db.execute("SELECT 1 FROM launches WHERE start=?", (row["start"],)).fetchone()
        current = live_factor(elapsed) if shared else factor(elapsed)
        target, limit, stake, uid, bid = (
            row[k] for k in ("target", "ceiling", "stake", "uid", "id")
        )
        if target and current >= target and target <= limit:
            stop = target
            result = "Автовыход"
        elif current > limit:
            stop = limit + 1
            result = "Крушение"
        elif shared and current == CAP:
            stop = CAP
            result = "Предел раунда"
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
        if len(args) not in (3, 4) or (
            (target := number(args[2])) != 0 and not 101 <= target <= 1000
        ):
            raise RuleError("Выбери автовыход в /crash.")
        now = self.clock()
        start = self.schedule(now)
        previous = self.db.execute(
            "SELECT * FROM launches WHERE start=?", (start - PERIOD,)
        ).fetchone()
        if (len(args) == 4 and number(args[3]) != start) or (
            previous and now < end_time(previous) + 1.4
        ):
            raise RuleError("Приём ставок закрыт. Дождись следующего раунда.")
        if row and row["start"] == start:
            raise RuleError("Ставка уже принята.")
        self._post(uid, -stake, "Краш · ставка", "flight:" + action)
        # Uniform draw gives P(reach x) = floor(100,000,000 / x) / 1,000,000.
        limit = self.db.execute("SELECT ceiling FROM launches WHERE start=?", (start,)).fetchone()[
            0
        ]
        bid = self.db.execute(
            "INSERT INTO flights(uid,stake,start,target,ceiling) VALUES(?,?,?,?,?)",
            (uid, stake, start, target, limit),
        ).lastrowid
        label = f"×{target / 100:g}" if target else "выключен"
        return f"🚀 Краш #{bid} · {stake} ⭐\nСтарт через {math.ceil(start - now)} с. Автовыход {label}. До ×2 примерно 1,4 с после старта.\nЗабрать раньше · /take {bid}"
