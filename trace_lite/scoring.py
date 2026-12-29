"""Складывает находки правил в оценку 0–100 для операций, счетов и схем."""
from . import rules
from .words import money

HIGH, MEDIUM = 70, 40
WEAK_LIMIT = 35  # слабые сигналы без схемы не поднимают риск выше низкого
VICTIM_LIMIT = 60  # возможный пострадавший не бывает красным: он не участник схемы
NOTHING = "признаков риска не найдено"


def level(score):
    return "high" if score >= HIGH else "medium" if score >= MEDIUM else "low"


def weak_signals(t, found):
    """Сигналы, которые сами по себе ничего не доказывают.

    found — правила, которые уже сработали: ту же причину второй раз не называем."""
    if t.time.hour < 6 and "night" not in found:
        yield 10, f"операция ночью, в {t.time:%H:%M}"
    if t.age < 30:
        yield (20 if t.amount >= 100_000 else 10), f"новый счёт, открыт {t.age} дн. назад"
    if t.amount >= 500_000 and "amount" not in found:
        yield 5, f"крупная сумма, {money(t.amount)}"


def reason(points, text, good=False):
    """Причина и её цвет на экране: high — важно, medium — предупреждение, low — хорошо."""
    return points, text, "low" if good else "high" if points >= HIGH else "medium"


def combine(parts):
    """Самая сильная причина считается целиком, каждая следующая добавляет четверть своих баллов."""
    parts = sorted(dict.fromkeys(parts), key=lambda part: -part[0])
    if not parts:
        return 0, [NOTHING], ["low"]
    score = parts[0][0] + sum(points for points, *_ in parts[1:]) / 4
    return min(100, round(score)), [text for _, text, _ in parts[:3]], [color for *_, color in parts[:3]]


def possible_victim(roles):
    """Как владелец счёта мог пострадать. Пусто, если счёт и сам заметно участвует в схеме."""
    if any(role.points >= HIGH and not role.victim for role in roles):
        return ""
    return next((role.victim for role in sorted(roles, key=lambda role: -role.points) if role.victim), "")


def also(finding, parts, weak):
    """Что ещё настораживает в операциях случая, кроме самой схемы: две самые сильные причины."""
    others = {}
    for t in finding.steps:
        for rule, part in parts[t.id] + [("weak", part) for part in weak[t.id]]:
            if rule != finding.rule:
                others.setdefault(part[1], (part[0], f"{t.sender}: {part[1]}", part[2]))
    return sorted(others.values(), key=lambda part: -part[0])[:2]


def without_repeats(findings):
    """Одна и та же операция не должна попадать в похожие схемы дважды."""
    special = {t.id for f in findings if f.rule in ("round_trip", "split") for t in f.steps}
    findings = [f for f in findings if f.rule != "chain" or special.isdisjoint(t.id for t in f.steps)]
    strong = {t.id for f in findings if f.points >= HIGH for t in f.steps}
    return [f for f in findings if f.points >= HIGH or strong.isdisjoint(t.id for t in f.steps)]


CALM = {"salary": "Выплаты идут подряд, днём и со старого счёта: похоже на зарплату.",
        "gift": "Переводили разные люди, и деньги остались на счёте: похоже на сбор."}


def calm_groups(ordinary, suspicious):
    """Операции, похожие на схему, по которым тревоги нет. Те, что вошли в найденные случаи, не берём."""
    groups, seen = [], set(suspicious)
    for kind, account, part, *_ in ordinary:
        part = [t for t in part if t.id not in seen]
        seen.update(t.id for t in part)
        if part:
            groups.append({"kind": kind, "account": account, "count": len(part), "amount": rules.total(part),
                           "start": part[0].time.isoformat(" ", "seconds"), "reason": CALM[kind], "tx": [t.id for t in part]})
    return sorted(groups, key=lambda g: (-g["amount"], g["start"]))


def analyze(transactions):
    ledger = rules.Ledger(transactions)
    findings = without_repeats([f for rule in rules.SCHEMES for f in rule(ledger)])
    ordinary, notes = list(rules.ordinary(ledger)), {}
    for _, _, part, points, why in ordinary:
        for t in part:
            notes.setdefault(t.id, (points, why))
    in_scheme = {t.id for f in findings if f.rule != "amount" for t in f.steps}

    parts, account_roles, cases, tx_cases, account_cases = {}, {}, [], {}, {}
    for f in findings:
        case_id = f"{f.rule}-{f.steps[0].id}"
        shown = f.rule != "amount" or f.steps[0].id not in in_scheme  # иначе операция уже видна в схеме
        for t in f.steps:
            parts.setdefault(t.id, []).append((f.rule, reason(f.points, f.reasons[t.id])))
            if shown:
                tx_cases.setdefault(t.id, []).append(case_id)
        # Самое показательное для счёта: что он отправил, а если не отправлял, что получил
        telling = {t.receiver: t.id for t in f.steps} | {t.sender: t.id for t in f.steps}
        for account, role in f.roles.items():
            why = f.reasons[telling[account]]
            account_roles.setdefault(account, []).append((role, f"{role.name}: {why}"))
        if shown:
            cases.append((case_id, f))
            for account in {a for t in f.steps for a in (t.sender, t.receiver)}:
                account_cases.setdefault(account, []).append(case_id)

    weak = {t.id: [reason(*signal) for signal in weak_signals(t, {rule for rule, _ in parts.get(t.id, ())})]
            for t in transactions}
    rows = []
    for t in transactions:
        if t.id in parts:
            score, reasons, colors = combine([part for _, part in parts[t.id]] + weak[t.id])
        else:
            score, reasons, colors = combine(weak[t.id] + ([reason(*notes[t.id], good=True)] if t.id in notes else []))
            score = min(score, WEAK_LIMIT)
        rows.append({
            "id": t.id, "time": t.time.isoformat(" ", "seconds"), "from": t.sender, "to": t.receiver,
            "amount": t.amount, "channel": t.channel, "city": t.city, "age": t.age,
            "score": score, "level": level(score), "reasons": reasons, "colors": colors,
            "cases": tx_cases.get(t.id, []),
        })
    scores = {row["id"]: row["score"] for row in rows}

    accounts = {}
    for account in sorted(ledger.sent.keys() | ledger.received.keys()):
        roles = account_roles.get(account, [])
        victim = possible_victim([role for role, _ in roles])
        limit = VICTIM_LIMIT if victim else 100
        score, reasons, colors = combine([reason(min(role.points, limit), why) for role, why in roles])
        score = min(score, limit)
        sent, got = ledger.sent.get(account, []), ledger.received.get(account, [])
        accounts[account] = {
            "id": account, "score": score, "level": level(score), "reasons": reasons, "colors": colors,
            "victim": victim, "cases": account_cases.get(account, []), "shop": account in ledger.shops, "count": len(sent) + len(got),
            "sent": rules.total(sent), "received": rules.total(got),
        }

    schemes = []
    for case_id, f in cases:
        score, more = max(scores[t.id] for t in f.steps), also(f, parts, weak)
        schemes.append({
            "id": case_id, "rule": f.rule, "own": f.rule in rules.OWN, "title": f.title, "summary": f.summary,
            "score": score, "level": level(score), "amount": f.amount,
            "start": f.steps[0].time.isoformat(" ", "seconds"), "tx": [t.id for t in f.steps], "path": f.path,
            "related": [t.id for t in f.related], "note": f.note,
            "reasons": [text for _, text, _ in more], "colors": [color for *_, color in more],
            "accounts": sorted({a for t in f.steps for a in (t.sender, t.receiver)}),
            "roles": {account: {"name": role.name, "note": role.note} for account, role in f.roles.items()},
        })
    schemes.sort(key=lambda c: (-c["score"], -c["amount"], c["id"]))
    return {"transactions": rows, "accounts": accounts, "cases": schemes, "calm": calm_groups(ordinary, parts)}
