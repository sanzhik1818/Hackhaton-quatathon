"""Правила риска.

Каждое правило получает все операции и возвращает находки (Finding).
Находка — это схема целиком: какие операции в неё входят, сколько баллов
они получают и почему. Списков «плохих» счетов нет: правила смотрят только
на поведение. Почему пороги именно такие, написано в docs/rules.md.
"""
from bisect import bisect_left, bisect_right
from collections import Counter, defaultdict, deque
from dataclasses import dataclass
from datetime import timedelta
from typing import NamedTuple

from .cities import distance
from .words import money, number, percent, plural, span

HOUR = timedelta(hours=1)

LARGE = 50_000                        # меньшие суммы не считаем крупным переводом
CHAIN_GAP, CHAIN_KEEP, CHAIN_STEPS = 3 * HOUR, 0.80, 3
RING_GAP, RING_KEEP, RING_STEPS = 48 * HOUR, 0.85, (3, 6)
SPLIT_GAP, SPLIT_KEEP, SPLIT_PARTS = 4 * HOUR, 0.85, 2
CROWD, CROWD_GAP, CROWD_KEEP, CROWD_PART = 6, 48 * HOUR, 0.80, 0.50
LIMITS, NEAR_LIMIT, LIMIT_COUNT = (50_000, 100_000, 200_000, 500_000, 1_000_000), 0.95, 3
NIGHT, NIGHT_GAP, NIGHT_NEW = (22, 6), timedelta(minutes=20), 3
CAR_SPEED, JET_SPEED, BOARDING, CARD_TIMES = 120, 800, 1, 1.5
UNUSUAL_TIMES, UNUSUAL_SUM, HISTORY = 8, 100_000, 3
TRANSIT_GAP, TRANSIT_KEEP = HOUR, 0.85
ROBBED = "у него могли украсть деньги"


class Role(NamedTuple):
    name: str
    points: int
    note: str = ""
    victim: str = ""  # как владелец счёта мог сам пострадать; такой счёт не бывает красным


@dataclass
class Finding:
    rule: str
    title: str        # что случилось, коротко: заголовок в списке
    summary: str      # что произошло, одним предложением
    steps: list       # операции схемы по времени
    reasons: dict     # id операции -> причина простыми словами
    points: int
    amount: float     # о какой сумме речь
    path: list        # счета в порядке движения денег
    roles: dict       # счёт -> Role
    related: tuple = ()  # операции для сравнения: сами они не подозрительны
    note: str = ""       # подпись на графе


class Ledger:
    """Операции, разложенные по счетам, чтобы правила не перебирали весь файл."""

    def __init__(self, transactions):
        self.all = transactions  # уже отсортированы по времени
        self.sent, self.received = defaultdict(list), defaultdict(list)
        for t in transactions:
            self.sent[t.sender].append(t)
            self.received[t.receiver].append(t)
        self.shops = {account for account, rows in self.received.items() if is_shop(rows)}

    def onward(self, t, gap, keep):
        """Куда получатель операции отправил почти ту же сумму дальше."""
        return [n for n in between(self.sent.get(t.receiver, []), t.time, t.time + gap)
                if n.time > t.time and max(LARGE, keep * t.amount) <= n.amount <= t.amount]


def is_shop(rows):
    """Магазины и сервисы: им платят многие и почти каждый день."""
    return len({t.sender for t in rows}) >= 12 and len({t.time.date() for t in rows}) >= 10


def when(t):
    return t.time


def between(rows, start, end):
    return rows[bisect_left(rows, start, key=when):bisect_right(rows, end, key=when)]


def series(rows, gap):
    """Делит операции на серии: внутри серии между соседними не больше gap."""
    result = []
    for t in rows:
        if result and t.time - result[-1][-1].time <= gap:
            result[-1].append(t)
        else:
            result.append([t])
    return result


def total(rows):
    return sum(t.amount for t in rows)


def usual_amount(ordered, amount):
    """Медиана остальных сумм счёта: ordered — все его суммы по возрастанию, amount — проверяемая."""
    skip, count = bisect_left(ordered, amount), len(ordered) - 1
    low, high = (count - 1) // 2, count // 2
    return (ordered[low + (low >= skip)] + ordered[high + (high >= skip)]) / 2


# ---------- Свои признаки: в примерах из условия кейса их нет ----------

def round_trips(ledger):
    """Деньги прошли через чужие счета и вернулись к отправителю."""
    found, used, onward = [], set(), {}
    for start in ledger.all:
        path = way_back(ledger, start, onward) if start.amount >= LARGE and start.id not in used else None
        if not path:
            continue
        used.update(t.id for t in path)
        owner, last = start.sender, path[-1]
        took, back = span(last.time - start.time), percent(last.amount / start.amount)
        through = [t.sender for t in path[1:]]
        found.append(Finding(
            "round_trip", f"{money(start.amount)} вернулись по кругу",
            f"{money(start.amount)} вышли от {owner}, прошли через {', '.join(through)} "
            f"и через {took} вернулись: {money(last.amount)}, это {back}.",
            path,
            {t.id: f"шаг {i} из {len(path)} по кругу, деньги вернулись к {owner} за {took}, дошло {back}"
             for i, t in enumerate(path, 1)},
            80, start.amount, [owner, *through, owner],
            {owner: Role("начало круга", 85)} | {a: Role("участник круга", 80) for a in through}))
    return found


def way_back(ledger, start, onward):
    """Самый короткий путь денег обратно к отправителю (поиск в ширину).

    onward хранит уже найденные продолжения, чтобы не искать их повторно."""
    shortest, longest = RING_STEPS
    came_from, queue = {start.id: None}, deque([(start, 1)])
    while queue and len(came_from) < 500:
        step, length = queue.popleft()
        if length == longest:
            continue
        if step.id not in onward:
            onward[step.id] = ledger.onward(step, RING_GAP, RING_KEEP)[:30]  # предел для очень больших счетов
        for following in onward[step.id]:
            if following.id in came_from:
                continue
            came_from[following.id] = step
            if following.receiver != start.sender:
                queue.append((following, length + 1))
                continue
            path = [following]
            while came_from[path[-1].id]:
                path.append(came_from[path[-1].id])
            path.reverse()
            if len(path) >= shortest and len({t.sender for t in path}) == len(path):
                return path
    return None


def split_and_gather(ledger):
    """Сумму разделили между несколькими счетами, а потом собрали на одном."""
    routes = defaultdict(list)
    for first in ledger.all:
        if first.amount >= LARGE:
            for second in ledger.onward(first, SPLIT_GAP, SPLIT_KEEP):
                if second.receiver != first.sender and second.receiver not in ledger.shops:
                    routes[first.sender, second.receiver].append((first, second))
    found = []
    for (source, target), pairs in routes.items():
        by_first = {first.id: (first, second) for first, second in reversed(pairs)}
        for part in series(sorted((f for f, _ in by_first.values()), key=when), SPLIT_GAP):
            legs = [by_first[t.id] for t in part]
            middle = list(dict.fromkeys(first.receiver for first, _ in legs))
            if len(middle) >= SPLIT_PARTS:
                found.append(split_finding(ledger, source, target, middle, legs))
    return found


def split_finding(ledger, source, target, middle, legs):
    out = [first for first, _ in legs]
    back = sorted({second.id: second for _, second in legs}.values(), key=when)
    reasons, roles = {}, {}
    # Перевод, который пополнил счёт прямо перед разделением
    feed = [t for t in between(ledger.received.get(source, []), out[0].time - SPLIT_GAP, out[0].time)
            if SPLIT_KEEP <= total(out) / t.amount <= 1]
    for t in feed:
        reasons[t.id] = (f"{money(t.amount)} через {span(out[0].time - t.time)} "
                         f"разделили на {plural(len(legs), 'часть', 'части', 'частей')}")
        roles[t.sender] = Role("источник", 55, victim=ROBBED)
    for i, (first, second) in enumerate(legs, 1):
        reasons[first.id] = f"часть {i} из {len(legs)}, {source} разделил {money(total(out))} между разными счетами"
        reasons[second.id] = (f"часть {i} из {len(legs)} снова собрана на {target}, "
                              f"посредник переслал {percent(second.amount / first.amount)}")
    roles[source] = Role("разделил сумму", 90)
    roles |= {account: Role("посредник", 85) for account in middle}
    roles[target] = Role("собрал части", 85)
    return Finding(
        "split", f"{money(total(out))} разделили и снова собрали",
        f"{source} разделил {money(total(out))} между {plural(len(middle), 'счётом', 'счетами', 'счетами')}, "
        f"и за {span(back[-1].time - out[0].time)} {money(total(back))} снова оказались вместе на {target}.",
        sorted(feed + out + back, key=when), reasons, 80, total(out), [source, *middle, target], roles)


def travel_hours(km):
    """Самый быстрый способ добраться: на машине или на самолёте с часом на посадку и выход."""
    return min(km / CAR_SPEED, km / JET_SPEED + BOARDING)


def two_cities(ledger):
    """Картой заплатили в двух городах быстрее, чем можно добраться из одного в другой.

    Одного города мало для высокого риска: нужны ещё время и необычная сумма."""
    found = {}
    for sender, rows in ledger.sent.items():
        cards = [t for t in rows if t.channel in ("card", "atm")]
        if len({t.city for t in cards}) < 2:
            continue
        home = Counter(t.city for t in rows).most_common(1)[0][0]
        amounts = sorted(t.amount for t in rows)
        for a, b in zip(cards, cards[1:]):
            km = distance(a.city, b.city) if a.city != b.city else None
            if not km or (b.time - a.time) / HOUR >= travel_hours(km):
                continue
            away, other = (a, b) if b.city == home else (b, a)  # подозрительна покупка не в своём городе
            typical = usual_amount(amounts, away.amount)
            unusual = away.amount >= CARD_TIMES * typical
            gap = span(b.time - a.time)
            why = (f"картой платили в двух городах, {a.city} и {b.city}, с разницей {gap}, "
                   f"а между ними {number(round(km, -1))}\u00a0км, так быстро не доехать и не долететь")
            if unusual:
                why += f"; сумма выше обычной ({money(away.amount)} против {money(typical)})"
            found[away.id] = Finding(
                "two_cities", f"Одна карта в двух городах за {gap}",
                f"Картой заплатили в городе {a.city}, а через {gap} в городе {b.city}. "
                f"Между ними {number(round(km, -1))}\u00a0км.",
                [away], {away.id: why}, 75 if unusual else 55, away.amount, [sender, away.receiver],
                {sender: Role("владелец карты", 75 if unusual else 55, victim="его карту могли скопировать")}, (other,),
                f"{number(round(km, -1))}\u00a0км за {gap}")
    return list(found.values())


# ---------- Признаки из примеров, доведённые до схем ----------

def mule_chains(ledger):
    """Цепочка посредников: каждый быстро пересылает почти всю сумму дальше."""
    best, fed = {}, set()  # best: операция -> (длина самой длинной цепочки от неё, следующий шаг)
    for t in reversed(ledger.all):
        if t.amount < LARGE:
            continue
        following = ledger.onward(t, CHAIN_GAP, CHAIN_KEEP)
        fed.update(n.id for n in following)
        step = max(following, key=lambda n: best[n.id][0], default=None)
        best[t.id] = (1 + best[step.id][0] if step else 1, step)
    found = []
    for start in ledger.all:
        if start.id in fed or best.get(start.id, (0,))[0] < CHAIN_STEPS:
            continue
        steps, seen, t = [], {start.sender}, start
        while t and t.receiver not in seen:  # счета в цепочке не повторяются
            steps.append(t)
            seen.add(t.receiver)
            t = best[t.id][1]
        if len(steps) >= CHAIN_STEPS:
            found.append(chain_finding(steps))
    return found


def chain_finding(steps):
    first, last = steps[0], steps[-1]
    middle = [t.receiver for t in steps[:-1]]
    took = span(last.time - first.time)
    reasons = {first.id: f"первый шаг цепочки, {money(first.amount)} за {took} прошли через "
                         f"{plural(len(middle), 'посредника', 'посредников', 'посредников')}"}
    for before, now in zip(steps, steps[1:]):
        reasons[now.id] = (f"счёт получил {money(before.amount)} и через {span(now.time - before.time)} "
                           f"отправил дальше {percent(now.amount / before.amount)}")
    roles = {first.sender: Role("источник", 55, victim=ROBBED)}
    roles |= {account: Role("посредник", 90) for account in middle}
    roles[last.receiver] = Role("получатель", 75, "сюда пришли деньги")
    return Finding(
        "chain", f"{money(first.amount)} прошли через {plural(len(middle), 'счёт', 'счёта', 'счетов')}",
        f"{money(first.amount)} за {took} прошли через {', '.join(middle)}. "
        f"До {last.receiver} дошло {money(last.amount)}, это {percent(last.amount / first.amount)}.",
        steps, reasons, 80, first.amount, [first.sender, *middle, last.receiver], roles)


def collectors(ledger):
    """Много людей перевели на один счёт, и он почти всё отправил дальше."""
    found = []
    for account, incoming in ledger.received.items():
        outgoing = ledger.sent.get(account, [])
        if not outgoing or account in ledger.shops or len({t.sender for t in incoming}) < CROWD:
            continue
        used = set()
        for first in outgoing:
            gathered = [t for t in between(incoming, first.time - CROWD_GAP, first.time)
                        if t.id not in used and t.time < first.time and t.sender != account]
            people = len({t.sender for t in gathered})
            if first.id in used or people < CROWD:
                continue
            exits, whole = [], total(gathered)
            for t in between(outgoing, first.time, first.time + 24 * HOUR):
                exits.append(t)
                if total(exits) >= CROWD_KEEP * whole:
                    break
            share = total(exits) / whole
            if not CROWD_PART <= share <= 1.02:
                continue
            used.update(t.id for t in gathered + exits)
            shopping = all(t.receiver in ledger.shops for t in exits)
            points = 45 if shopping else 75 if share >= CROWD_KEEP else 50
            found.append(collector_finding(account, gathered, exits, people, whole, share, points, shopping))
    return found


def collector_finding(account, gathered, exits, people, whole, share, points, shopping):
    took = span(gathered[-1].time - gathered[0].time)
    wait = span(exits[0].time - gathered[-1].time)
    reasons = {t.id: f"перевод {i} из {len(gathered)} на {account}, за {took} заплатили "
                     f"{plural(people, 'человек', 'человека', 'человек')}, потом {percent(share)} ушло дальше"
               for i, t in enumerate(gathered, 1)}
    for t in exits:
        reasons[t.id] = (f"счёт собрал {money(whole)} от {plural(people, 'человека', 'человек', 'человек')} "
                         f"и через {wait} отправил дальше {percent(share)}")
    if shopping:  # деньги потратили в магазине: скорее общая покупка, чем обман
        reasons = {tx_id: why + "; деньги ушли в магазин, похоже на общую покупку" for tx_id, why in reasons.items()}
    sure = points >= 75
    roles = {account: Role("сборщик", 95 if sure else points)}
    if not shopping:
        roles |= {t.receiver: Role("получатель", points, "сюда ушло собранное") for t in exits}
    roles |= {t.sender: Role("отправитель", 40 if sure else 20, victim="его могли обмануть" if sure else "")
              for t in gathered if t.sender not in roles}
    return Finding(
        "collector", f"{plural(people, 'человек перевёл', 'человека перевели', 'человек перевели')} {money(whole)} на один счёт",
        f"За {took} деньги на {account} перевели {plural(people, 'человек', 'человека', 'человек')}, "
        f"всего {money(whole)}. "
        f"Через {wait} счёт отправил дальше {percent(share)}.",
        gathered + exits, reasons, points, whole, [account, *dict.fromkeys(t.receiver for t in exits)], roles)


def structuring(ledger):
    """Серия переводов одному получателю чуть ниже круглой суммы."""
    pairs = defaultdict(list)
    for t in ledger.all:
        limit = next((x for x in LIMITS if NEAR_LIMIT * x <= t.amount < x), None)
        if limit:
            pairs[t.sender, t.receiver, limit].append(t)
    found = []
    for (sender, receiver, limit), rows in pairs.items():
        for part in series(rows, 24 * HOUR):
            if len(part) < LIMIT_COUNT:
                continue
            whole, took = money(total(part)), span(part[-1].time - part[0].time)
            found.append(Finding(
                "structuring", f"{whole} раздробили на {plural(len(part), 'часть', 'части', 'частей')}",
                f"{plural(len(part), 'перевод', 'перевода', 'переводов')} за {took}, каждый чуть ниже {money(limit)}. "
                f"Вместе это {whole}.",
                part,
                {t.id: f"{money(t.amount)}, чуть ниже {money(limit)}, это перевод {i} из {len(part)}, "
                       f"всего {whole} одному получателю" for i, t in enumerate(part, 1)},
                80, total(part), [sender, receiver],
                {sender: Role("дробит сумму", 80), receiver: Role("получатель", 75, "получает части")}))
    return found


def night_series(ledger):
    """Ночью за несколько минут деньги уходят новым получателям."""
    found = []
    for sender, rows in ledger.sent.items():
        for part in series([t for t in rows if t.time.hour >= NIGHT[0] or t.time.hour < NIGHT[1]], NIGHT_GAP):
            people = {t.receiver for t in part}
            if len(people) < NIGHT_NEW:
                continue
            known = {t.receiver for t in rows if t.time < part[0].time}
            if len(people - known) < NIGHT_NEW:
                continue
            took = span(part[-1].time - part[0].time)
            found.append(Finding(
                "night", f"{money(total(part))} ушли ночью за {took}",
                f"С {part[0].time:%H:%M} до {part[-1].time:%H:%M} счёт отправил {money(total(part))} на "
                f"{plural(len(people), 'счёт', 'счёта', 'счетов')}, новых среди них {len(people - known)}.",
                part,
                {t.id: f"перевод {i} из {len(part)} за {took} ночью, в {t.time:%H:%M}"
                       + ("" if t.receiver in known else ", получатель новый") for i, t in enumerate(part, 1)},
                80, total(part), [sender],
                {sender: Role("отправитель", 80, victim="его счёт могли взломать")}
                | {t.receiver: Role("получатель", 45, "получил деньги ночью") for t in part if t.receiver != sender}))
    return found


def unusual_amount(ledger):
    """Сумма намного выше обычной для этого счёта."""
    found = []
    for sender, rows in ledger.sent.items():
        amounts = sorted(t.amount for t in rows)
        for i, t in enumerate(rows):
            if t.amount < UNUSUAL_SUM:
                continue
            others = len(rows) - 1
            if not others:  # сравнить не с чем, поэтому смотрим только на очень крупные суммы
                if t.amount < 5 * UNUSUAL_SUM:
                    continue
                title, points = f"{money(t.amount)} единственным переводом", 45
                why = f"крупная сумма {money(t.amount)}, и это единственная операция счёта"
            else:
                typical = usual_amount(amounts, t.amount)
                times = t.amount / typical
                if times < UNUSUAL_TIMES:
                    continue
                known = any(p.receiver == t.receiver for p in rows[:i])
                title, points = f"{money(t.amount)} вместо обычных {money(typical)}", 75
                why = (f"сумма в {plural(round(times), 'раз', 'раза', 'раз')} выше обычной для счёта "
                       f"({money(t.amount)} против {money(typical)}), {'знакомый' if known else 'новый'} получатель")
                if others < HISTORY:
                    points, why = 45, why + f"; но у счёта мало истории, ещё {plural(others, 'операция', 'операции', 'операций')}"
                elif t.receiver in ledger.shops:
                    points, why = 50, why + "; ему платят многие, похоже на крупную покупку"
                elif known:
                    points = 50
            found.append(Finding(
                "amount", title, why[0].upper() + why[1:] + ".", [t], {t.id: why}, points,
                t.amount, [sender, t.receiver],
                {sender: Role("отправитель", points, "необычная трата", ROBBED if points == 75 else "")}
                | ({} if t.receiver in ledger.shops else {t.receiver: Role("получатель", 30, "получил крупную сумму")})))
    return found


def fast_transit(ledger):
    """Счёт получил крупную сумму и сразу переслал её. Один такой шаг ещё не цепочка."""
    found = []
    for t in ledger.all:
        if t.amount < LARGE:
            continue
        for n in ledger.onward(t, TRANSIT_GAP, TRANSIT_KEEP)[:1]:
            if n.receiver == t.sender:
                continue  # похоже на возврат перевода
            wait, share = span(n.time - t.time), percent(n.amount / t.amount)
            found.append(Finding(
                "transit", f"{money(t.amount)} сразу ушли дальше",
                f"{t.receiver} получил {money(t.amount)} и через {wait} отправил дальше {share}.", [t, n],
                {t.id: f"через {wait} получатель отправил дальше {share} этой суммы",
                 n.id: f"счёт получил {money(t.amount)} и через {wait} отправил дальше {share}"},
                50, t.amount, [t.sender, t.receiver, n.receiver], {t.receiver: Role("транзитный счёт", 50)}))
    return found


def explained(ledger):
    """Похоже на схему, но есть обычное объяснение: зарплата и сбор денег. Риск остаётся низким."""
    notes = {}
    for sender, rows in ledger.sent.items():
        for part in series([t for t in rows if 8 <= t.time.hour < 20], HOUR / 2):
            if len({t.receiver for t in part}) >= CROWD and part[0].age >= 180:
                for t in part:
                    notes[t.id] = (5, f"одна из {len(part)} выплат подряд днём со старого счёта: похоже на зарплату")
    for account, rows in ledger.received.items():
        if account in ledger.shops:
            continue
        for part in series(rows, 24 * HOUR):
            people = len({t.sender for t in part})
            spent = total(between(ledger.sent.get(account, []), part[0].time, part[-1].time + 48 * HOUR))
            if people >= CROWD and spent < total(part) / 2:
                for t in part:
                    notes.setdefault(t.id, (20, f"один из {len(part)} переводов от разных людей, "
                                                f"но деньги остались на счёте: похоже на сбор"))
    return notes


SCHEMES = (round_trips, split_and_gather, two_cities, mule_chains, collectors, structuring, night_series,
           unusual_amount, fast_transit)
OWN = {"round_trip", "split", "two_cities"}
