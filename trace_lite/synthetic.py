"""Новые вымышленные данные с известной разметкой: проверяем правила не только на демо-файле."""
from __future__ import annotations

import numpy as np
import pandas as pd

CITIES = ["Актобе", "Астана", "Алматы", "Караганда", "Шымкент"]


def generate(seed: int, n_normal: int = 900) -> tuple[pd.DataFrame, set[str]]:
    rng = np.random.default_rng(seed)
    start = pd.Timestamp("2026-10-01")
    people = [f"P{i:03d}" for i in range(180)]
    shops = [f"SHOP{i}" for i in range(10)]
    home = {p: str(rng.choice(CITIES)) for p in people}
    age = {p: int(rng.integers(5, 2500)) for p in people}
    usual = {p: float(rng.lognormal(9.2, 0.5)) for p in people}
    rows: list[tuple] = []

    def add(when, src, dst, amount, bad, channel="mobile", city=None):
        rows.append((when, src, dst, max(500, round(float(amount), -2)), channel,
                     city or home.get(src, "Астана"), age.setdefault(src, int(rng.integers(3, 28))), bad))

    def moment(low=8, high=22):
        return start + pd.Timedelta(days=int(rng.integers(1, 28)), minutes=int(rng.integers(low * 60, high * 60)))

    def later(when, low, high):
        return when + pd.Timedelta(minutes=int(rng.integers(low, high)))

    for _ in range(n_normal):                                         # обычная жизнь
        src = str(rng.choice(people))
        dst = str(rng.choice(shops if rng.random() < 0.4 else [p for p in people if p != src]))
        when = moment(0, 5) if rng.random() < 0.03 else moment()
        add(when, src, dst, usual[src] * rng.lognormal(0, 0.5), False, str(rng.choice(["mobile", "card", "web"])))
    for _ in range(3):                                                # честные крупные покупки
        add(moment(), str(rng.choice(people)), str(rng.choice(shops)), rng.integers(400_000, 3_000_000), False, "web")
    for k in range(2):                                                # зарплата
        when = moment(9, 11)
        for person in rng.choice(people, 15, replace=False):
            add(later(when, 0, 55), f"FIRMA{k}", str(person), rng.integers(140_000, 420_000), False, "web")

    for k in range(3):                                                # цепочка посредников
        when, amount, src = moment(9, 18), rng.integers(200_000, 900_000), str(rng.choice(people))
        for hop in range(int(rng.integers(3, 6))):
            dst = f"MULE{k}{hop}"
            add(when, src, dst, amount, True)
            src, amount, when = dst, amount * rng.uniform(0.92, 0.99), later(when, 8, 70)
    when, amount = moment(9, 16), rng.integers(200_000, 500_000)      # круг
    ring = [str(x) for x in rng.choice(people, 4, replace=False)]
    for src, dst in zip(ring, ring[1:] + ring[:1]):
        add(when, src, dst, amount, True)
        amount, when = amount * 0.99, later(when, 30, 150)
    for limit in (50_000, 200_000):                                   # дробление
        when, (src, dst) = moment(9, 15), rng.choice(people, 2, replace=False)
        for _ in range(int(rng.integers(3, 7))):
            add(when, str(src), str(dst), limit * rng.uniform(0.975, 0.998), True)
            when = later(when, 15, 80)
    when, total = moment(9, 12), 0                                    # сборщик
    for person in rng.choice(people, int(rng.integers(6, 12)), replace=False):
        amount = rng.integers(15_000, 60_000)
        total += amount
        add(when, str(person), "COLLECT", amount, True)
        when = later(when, 30, 200)
    add(when, "COLLECT", "CASHOUT", total * rng.uniform(0.85, 0.97), True)
    when, src = moment(1, 4), str(rng.choice(people))                 # ночная серия
    for person in rng.choice([p for p in people if p != src], 5, replace=False):
        add(when, src, str(person), usual[src] * rng.uniform(2, 6), True)
        when = later(when, 1, 6)
    for person in rng.choice(people, 3, replace=False):               # разовая необычная сумма
        add(moment(), str(person), f"NEW{person}", usual[str(person)] * rng.uniform(15, 40), True)
    for person in rng.choice(people, 3, replace=False):               # два города сразу
        person, when = str(person), moment(10, 20)
        far = "Шымкент" if home[person] != "Шымкент" else "Актобе"
        add(when, person, shops[0], usual[person], False, "card")
        add(later(when, 12, 40), person, shops[1], usual[person] * rng.uniform(1.6, 3), True, "card", far)

    df = pd.DataFrame(rows, columns=["timestamp", "sender_account", "receiver_account", "amount",
                                     "channel", "city", "sender_account_age_days", "bad"])
    df = df.sort_values("timestamp", kind="stable").reset_index(drop=True)
    df.insert(0, "transaction_id", [f"S{i:05d}" for i in range(1, len(df) + 1)])
    return df.drop(columns="bad"), set(df.loc[df["bad"], "transaction_id"])
