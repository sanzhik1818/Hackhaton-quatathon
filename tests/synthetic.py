"""Вымышленные данные с правильными ответами: проверяем правила не на демо-файле.

generate(seed)      схемы, похожие на примеры из условия кейса;
generate_hard(seed) те же схемы, но сроки, суммы и число участников случайные и не подогнаны
                    под наши пороги, плюс обычные события, похожие на мошенничество.

Запуск  python -m tests.synthetic  пересоздаёт data/labeled_example.csv и печатает качество."""
import random
from datetime import datetime, timedelta

HEAD = "transaction_id,timestamp,sender_account,receiver_account,amount,channel,city,sender_account_age_days"
CITIES = ["Актобе", "Астана", "Алматы", "Караганда", "Шымкент", "Атырау", "Уральск"]
START = datetime(2026, 10, 1)
OWN = {"round_trips", "split_and_gather", "two_cities"}


class Month:
    """Месяц жизни вымышленного банка."""

    def __init__(self, seed, people=120, purchases=900):
        self.rnd = random.Random(seed)
        self.people = [f"P{i:03}" for i in range(people)]
        self.shops = [f"SHOP{i}" for i in range(8)]
        self.home = {p: self.rnd.choice(CITIES) for p in self.people}
        self.age = {p: self.rnd.randint(200, 2500) for p in self.people}
        self.free = self.people[40:]          # из них берём участников схем, без повторов
        self.rnd.shuffle(self.free)
        self.rows, self.fresh = [], 0
        for _ in range(purchases):
            sender, shop = self.rnd.choice(self.people), self.rnd.random() < 0.5
            receiver = self.rnd.choice(self.shops if shop else [p for p in self.people if p != sender])
            self.add(self.moment(), sender, receiver, self.rnd.randrange(20, 500) * 100, channel="card" if shop else "mobile")

    def add(self, time, sender, receiver, amount, bad="", channel="mobile", city=None):
        self.rows.append((time, sender, receiver, round(amount), channel, city or self.home.get(sender, "Актобе"),
                          self.age.get(sender, 15), bad))

    def moment(self, low=8, high=22):
        return START + timedelta(days=self.rnd.randrange(2, 26), hours=self.rnd.randrange(low, high),
                                 minutes=self.rnd.randrange(60))

    def person(self):
        return self.free.pop()

    def mule(self):
        """Счёт-посредник: чаще новый, иногда обычный."""
        self.fresh += 1
        name = f"M{self.fresh:03}"
        self.age[name] = self.rnd.choice([self.rnd.randint(3, 30), self.rnd.randint(3, 30), self.rnd.randint(100, 900)])
        return name


def minutes(value):
    return timedelta(minutes=value)


def generate(seed, schemes=True):
    m = Month(seed)
    rnd, people = m.rnd, m.people
    m.age["FIRM"] = 1500
    for i, p in enumerate(people[:18]):                                   # зарплата
        m.add(datetime(2026, 10, 5, 10) + minutes(3 * i), "FIRM", p, rnd.randrange(150, 400) * 1000, channel="web")
    for i, p in enumerate(people[20:32]):                                 # сбор на подарок
        m.add(datetime(2026, 10, 9, 10) + minutes(30 * i), p, people[40], 5000)
    m.add(m.moment(), people[41], m.shops[0], 2_500_000, channel="web")   # крупная покупка
    if not schemes:
        return m.rows
    path, t, amount = [people[50], "M1", "M2", "M3", people[51]], m.moment(10, 16), rnd.randrange(300, 800) * 1000
    for a, b in zip(path, path[1:]):
        m.add(t, a, b, amount, "chain")
        t, amount = t + minutes(rnd.randrange(10, 50)), amount * rnd.uniform(0.92, 0.98)
    ring, t, amount = [*people[52:56], people[52]], m.moment(10, 14), rnd.randrange(150, 400) * 1000
    for a, b in zip(ring, ring[1:]):
        m.add(t, a, b, amount, "round_trip")
        t, amount = t + timedelta(hours=rnd.randrange(1, 8)), amount * 0.985
    t = m.moment(10, 14)
    m.add(t, people[56], "S0", 900_000, "split")
    for i in range(3):
        m.add(t + minutes(10 + i * 5), "S0", f"S{i + 1}", 280_000 + i * 9000, "split")
        m.add(t + minutes(50 + i * 5), f"S{i + 1}", "S9", (280_000 + i * 9000) * 0.97, "split")
    t, whole = m.moment(10, 12), 0
    for i, p in enumerate(people[60:71]):
        value = rnd.randrange(15, 45) * 1000
        whole += value
        m.add(t + timedelta(hours=2 * i), p, "C0", value, "collector")
    m.add(t + timedelta(hours=24), "C0", "C1", whole * 0.94, "collector")
    t = m.moment(10, 14)
    for i in range(5):
        m.add(t + minutes(30 * i), people[72], people[73], 50_000 - rnd.randrange(1, 9) * 100, "structuring")
    t = m.moment(3, 4)
    for i in range(5):
        m.add(t + minutes(3 * i), people[74], people[80 + i], rnd.randrange(40, 120) * 1000, "night")
    t = m.moment(12, 18)
    m.add(t, people[75], m.shops[1], 4000, channel="card", city=m.home[people[75]])
    far = "Шымкент" if m.home[people[75]] in ("Актобе", "Уральск", "Атырау", "Астана") else "Актобе"
    m.add(t + minutes(25), people[75], m.shops[2], 78_000, "two_cities", channel="card", city=far)
    m.add(m.moment(), people[76], people[77], 640_000, "amount")
    return m.rows


def generate_hard(seed):
    m = Month(seed)
    rnd, uniform = m.rnd, m.rnd.uniform
    # --- мошенничество со случайными параметрами ---
    for _ in range(4):                                                    # цепочки
        path = [m.person(), *(m.mule() for _ in range(rnd.randint(1, 5))), m.mule()]
        t, amount = m.moment(), uniform(40, 900) * 1000
        for a, b in zip(path, path[1:]):
            m.add(t, a, b, amount, "chain")
            t, amount = t + minutes(uniform(5, 180)), amount * uniform(0.80, 0.99)
    for _ in range(2):                                                    # круги
        ring = [m.person() for _ in range(rnd.randint(3, 5))]
        t, amount = m.moment(), uniform(60, 500) * 1000
        for a, b in zip(ring, [*ring[1:], ring[0]]):
            m.add(t, a, b, amount, "round_trip")
            t, amount = t + timedelta(hours=uniform(0.3, 40)), amount * uniform(0.88, 1)
    for _ in range(2):                                                    # разделили и собрали
        source, target, t, whole = m.mule(), m.mule(), m.moment(), uniform(200, 900) * 1000
        parts = rnd.randint(2, 5)
        m.add(t, m.person(), source, whole, "split")
        for _ in range(parts):
            middle, part = m.mule(), whole / parts * uniform(0.9, 1)
            sent = t + minutes(uniform(5, 90))
            m.add(sent, source, middle, part, "split")
            m.add(sent + minutes(uniform(10, 240)), middle, target, part * uniform(0.85, 1), "split")
    for _ in range(2):                                                    # счета-сборщики
        account, t, whole = m.mule(), m.moment(), 0
        for p in rnd.sample(m.people, rnd.randint(6, 14)):
            value = uniform(8, 60) * 1000
            whole += value
            m.add(t + timedelta(hours=uniform(0, 40)), p, account, value, "collector")
        exits, share = rnd.randint(1, 2), uniform(0.6, 0.99)
        for _ in range(exits):
            m.add(t + timedelta(hours=uniform(41, 50)), account, m.mule(), whole * share / exits, "collector")
    for _ in range(3):                                                    # дробление
        a, b, t, limit = m.person(), m.person(), m.moment(), rnd.choice([50_000, 100_000, 200_000])
        for _ in range(rnd.randint(3, 7)):
            m.add(t, a, b, limit * uniform(0.95, 0.999), "structuring")
            t += timedelta(hours=uniform(0.2, 20))
    for _ in range(3):                                                    # ночные серии
        a, t = m.person(), m.moment(22, 24) if rnd.random() < 0.3 else m.moment(0, 5)
        for p in rnd.sample([x for x in m.people if x != a], rnd.randint(3, 7)):
            m.add(t, a, p, uniform(15, 160) * 1000, "night")
            t += minutes(uniform(1, 15))
    for _ in range(4):                                                    # скопированные карты
        a, t = m.person(), m.moment(9, 18)
        m.add(t, a, m.shops[0], uniform(2, 9) * 1000, channel="card")
        city = rnd.choice([c for c in CITIES if c != m.home[a]])
        m.add(t + minutes(uniform(10, 150)), a, m.shops[1], uniform(8, 150) * 1000, "two_cities", channel="card", city=city)
    for _ in range(5):                                                    # необычные суммы
        m.add(m.moment(), m.person(), rnd.choice(m.people), uniform(90, 700) * 1000, "amount")
    # --- обычная жизнь, похожая на мошенничество ---
    m.age["FIRM"] = 1500
    payday = START + timedelta(days=4, hours=10)
    for i, p in enumerate(m.people[:18]):                                 # зарплата
        m.add(payday + minutes(3 * i), "FIRM", p, uniform(150, 400) * 1000, channel="web")
    friend, t = m.people[20], m.moment(10, 12)                            # сбор на подарок, деньги ушли в магазин
    for p in m.people[21:31]:
        m.add(t + minutes(uniform(5, 300)), p, friend, 6000)
    m.add(t + timedelta(hours=6), friend, m.shops[3], 58_000, channel="card")
    m.add(m.moment(), m.person(), m.shops[0], uniform(900, 4000) * 1000, channel="web")     # машина в салоне
    m.add(m.moment(), m.person(), m.people[31], uniform(900, 4000) * 1000, channel="web")   # машина с рук
    son, t = m.people[32], m.moment(10, 14)                               # родители прислали деньги на учёбу
    m.add(t, m.people[33], son, 350_000)
    m.add(t + minutes(40), son, "UNIVERSITY", 350_000, channel="web")
    a, t = m.people[34], m.moment(23, 24)                                 # раздал долги поздно вечером знакомым
    for i, p in enumerate(m.people[35:39]):
        m.add(START + timedelta(days=i % 2, hours=12 + i), a, p, 3000)
        m.add(t + minutes(2 * i), a, p, 20_000)
    a, t = m.person(), m.moment(6, 10)                                    # перелёт: два города за полдня
    m.add(t, a, m.shops[2], 3000, channel="card")
    m.add(t + timedelta(hours=5), a, m.shops[4], 9000, channel="card", city=rnd.choice(CITIES))
    return m.rows


def to_csv(rows, labels=False):
    lines = [HEAD + (",is_suspicious" if labels else "")]
    for i, (when, a, b, amount, channel, city, days, bad) in enumerate(sorted(rows, key=lambda r: r[0]), 1):
        lines.append(f"T{i:06},{when:%Y-%m-%d %H:%M:%S},{a},{b},{amount},{channel},{city},{days}"
                     + (f",{int(bool(bad))}" if labels else ""))
    return ("\n".join(lines) + "\n").encode("utf-8")


def answers(rows):
    """Номер операции -> вид схемы, в которую она входит."""
    return {f"T{i:06}": row[-1] for i, row in enumerate(sorted(rows, key=lambda r: r[0]), 1) if row[-1]}


def main():
    from collections import Counter
    from pathlib import Path

    from trace_lite import rules
    from trace_lite.loader import load_csv
    from trace_lite.quality import measure
    from trace_lite.scoring import analyze

    example = Path(__file__).parent.parent / "data" / "labeled_example.csv"
    example.write_bytes(to_csv(generate_hard(2027), labels=True))

    seeds = range(1000, 1050)  # при настройке порогов эти наборы не участвовали
    schemes = rules.SCHEMES
    for title, chosen in (("Все правила", schemes), ("Без трёх своих признаков", [r for r in schemes if r.__name__ not in OWN])):
        rules.SCHEMES = chosen
        found, everything, extra = Counter(), Counter(), 0
        for seed in seeds:
            rows = generate_hard(seed)
            transactions, labels, _ = load_csv(to_csv(rows, labels=True))
            quality, kinds = measure(analyze(transactions), labels), answers(rows)
            everything.update(kinds.values())
            found.update(kind for tx_id, kind in kinds.items() if tx_id not in quality["misses"])
            extra += len(quality["false_alarms"])
        hits, bad = sum(found.values()), sum(everything.values())
        print(f"{title}, наборов {len(seeds)}: precision {hits / (hits + extra):.0%}, recall {hits / bad:.0%}")
        for kind, count in everything.most_common():
            print(f"  {kind:12} найдено {found[kind] / count:.0%} из {count}")
    rules.SCHEMES = schemes


if __name__ == "__main__":
    main()
