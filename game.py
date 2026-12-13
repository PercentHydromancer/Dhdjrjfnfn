"""Дуэли на внутреннем балансе. Все изменения матча и баланса атомарны."""

import secrets
import time

import benefits
from arena import Arena, lineup
from crash import Flights
from prizes import GAMES, Prizes, number
from wallet import RuleError, Wallet


class GiftBattle(Wallet, Prizes, Flights, Arena):
    def __init__(self, path, clock=time.time):
        super().__init__(path)
        self.clock = clock
        self.setup_items()
        self.setup_flights()
        self.setup_arena()
        benefits.setup(self.db)
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS login_codes(key TEXT PRIMARY KEY,uid INTEGER UNIQUE,profile TEXT,expires REAL);
        CREATE TABLE IF NOT EXISTS app_access(key TEXT PRIMARY KEY,profile TEXT,expires REAL);
        CREATE TABLE IF NOT EXISTS portraits(uid INTEGER PRIMARY KEY,url TEXT);
        CREATE TABLE IF NOT EXISTS greetings(uid INTEGER,mid INTEGER,PRIMARY KEY(uid,mid));
        CREATE TABLE IF NOT EXISTS profiles(uid INTEGER PRIMARY KEY,nick TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS payouts(id INTEGER PRIMARY KEY, uid INTEGER NOT NULL,amount INTEGER NOT NULL,event TEXT UNIQUE NOT NULL,status TEXT DEFAULT 'approved',created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS alerts(uid INTEGER,action TEXT,PRIMARY KEY(uid,action));
        CREATE TABLE IF NOT EXISTS battles (
          id INTEGER PRIMARY KEY,
          owner INTEGER NOT NULL,
          stake INTEGER NOT NULL CHECK(stake>0),
          deadline INTEGER NOT NULL,
          status TEXT NOT NULL DEFAULT 'open',
          rival INTEGER,
          winner INTEGER
        );
        CREATE UNIQUE INDEX IF NOT EXISTS pending ON battles(owner) WHERE status='open';
        CREATE TABLE IF NOT EXISTS actions (
          action_id TEXT PRIMARY KEY, uid INTEGER NOT NULL,
          cmd TEXT NOT NULL, result TEXT NOT NULL
        );
        """)

    def expire(self):
        with self.transaction():
            for flight in self.db.execute("SELECT * FROM flights WHERE stop IS NULL").fetchall():
                self.settle_flight(flight)
            for row in self.db.execute(
                """SELECT * FROM battles WHERE status='open'
                                          AND deadline<=?""",
                (int(self.clock()),),
            ).fetchall():
                self._refund(row, "expired")

    def _refund(self, row, state):
        bid = row["id"]
        self.db.execute("UPDATE battles SET status=? WHERE id=?", (state, bid))
        self._post(row["owner"], row["stake"], f"Возврат #{bid}", f"return:{bid}")

    def execute(self, uid, cmd, action_id):
        """Повтор одного и того же события возвращает сохранённый результат."""
        self.expire()
        with self.transaction():
            prev = self.db.execute(
                "SELECT * FROM actions WHERE action_id=?", (action_id,)
            ).fetchone()
            if prev:
                if prev["uid"] != uid or prev["cmd"] != cmd:
                    raise RuleError("Конфликт события.")
                return prev["result"]
            self.db.execute("SAVEPOINT turn")
            try:
                reply = self._run(uid, cmd, action_id)
            except RuleError as error:
                self.db.execute("ROLLBACK TO turn")
                reply = str(error)
            self.db.execute("RELEASE turn")
            self.db.execute("INSERT INTO actions VALUES(?,?,?,?)", (action_id, uid, cmd, reply))
            return reply

    def _run(self, uid, cmd, action):
        args = cmd.strip().split()
        name = args[0].lower() if args else "/start"
        if name == "/start":
            return (
                "🎁 Добро пожаловать в Gift Battle!\n\n"
                "Открывай кейсы, собирай подарки и участвуй в батлах один на один. "
                "В батле все подарки достаются победителю.\n\n"
                "С какого кейса начнёшь?"
            )
        if name == "/help":
            return (
                f"🎁 Gift Battle  ·  {self.balance(uid)} ⭐\n\n"
                "/profile — баланс и история\n/cases — кейсы со звёздами\n"
                "/games — игры и ставки\n/settings — настройки\n\n"
                "Игровые звёзды действуют внутри Gift Battle. Заявки на вывод через /withdraw."
            )
        if args:
            mode = {"/battle": "duel", "/versus": "duel", "/join": "duel", "/upgrade": "boost"}.get(
                name, name[1:] if name.startswith("/") else ""
            )
            if name == "/case" and len(args) == 2:
                mode = f"case{number(args[1])}"
            if (mode in GAMES or name == "/case") and mode in self.disabled():
                raise RuleError("Этот режим временно отключён. Выбери другой в /games или /cases.")
            if name in ("/crash", "/take"):
                return self.flight_command(uid, args, action)
            if name in ("/draft", "/versus"):
                return self.prepare_match(uid, args)
            if name == "/case" and len(args) == 3:
                return self.bundle(uid, args, action)
            if name == "/sellset" and len(args) == 2:
                return self.sellset(uid, number(args[1]))
            answer = self.prize_command(uid, args, action)
            if answer is not None:
                return answer
        if name in ("/deposit", "/paysupport"):
            return "Нажми «+» у баланса. Счета XTR доступны только в боте Mechagram."
        if name == "/balance":
            return f"Доступно {self.balance(uid)} ⭐"
        if name == "/history":
            return (
                "\n".join(f"{r['amount']:+} ⭐ · {r['reason']}" for r in self.history(uid))
                or "Операций пока нет."
            )
        if name == "/list":
            rows = self.db.execute(
                """SELECT * FROM battles WHERE status='open'
                                      ORDER BY (owner=?) DESC,id DESC LIMIT 10""",
                (uid,),
            )
            entries = (
                "\n".join(
                    f"#{r['id']}  ·  {r['stake']} ⭐  ·  "
                    + (lineup(self.plan(r["id"])) or "Монета")
                    + " · "
                    + ("/cancel " if uid == r["owner"] else "/join ")
                    + str(r["id"])
                    for r in rows
                )
                or "Пока нет батлов. Создай свой через /draft."
            )
            return "Батлы · Выше сумма — все подарки твои. При равенстве — жребий.\n" + entries
        if name not in ("/battle", "/join", "/cancel", "/result"):
            raise RuleError("Список команд — /start")
        if len(args) != 2 or not args[1].isascii() or not args[1].isdigit() or len(args[1]) > 15:
            raise RuleError(f"Укажи целое число, например {name} 10.")
        n = int(args[1])
        if name == "/battle":
            if not 1 <= n <= 1000000:
                raise RuleError("Ставка от 1 до 1 000 000 ⭐.")
            old = self.db.execute(
                "SELECT id FROM battles WHERE owner=? AND status='open'", (uid,)
            ).fetchone()
            if old:
                raise RuleError(f"У тебя уже есть дуэль #{old[0]}. Отмена — /cancel {old[0]}.")
            bid = self.db.execute(
                "INSERT INTO battles(owner,stake,deadline) VALUES(?,?,?)",
                (uid, n, int(self.clock()) + 600),
            ).lastrowid
            self._post(uid, -n, f"Ставка #{bid}", f"owner:{bid}")
            return (
                f"⚔️ Дуэль #{bid} · ставка {n} ⭐ · банк {2 * n} ⭐\n"
                f"Сопернику — /join {bid}\nОтменить — /cancel {bid}\n"
                "Если за 10 минут никто не присоединится, ставка вернётся."
            )
        row = self.db.execute("SELECT * FROM battles WHERE id=?", (n,)).fetchone()
        if not row:
            raise RuleError("Дуэль не найдена.")
        owner, stake = row["owner"], row["stake"]
        if name == "/result":
            if uid not in (owner, row["rival"]):
                raise RuleError("Итог доступен участникам.")
            if row["status"] == "open":
                return f"Дуэль #{n} ждёт соперника."
            if row["winner"] is None:
                return f"Дуэль #{n} закрыта. Ставка возвращена."
            if self.plan(n):
                return self.db.execute(
                    "SELECT summary FROM rounds WHERE uid=? AND summary LIKE ?",
                    (uid, f"Батл #{n} · %"),
                ).fetchone()[0]
            return self._result(n, stake, row["winner"] == uid)
        if row["status"] != "open":
            raise RuleError("Дуэль уже закрыта.")
        if name == "/cancel":
            if owner != uid:
                raise RuleError("Отменить дуэль может только её создатель.")
            self._refund(row, "cancelled")
            return f"Возвращено {stake} ⭐."
        if owner == uid:
            raise RuleError("Нельзя принять свою дуэль.")
        self._post(uid, -stake, f"Ставка #{n}", f"rival:{n}")
        if keys := self.plan(n):
            return self.finish_match(row, uid, keys, action)
        winner = secrets.choice((owner, uid))
        self.db.execute(
            "UPDATE battles SET rival=?,winner=?,status='done' WHERE id=?", (uid, winner, n)
        )
        self._post(winner, 2 * stake, f"Банк #{n}", f"bank:{n}")
        for player in (owner, uid):
            self._record(
                player,
                action,
                f"duel-{int(player == winner)}",
                self._result(n, stake, winner == player),
            )
        return self._result(n, stake, winner == uid)

    @staticmethod
    def _result(bid, stake, won):
        return f"Дуэль #{bid} · " + (
            f"🏆 Ты выиграл банк {stake * 2} ⭐ (+{stake} ⭐)."
            if won
            else f"Победил соперник. Твоя ставка {stake} ⭐ перешла в банк."
        )
