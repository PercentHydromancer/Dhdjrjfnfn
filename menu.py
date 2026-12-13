import os

from payments import PACKS
from prizes import MAX_VALUE, MULT, RULES, catalog, item_name


def keyboard(game, uid, cmd, action=None):
    """Только короткие команды. Стоимость и владение проверяет игровой движок."""
    rows = []

    def add(*buttons):
        rows.append([{"text": t, "callback_data": c} for t, c in buttons])

    name = cmd.split()[0].lower() if cmd.split() else "/start"
    if name == "/start":
        url = os.getenv("MINI_APP_URL") or "https://gift-battle-production.up.railway.app/"
        return {"inline_keyboard": [[{"text": "Открыть Gift Battle", "web_app": {"url": url}}]]}
    balance = game.balance(uid)
    drop = game.drop(uid, action) if action else None
    show = game.show(uid, game.clip(uid, action)) if action else None
    if show:
        if len(show["players"]) == 1:
            n = game.clip(uid, action).split("-")[1]
            add((f"Продать за {show['scores'][0]} ⭐", f"/sellset {n}"))
        add(
            ("Инвентарь", "/inventory"),
            ("Батлы", "/list") if len(show["players"]) == 2 else ("Кейсы", "/cases"),
        )
        return {"inline_keyboard": rows}
    if drop:
        add(
            (f"Продать за {drop['value']} ⭐", f"/sell {drop['id']}"), ("В инвентарь", "/inventory")
        )
        return {"inline_keyboard": rows}
    if name in ("/settings", "/motion"):
        add(
            ("Выключить анимации", "/motion 0")
            if game.motion(uid)
            else ("Включить анимации", "/motion 1")
        )
        add(("Помощь с оплатой", "/paysupport"))
    if name in ("/profile", "/history", "/rounds", "/balance"):
        add(("🟢 Вывод", "/withdraw"), ("🔵 Пополнить", "/deposit"))
        add(("История", "/history"), ("Раунды", "/rounds"))
        add(("🎒 Инвентарь", "/inventory"))

    if name in ("/crash", "/take"):
        f = game.flight(uid)
        if f and not f["stop"]:
            add(("Забрать сейчас", f"/take {f['id']}"))
        elif "crash" not in game.disabled():
            parts = cmd.split()
            if (
                name == "/crash"
                and len(parts) == 2
                and parts[1].isascii()
                and parts[1].isdigit()
                and 1 <= len(parts[1]) <= 6
                and 1 <= int(parts[1]) <= 100000
            ):
                add(
                    *[
                        (f"×{x / 100:g}", f"/crash {parts[1]} {x}")
                        for x in (150, 200, 300, 500, 1000)
                    ]
                )
                add(("Без автовыхода", f"/crash {parts[1]} 0"))
            else:
                add(*[(str(x) + " ⭐", f"/crash {x}") for x in (10, 20, 50, 100)])
    if name == "/games":
        options = [
            ("🚀 Краш", "crash"),
            ("⚡ Апгрейд", "boost"),
            ("⚔ Батлы", "duel"),
            ("🔵 Плинко", "plinko"),
            ("🎲 Кубик", "dice"),
            ("🎡 Колесо", "wheel"),
        ]
        available = [
            (label, "/list" if mode == "duel" else "/" + mode)
            for label, mode in options
            if mode not in game.disabled()
        ]
        for button in available:
            add(button)
    if name[1:] in RULES and name[1:] not in game.disabled():
        args = cmd.split()
        if (
            name == "/dice"
            and len(args) == 2
            and args[1].isascii()
            and args[1].isdigit()
            and 1 <= int(args[1]) <= min(100000, balance)
        ):
            add(("1–3 · ×2", cmd + " low"), ("4–6 · ×2", cmd + " high"))
        else:
            opts = [(str(x) + " ⭐", f"{name} {x}") for x in (10, 20, 50, 100) if x <= balance]
            if opts:
                add(*opts)
        add(("Пополнить ⭐", "/deposit"))
    if name == "/boost" and "boost" not in game.disabled():
        parts = cmd.split()
        if (
            len(parts) == 2
            and parts[1].isascii()
            and parts[1].isdigit()
            and 1 <= int(parts[1]) <= 2**53-1
        ):
            cost = int(parts[1])
            if cost <= balance:
                for m in MULT:
                    add((f"×{m} → {cost * m} ⭐ · шанс 1 из {m}", f"/boost {cost} {m}"))
        else:
            add(*[(f"{v} ⭐", f"/boost {v}") for v in (10, 25, 50, 100)])
        add(("Пополнить ⭐", "/deposit"))
    if name == "/cases" or cmd.strip() == "/case":
        opts = [
            (c["name"] + " · " + str(c["cost"]) + " ⭐", "/odds " + str(c["id"]))
            for c in sorted(catalog(), key=lambda x: x["cost"])
            if "case" + str(c["id"]) not in game.disabled()
        ]
        for i in range(0, len(opts), 2):
            add(*opts[i : i + 2])
        add(("🎒 Инвентарь", "/inventory"))
    elif name in ("/case", "/odds"):
        for c in sorted(catalog(), key=lambda x: x["cost"]):
            if "case" + str(c["id"]) in game.disabled() or cmd.split()[1:] != [str(c["id"])]:
                continue
            if balance < c["cost"]:
                add((f"{c['name']} · пополнить, не хватает {c['cost'] - balance} ⭐", "/deposit"))
                continue
            add((f"Открыть «{c['name']}» · {c['cost']} ⭐", f"/case {c['id']}"))
            more = [
                (f"×{n} · {c['cost'] * n} ⭐", f"/case {c['id']} {n}")
                for n in (2, 3)
                if balance >= n * c["cost"]
            ]
            if more:
                add(*more)
    if name == "/draft" and "duel" not in game.disabled():
        keys = cmd.split()[1:]
        valid = {
            str(c["id"]): c
            for c in sorted(catalog(), key=lambda c: c["cost"])
            if "case" + str(c["id"]) not in game.disabled()
        }
        if len(keys) > 5 or any(k not in valid for k in keys):
            keys = []
        if len(keys) < 5:
            choices = [
                (f"+ {c['name']} · {c['cost']} ⭐", " ".join(["/draft", *keys, k]))
                for k, c in valid.items()
            ]
            for i in range(0, len(choices), 2):
                add(*choices[i : i + 2])
        if keys:
            cost = sum(valid[k]["cost"] for k in keys)
            add(("Убрать последний", " ".join(["/draft", *keys[:-1]])), ("Очистить", "/draft"))
            add(
                (f"Создать за {cost} ⭐", "/versus " + " ".join(keys))
                if cost <= balance
                else ("Пополнить", "/deposit")
            )
        add(("К батлам", "/list"))
    if name == "/withdraw" and len(cmd.split()) == 1:
        choices = [
            (str(x) + " ⭐", "/withdraw " + str(x)) for x in (25, 50, 100, 250) if x <= balance
        ]
        if choices:
            add(*choices)
    if name in ("/deposit", "/balance"):
        for group in [PACKS[:3], PACKS[3:]]:
            add(*[(f"+{a} ⭐", f"/deposit {a}") for a in group])
    if name in ("/list", "/battle", "/cancel", "/join", "/result", "/versus"):
        for r in game.db.execute(
            """SELECT * FROM battles WHERE status='open'
                 ORDER BY (owner=?) DESC,id DESC LIMIT 10""",
            (uid,),
        ):
            own = r["owner"] == uid
            if not own and "duel" in game.disabled():
                continue
            title = "Отменить" if own else "Присоединиться"
            add(
                (
                    f"{title} #{r['id']} · {r['stake']} ⭐",
                    ("/cancel " if own else "/join ") + str(r["id"]),
                )
            )
        if "duel" not in game.disabled():
            add(("＋ Создать батл", "/draft"))
        add(("Обновить список", "/list"))
        add(("Пополнить ⭐", "/deposit"))
    if name in ("/case", "/sell", "/upgrade", "/item"):
        add(("🎒 Инвентарь", "/inventory"))
    if name in ("/inventory", "/upgrade", "/sell", "/item"):
        items = game.held(uid)
        if name == "/item" and len(cmd.split()) == 2:
            item = next((x for x in items if str(x["id"]) == cmd.split()[1]), None)
            if item:
                i, v = item["id"], item["value"]
                for m in MULT:
                    if v * m <= MAX_VALUE:
                        add((f"×{m} → {v * m} ⭐ · 1 из {m}", f"/upgrade {i} {m}"))
                add((f"Обменять за {v} ⭐", f"/sell {i}"))
        else:
            page = 0
            if (
                name == "/inventory"
                and len(cmd.split()) == 2
                and cmd.split()[1].isascii()
                and cmd.split()[1].isdigit()
            ):
                page = min(int(cmd.split()[1]), max(0, (len(items) - 1) // 6))
            for x in items[page * 6 : page * 6 + 6]:
                add((f"#{x['id']} {item_name(x['icon'])} · {x['value']} ⭐", f"/item {x['id']}"))
            nav = []
            if page:
                nav.append(("← Назад", f"/inventory {page - 1}"))
            if len(items) > (page + 1) * 6:
                nav.append(("Далее →", f"/inventory {page + 1}"))
            if nav:
                add(*nav)
    add(("👤 Профиль", "/profile"), ("🎁 Кейсы", "/cases"))
    add(("🎮 Игры", "/games"), ("⚙️ Настройки", "/settings"))
    return {"inline_keyboard": rows}
