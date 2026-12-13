"""Игровые предметы и серверные таблицы шансов."""

import math
import re
import secrets

from wallet import RuleError

ICONS = ["💜", "⚡", "💎", "👑", "🌙", "🪐", "🚀", "🌟", "🍀", "🔥", "🏆", "🔮"]
NAMES = [
    "Сердце",
    "Молния",
    "Алмаз",
    "Корона",
    "Луна",
    "Сатурн",
    "Ракета",
    "Сверхновая",
    "Клевер",
    "Пламя",
    "Кубок",
    "Сфера",
]
CASES = {
    1: ("Неон", 20),
    2: ("Орбита", 50),
    3: ("Фортуна", 100),
    4: ("Клевер", 10),
    5: ("Лава", 200),
    6: ("Аврора", 500),
}
ODDS = (12, 12, 11, 7, 10, 33, 4, 4, 3, 2, 1, 1)
COLLECTIBLES = (
    "Santa Hat",
    "Jelly Bunny",
    "Berry Box",
    "Eternal Rose",
    "Magic Potion",
    "Kissed Frog",
    "Perfume Bottle",
    "Signet Ring",
    "Astral Shard",
    "Durov's Cap",
    "Precious Peach",
    "Diamond Ring",
)
NEON = (10, 12, 15, 16, 18, 20, 25, 31, 40, 50, 75, 100)
DROPS = {
    1: NEON,
    2: (20, 30, 35, 40, 45, 50, 65, 85, 100, 150, 185, 250),
    3: tuple(5 * v for v in NEON),
    4: (5, 6, 7, 8, 9, 10, 13, 17, 20, 25, 35, 50),
    5: tuple(10 * v for v in NEON),
    6: tuple(25 * v for v in NEON),
}
MULT = (2, 3, 5)
GAMES = {
    "crash": "Краш",
    "boost": "Апгрейд",
    "duel": "Батлы",
    "plinko": "Плинко",
    "dice": "Кубик",
    "wheel": "Колесо",
}
MODES = {**GAMES, **{f"case{i}": "Кейс «" + v[0] + "»" for i, v in CASES.items()}}
BINS = (4, 1, 0, 1, 4)
WHEEL = (0, 2, 0, 1, 0, 4, 0, 2, 0, 1)
RULES = {
    "plinko": "Шар проходит четыре ряда. Крайние лунки ×4 (12,5%), соседние ×1 (50%), центр ×0 (37,5%).",
    "dice": "Выбери 1–3 или 4–6. Шанс 50%. Угадал — получаешь двойную ставку, иначе теряешь её.",
    "wheel": "Десять равных секторов. ×0 — 50%, ×1 — 20%, ×2 — 20%, ×4 — 10%.",
}
MAX_VALUE = 1000000


def catalog():
    return [
        {
            "id": i,
            "name": title,
            "cost": cost,
            "drops": [{"value": v, "chance": p} for p, v in zip(ODDS, DROPS[i], strict=True)],
        }
        for i, (title, cost) in CASES.items()
    ]


def item_name(icon):
    if icon >= 12:
        return COLLECTIBLES[icon - 12]
    return ICONS[icon] + " " + NAMES[icon]


def target_icon(icon, factor):
    if icon >= 12:
        return 12 + (icon - 12 + factor) % 12
    target = {2: 2, 3: 7, 5: 11}[factor]
    return target if icon != target else 3


def number(s):
    if not s.isascii() or not s.isdecimal() or len(s) > 15:
        raise RuleError("Нужно целое положительное число.")
    return int(s)


class Prizes:
    def setup_items(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS case_results(action TEXT PRIMARY KEY, item_id INTEGER UNIQUE NOT NULL, cost INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS album(uid INTEGER NOT NULL, figure INTEGER NOT NULL, copies INTEGER NOT NULL DEFAULT 1, PRIMARY KEY(uid,figure));
        CREATE TABLE IF NOT EXISTS paused(mode TEXT PRIMARY KEY);
        CREATE TABLE IF NOT EXISTS admin_log(
            id INTEGER PRIMARY KEY, ref TEXT UNIQUE NOT NULL, detail TEXT NOT NULL, created TEXT DEFAULT CURRENT_TIMESTAMP);
        CREATE TABLE IF NOT EXISTS preferences(uid INTEGER PRIMARY KEY, motion INTEGER NOT NULL);
        CREATE TABLE IF NOT EXISTS items(
            id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, icon INTEGER NOT NULL,
            value INTEGER NOT NULL CHECK(value>0), status TEXT NOT NULL DEFAULT 'held');
        CREATE INDEX IF NOT EXISTS owned ON items(uid,status,id);
        CREATE TABLE IF NOT EXISTS rounds(
            id INTEGER PRIMARY KEY, uid INTEGER NOT NULL, action TEXT NOT NULL,
            clip TEXT NOT NULL, summary TEXT NOT NULL, UNIQUE(uid,action));
        """)

    def album(self, uid):
        owned = dict(
            self.db.execute(
                "SELECT icon-12,count(*) FROM items WHERE uid=? AND status='held' GROUP BY icon",
                (uid,),
            )
        )
        return [{"name": name, "count": owned.get(i, 0)} for i, name in enumerate(COLLECTIBLES)]

    def disabled(self):
        return [r[0] for r in self.db.execute("SELECT mode FROM paused ORDER BY mode")]

    def arcade(self, uid, args, action):
        kind = args[0][1:].lower()
        if len(args) == 1:
            return f"{GAMES[kind]} · {self.balance(uid)} ⭐\n{RULES[kind]}\nВыбери ставку."
        stake = number(args[1])
        if not 1 <= stake <= 100000:
            raise RuleError("Ставка от 1 до 100 000 ⭐.")
        if kind == "dice" and len(args) == 2:
            return f"🎲 Ставка {stake} ⭐. Выбери диапазон. Шанс 50%, выигрыш ×2."
        if (kind == "dice" and (len(args) != 3 or args[2] not in ("low", "high"))) or (
            kind != "dice" and len(args) != 2
        ):
            raise RuleError("Выбери игру в /games.")
        self._post(uid, -stake, GAMES[kind], "arcade:" + action)
        if kind == "plinko":
            # 16 equally likely paths. Number of right turns determines the bin.
            result = secrets.randbelow(16)
            multiplier = BINS[result.bit_count()]
            detail = f"Лунка {result.bit_count() + 1} · ×{multiplier}"
        elif kind == "dice":
            result = secrets.randbelow(6) + 1
            high = args[2] == "high"
            multiplier = 2 if (result >= 4) == high else 0
            detail = f"Выбор {'4–6' if high else '1–3'} · выпало {result}"
        else:
            result = secrets.randbelow(len(WHEEL))
            multiplier = WHEEL[result]
            detail = f"Сектор ×{multiplier}"
        amount = multiplier * stake
        if amount:
            self._post(uid, amount, "Приз · " + GAMES[kind], "arcade-win:" + action)
        return self._record(
            uid,
            action,
            f"{kind}-{result}",
            f"{GAMES[kind]} · {detail}\nСтавка {stake} ⭐ · Приз {amount} ⭐\nИтог {amount - stake:+} ⭐ · Баланс {self.balance(uid)} ⭐",
        )

    def motion(self, uid):
        pref = self.db.execute("SELECT motion FROM preferences WHERE uid=?", (uid,)).fetchone()
        return pref is None or bool(pref[0])

    def stats(self, uid):
        row = self.db.execute(
            """SELECT count(*), coalesce(sum(CASE WHEN r.clip LIKE 'show-%' THEN json_array_length(s.payload,'$.keys') ELSE r.clip LIKE 'stars-%' OR r.clip LIKE 'case-%' END),0),
                        coalesce(sum(r.clip='duel-1' OR (json_array_length(s.payload,'$.players')=2 AND json_extract(s.payload,'$.winner')=r.uid)),0) FROM rounds r LEFT JOIN shows s ON s.action=r.action WHERE r.uid=?""",
            (uid,),
        ).fetchone()
        return {"rounds": row[0], "cases": row[1], "wins": row[2]}

    def drop(self, uid, action):
        row = self.db.execute(
            """SELECT i.id, i.value, i.icon, c.cost FROM case_results c JOIN items i ON i.id=c.item_id
            WHERE i.uid=? AND c.action=? AND i.status='held'""",
            (uid, action),
        ).fetchone()
        return dict(row) if row else None

    def held(self, uid):
        return [
            dict(r)
            for r in self.db.execute(
                "SELECT id,icon,value FROM items WHERE uid=? AND status='held' ORDER BY id DESC",
                (uid,),
            )
        ]

    def _item(self, uid, i):
        r = self.db.execute(
            "SELECT * FROM items WHERE uid=? AND id=? AND status='held'", (uid, i)
        ).fetchone()
        if not r:
            raise RuleError("Подарка уже нет в твоём инвентаре.")
        return r

    def _give(self, uid, icon, value):
        return self.db.execute(
            "INSERT INTO items(uid,icon,value) VALUES(?,?,?)", (uid, icon, value)
        ).lastrowid

    def _record(self, uid, action, clip, summary):
        self.db.execute(
            "INSERT INTO rounds(uid,action,clip,summary) VALUES(?,?,?,?)",
            (uid, action, clip, summary),
        )
        return summary

    def clip(self, uid, action):
        row = self.db.execute(
            "SELECT clip FROM rounds WHERE uid=? AND action=?", (uid, action)
        ).fetchone()
        return row[0] if row else None

    def prize_command(self, uid, args, action):
        name = args[0].lower()
        if name == "/item" and len(args) == 2:
            row = self._item(uid, number(args[1]))
            text = f"{item_name(row['icon'])} #{row['id']} · {row['value']} ⭐\n"
            for m in MULT:
                if row["value"] * m <= MAX_VALUE:
                    text += f"\n×{m} → {item_name(target_icon(row['icon'], m))} · {row['value'] * m} ⭐ · шанс 1 из {m}"
            return text + "\n\nПри неудаче подарок сгорает. Обмен сразу зачисляет его стоимость."
        if name == "/rounds":
            rows = self.db.execute(
                "SELECT summary FROM rounds WHERE uid=? ORDER BY id DESC LIMIT 8", (uid,)
            )
            return "\n\n".join(r[0] for r in rows) or "Ещё нет завершённых раундов."
        if name == "/inventory" or (name == "/upgrade" and len(args) == 1):
            inv = self.held(uid)
            if not inv:
                return "Инвентарь пуст. Получи подарок в /cases. Апгрейд звёзд доступен в /games."
            page = min(number(args[1]) if len(args) == 2 else 0, (len(inv) - 1) // 6)
            total = len(inv)
            inv = inv[page * 6 : page * 6 + 6]
            lines = [f"#{x['id']}  {item_name(x['icon'])}  ·  {x['value']} ⭐" for x in inv[:12]]
            return (
                "🎒 Инвентарь · "
                + str(total)
                + "\n"
                + "\n".join(lines)
                + f"\n\n/upgrade {inv[0]['id']} 2 — удвоить с шансом 50%\n"
                f"/sell {inv[0]['id']} — обменять на игровые звёзды\n"
                "Множители ×2, ×3 и ×5. Шанс 1 из 2, 3 или 5. При неудаче подарок сгорает."
            )
        if name == "/collection":
            entries = self.album(uid)
            score = sum(1 for x in entries if x["count"])
            return f"Коллекция · {score} из 12\nИгровые предметы в /inventory.\n\n" + "\n".join(
                f"{e['name']}  ·  ×{e['count']}" if e["count"] else e["name"] + "  ·  ещё нет"
                for e in entries
            )
        if name == "/withdraw":
            return "Вывод на счёт игрока недоступен. Mechagram разрешает вывод звёзд бота только его владельцу. Баланс не изменился."
        if name == "/profile":
            info = self.stats(uid)
            return (
                f"👤 Профиль · ID {uid}\nБаланс {self.balance(uid)} ⭐\n"
                f"Раундов {info['rounds']} · Кейсов {info['cases']} · Побед в батлах {info['wins']}"
            )
        if name == "/games":
            return "🎮 Выбери игру. Правила и шансы указаны до ставки."
        if name[1:] in RULES and name.startswith("/"):
            return self.arcade(uid, args, action)
        if name in ("/settings", "/motion"):
            if name == "/motion" and len(args) == 2 and args[1] in ("0", "1"):
                self.db.execute(
                    "INSERT OR REPLACE INTO preferences VALUES(?,?)", (uid, int(args[1]))
                )
            return (
                "⚙️ Настройки\nАнимации " + ("включены" if self.motion(uid) else "выключены") + "."
            )
        if name == "/boost":
            if len(args) == 1:
                return (
                    f"🚀 Апгрейд · {self.balance(uid)} ⭐\nВыбери ставку. При неудаче она сгорает."
                )
            stake = number(args[1])
            if not 1 <= stake <= 2**53 - 1:
                raise RuleError("Укажи целую ставку от 1 ⭐.")
            if len(args) == 2:
                return f"Ставка {stake} ⭐. Выбери множитель. При неудаче ставка сгорает."
            if len(args) != 3 or not re.fullmatch(r"[0-9]{1,14}([.,][0-9]{1,2})?", args[2]):
                raise RuleError("Укажи множитель от ×1,01 с точностью до сотых.")
            units, _, fraction = args[2].replace(",", ".").partition(".")
            points = int(units) * 100 + int(fraction.ljust(2, "0"))
            payout = stake * points // 100
            if points < 101 or stake * points > 2**53 - 1 or payout <= stake:
                raise RuleError(
                    "Проверь множитель. Выигрыш должен превышать ставку хотя бы на 1 ⭐."
                )
            m = str(points // 100) + (f".{points % 100:02d}".rstrip("0") if points % 100 else "")
            self._post(uid, -stake, f"Апгрейд ×{m}", "boost:" + action)
            # Equal expected stake and return, even after rounding down to whole stars.
            divisor = math.gcd(stake, payout)
            won = secrets.randbelow(payout // divisor) < stake // divisor
            if won:
                self._post(uid, payout, "Выигрыш в апгрейде", "boost-win:" + action)
            return self._record(
                uid,
                action,
                f"upgrade-{m}-{int(won)}",
                f"Апгрейд ×{m} · ставка {stake} ⭐\n"
                + (f"Выпало {payout} ⭐" if won else "Неудача")
                + f" · Итог {payout - stake if won else -stake:+} ⭐ · Баланс {self.balance(uid)} ⭐",
            )
        if name == "/cases" or (name == "/case" and len(args) == 1):
            lines = [
                f"🎁 Кейсы · Баланс {self.balance(uid)} ⭐",
                "Выбери кейс, чтобы увидеть все 12 призов и шансы. Подарок остаётся в игровом инвентаре. Перевода в Telegram нет.",
            ]
            for case in sorted(catalog(), key=lambda x: x["cost"]):
                paused = " · пауза" if "case" + str(case["id"]) in self.disabled() else ""
                lines.append(
                    f"{case['name']} · {case['cost']} ⭐ · до {case['drops'][-1]['value']} ⭐{paused}"
                )
            return "\n".join(lines)
        if name == "/odds":
            if len(args) != 2 or (key := number(args[1])) not in CASES:
                raise RuleError("Выбери кейс в /cases.")
            case = catalog()[key - 1]
            return (
                f"🎁 {case['name']} · {case['cost']} ⭐\nУказаны стоимость обмена и шанс.\n\n"
                + "\n".join(
                    f"{gift} · {d['value']} ⭐ · {d['chance']}%"
                    for gift, d in zip(COLLECTIBLES, case["drops"])
                )
            )
        if name == "/case":
            if len(args) != 2 or (key := number(args[1])) not in CASES:
                raise RuleError("Список кейсов — /cases")
            case = catalog()[key - 1]
            self._post(uid, -case["cost"], "Кейс «" + case["name"] + "»", "case:" + action)
            roll = secrets.randbelow(100)
            for figure, d in enumerate(case["drops"]):
                roll -= d["chance"]
                if roll < 0:
                    break
            value = d["value"]
            iid = self._give(uid, 12 + figure, value)
            self.db.execute("INSERT INTO case_results VALUES(?,?,?)", (action, iid, case["cost"]))
            return self._record(
                uid,
                action,
                f"stars-{key}-{value}",
                f"{COLLECTIBLES[figure]}  ·  #{iid}\nКейс «{case['name']}» · −{case['cost']} ⭐\nПри продаже за {value} ⭐ итог {value - case['cost']:+} ⭐.\nПодарок уже в инвентаре.",
            )
        if name in ("/upgrade", "/sell"):
            if len(args) != (3 if name == "/upgrade" else 2):
                raise RuleError("Выбери подарок в /inventory.")
            iid = number(args[1])
            row = self._item(uid, iid)
            value = row["value"]
            if name == "/sell":
                self.db.execute("UPDATE items SET status='sold' WHERE id=?", (iid,))
                self._post(uid, value, f"Обмен #{iid}", "sell:" + str(iid))
                return f"Обмен #{iid} · +{value} ⭐. Баланс {self.balance(uid)} ⭐."
            m = number(args[2])
            if m not in MULT or value * m > MAX_VALUE:
                raise RuleError("Выбери ×2, ×3 или ×5. Максимум за подарок 1 000 000 ⭐.")
            self.db.execute("UPDATE items SET status='used' WHERE id=?", (iid,))
            win = secrets.randbelow(m) == 0
            summary = f"Апгрейд #{iid} · ×{m} · "
            if win:
                icon = target_icon(row["icon"], m)
                new = self._give(uid, icon, value * m)
                self.db.execute("INSERT INTO case_results VALUES(?,?,?)", (action, new, value))
                summary += f"Успех!\n{item_name(icon)} #{new} · {value * m} ⭐ в инвентаре · +{value * (m - 1)} ⭐ к стоимости"
            else:
                summary += f"Неудача. Подарок на {value} ⭐ сгорел."
            return self._record(uid, action, f"upgrade-{m}-{int(win)}", summary)
        return None
