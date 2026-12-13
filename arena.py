"""Case bundles and head-to-head matches. Called inside the game transaction."""

import json
import secrets

from prizes import CASES, COLLECTIBLES, DROPS, ODDS, number
from wallet import RuleError


def draw(key):
    roll = secrets.randbelow(100)
    for i, weight in enumerate(ODDS):
        roll -= weight
        if roll < 0:
            return {"key": key, "icon": i, "value": DROPS[key][i]}
    raise RuntimeError("Invalid probabilities")


def lineup(keys):
    return " · ".join(CASES[k][0] for k in keys)


def describe(items):
    return ", ".join(f"{COLLECTIBLES[d['icon']]} ({d['value']})" for d in items)


class Arena:
    def setup_arena(self):
        self.db.executescript("""
        CREATE TABLE IF NOT EXISTS sets(bid INTEGER PRIMARY KEY,keys_json TEXT NOT NULL);
        CREATE TABLE IF NOT EXISTS shows(id INTEGER PRIMARY KEY, action TEXT UNIQUE, payload TEXT NOT NULL);
        """)

    def plan(self, bid):
        row = self.db.execute("SELECT keys_json FROM sets WHERE bid=?", (bid,)).fetchone()
        return json.loads(row[0]) if row else []

    def show(self, uid, clip):
        if not clip or not clip.startswith("show-"):
            return None
        row = self.db.execute(
            "SELECT payload FROM shows WHERE id=?", (int(clip.split("-")[1]),)
        ).fetchone()
        data = json.loads(row[0]) if row else None
        return data if data and uid in data["players"] else None

    def save_show(self, action, data):
        n = self.db.execute(
            "INSERT INTO shows(action,payload) VALUES(?,?)", (action, json.dumps(data))
        ).lastrowid
        return f"show-{n}"

    def check_keys(self, keys):
        if not 1 <= len(keys) <= 5 or any(k not in CASES for k in keys):
            raise RuleError("Выбери от 1 до 5 кейсов.")
        if any(f"case{k}" in self.disabled() for k in keys):
            raise RuleError("Кейс на паузе. Выбери другой набор.")
        return sum(CASES[k][1] for k in keys)

    def bundle(self, uid, args, action):
        key, count = map(number, args[1:])
        if count not in (2, 3):
            raise RuleError("Можно открыть 1, 2 или 3 кейса.")
        cost = self.check_keys([key] * count)
        self._post(uid, -cost, f"{CASES[key][0]} ×{count}", "bundle:" + action)
        drops = [draw(key) for _ in range(count)]
        for d in drops:
            d["id"] = self._give(uid, 12 + d["icon"], d["value"])
        total = sum(i["value"] for i in drops)
        clip = self.save_show(
            action,
            {
                "players": [uid],
                "cost": cost,
                "lanes": [drops],
                "scores": [total],
                "keys": [key] * count,
                "winner": uid,
            },
        )
        return self._record(
            uid,
            action,
            clip,
            f"{CASES[key][0]} ×{count} · −{cost} ⭐\n{describe(drops)}\nВ инвентаре · Продажа за {total} ⭐ · Итог {total - cost:+} ⭐",
        )

    def sellset(self, uid, n):
        data = self.show(uid, f"show-{n}")
        if not data or data["players"] != [uid]:
            raise RuleError("Набор не найден.")
        items = [self._item(uid, x["id"]) for x in data["lanes"][0]]
        total = sum(x["value"] for x in items)
        self.db.executemany(
            "UPDATE items SET status='sold' WHERE id=?", [(x["id"],) for x in items]
        )
        self._post(uid, total, "Продажа набора", f"sellset:{n}")
        return f"Продано за {total} ⭐ · Итог {total - data['cost']:+} ⭐"

    def prepare_match(self, uid, args):
        keys = list(map(number, args[1:]))
        if args[0].lower() == "/draft" and not keys:
            return "Выбери от 1 до 5 кейсов. Можно повторять."
        cost = self.check_keys(keys)
        if args[0].lower() == "/draft":
            return f"{lineup(keys)}\nВход с игрока · {cost} ⭐\nБольшая сумма забирает все подарки. При равенстве — жребий."
        if self.db.execute(
            "SELECT 1 FROM battles WHERE owner=? AND status='open'", (uid,)
        ).fetchone():
            raise RuleError("У тебя уже есть открытый батл. Проверь /list.")
        bid = self.db.execute(
            "INSERT INTO battles(owner,stake,deadline) VALUES(?,?,?)",
            (uid, cost, int(self.clock()) + 600),
        ).lastrowid
        self.db.execute("INSERT INTO sets VALUES(?,?)", (bid, json.dumps(keys)))
        self._post(uid, -cost, f"Батл #{bid}", f"owner:{bid}")
        return f"Батл #{bid} · {cost} ⭐\n{lineup(keys)}\nВойти /join {bid} · Отмена /cancel {bid}\nВозврат через 10 минут без соперника."

    def finish_match(self, row, uid, keys, action):
        bid = row["id"]
        players = [row["owner"], uid]
        if self.check_keys(keys) != row["stake"]:
            raise RuleError("Изменилась цена. Создай новый батл.")
        lanes = [[draw(k) for k in keys] for _ in players]
        scores = [sum(d["value"] for d in lane) for lane in lanes]
        tie = scores[0] == scores[1]
        winner = secrets.choice(players) if tie else players[int(scores[1] > scores[0])]
        for lane in lanes:
            for d in lane:
                d["id"] = self._give(winner, d["icon"] + 12, d["value"])
        self.db.execute(
            "UPDATE battles SET rival=?,winner=?,status='done' WHERE id=?", (uid, winner, bid)
        )
        clip = self.save_show(
            action,
            {
                "players": players,
                "cost": row["stake"],
                "lanes": lanes,
                "scores": scores,
                "keys": keys,
                "winner": winner,
                "bid": bid,
                "starts": self.clock() + 1.6,
            },
        )
        self.db.execute("INSERT INTO alerts(uid,action) VALUES(?,?)", (players[0], action))
        for i, u in enumerate(players):
            text = f"Батл #{bid} · {scores[i]} : {scores[1 - i]}\nТвои подарки · {describe(lanes[i])}\nСоперник · {describe(lanes[1 - i])}\n"
            if tie:
                text += "Равный счёт · жребий. "
            text += f"Все подарки на {sum(scores)} ⭐ " + (
                "в твоём инвентаре!" if u == winner else "забрал соперник."
            )
            self._record(u, action, clip, text)
        return text
