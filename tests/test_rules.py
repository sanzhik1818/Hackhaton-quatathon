"""Правила: находят своё, не цепляют обычную жизнь и не зависают."""
import time
from pathlib import Path

import pytest

from tests.helpers import cases, check, make_csv, tx
from tests.synthetic import answers, generate, generate_hard, to_csv
from trace_lite.cities import distance
from trace_lite.loader import load_csv
from trace_lite.quality import measure
from trace_lite.scoring import analyze

DATA = Path(__file__).parent.parent / "data"
DEMO, EXAMPLE = (DATA / "transactions.csv").read_bytes(), (DATA / "labeled_example.csv").read_bytes()
USUAL = [tx(24 * day + 12, "X", "SHOP", 3000 + day, "card") for day in range(5)]


def test_demo_scores_levels_and_reasons():
    result = analyze(load_csv(DEMO)[0])
    assert len(result["transactions"]) == 1000
    assert sum(t["level"] == "high" for t in result["transactions"]) == 100
    for item in [*result["transactions"], *result["accounts"].values()]:
        assert isinstance(item["score"], int) and 0 <= item["score"] <= 100
        assert item["level"] == ("high" if item["score"] >= 70 else "medium" if item["score"] >= 40 else "low")
        assert 1 <= len(item["reasons"]) <= 3 and all(item["reasons"])
        assert len(item["colors"]) == len(item["reasons"]) and set(item["colors"]) <= {"high", "medium", "low"}
        assert (item["level"] == "high") == ("high" in item["colors"])  # красная причина есть только у высокого риска


def test_demo_calm_groups():
    """Похоже на схему, но тревоги нет: три зарплаты и один сбор."""
    result = analyze(load_csv(DEMO)[0])
    calm, scores = result["calm"], {t["id"]: t["score"] for t in result["transactions"]}
    ids = [i for g in calm for i in g["tx"]]
    assert sorted(g["kind"] for g in calm) == ["gift", "salary", "salary", "salary"]
    assert len(ids) == len(set(ids)) == sum(g["count"] for g in calm) == 61
    assert sum(g["amount"] for g in calm) == 13_503_000
    assert all(scores[i] < 40 for i in ids)
    assert set(ids).isdisjoint(i for c in result["cases"] for i in c["tx"])
    assert not check(USUAL)["calm"]


@pytest.mark.parametrize("seed", range(15))
def test_every_rule_finds_its_scheme(seed):
    rows = generate(seed)
    transactions, labels, _ = load_csv(to_csv(rows, labels=True))
    result, kinds = analyze(transactions), answers(rows)
    quality = measure(result, labels)
    found = {kinds[i] for i in kinds if i not in quality["misses"]}
    assert found >= set(kinds.values()) - {"amount"}  # редкая сумма может не дотянуть до порога
    assert quality["precision"] >= 0.85 and quality["recall"] >= 0.95


def test_quality_on_hard_data():
    hits = flagged = bad = 0
    for seed in range(2000, 2020):
        transactions, labels, _ = load_csv(to_csv(generate_hard(seed), labels=True))
        quality = measure(analyze(transactions), labels)
        hits, flagged, bad = hits + quality["hits"], flagged + quality["flagged"], bad + quality["bad"]
    assert hits / flagged >= 0.9 and hits / bad >= 0.7


@pytest.mark.parametrize("seed", range(5))
def test_quiet_month_has_no_chains(seed):
    result = analyze(load_csv(to_csv(generate(seed, schemes=False)))[0])
    assert not [c for c in result["cases"] if c["rule"] in ("chain", "round_trip", "split")]


# ---------- Возможный пострадавший: деньги забрали у него, сам он схему не ведёт ----------

def chain(start, *accounts):
    return [tx(start + i / 3, a, b, 400_000 - 10_000 * i) for i, (a, b) in enumerate(zip(accounts, accounts[1:]))]


def test_first_in_chain_is_a_possible_victim():
    accounts = check(USUAL + chain(150, "X", "M1", "M2", "M3", "END"))["accounts"]
    assert accounts["X"]["victim"] and accounts["X"]["level"] == "medium"  # сумма намного выше обычной, но это его деньги
    assert all(accounts[a]["level"] == "high" and not accounts[a]["victim"] for a in ("M1", "M2", "M3", "END"))


def test_member_of_another_scheme_is_not_a_victim():
    accounts = check(USUAL + chain(150, "X", "M1", "M2", "END") + chain(200, "Y", "X", "M4", "END2"))["accounts"]
    assert accounts["X"]["level"] == "high" and not accounts["X"]["victim"]


@pytest.mark.parametrize("raw", [DEMO, EXAMPLE, *(to_csv(generate_hard(seed)) for seed in range(4))],
                         ids=["demo", "example", *(f"hard{seed}" for seed in range(4))])
def test_possible_victims_are_never_red(raw):
    result = analyze(load_csv(raw).transactions)
    victims = [a for a in result["accounts"].values() if a["victim"]]
    assert victims and all(a["score"] <= 60 and "high" not in a["colors"] for a in victims)
    for case in result["cases"]:
        for account, role in case["roles"].items():
            if role["name"] == "источник" and result["accounts"][account]["level"] == "high":
                others = [c for c in result["cases"] if c["id"] != case["id"] and account in c["roles"]]
                assert others, f"{account} красный только потому, что деньги ушли с него"


# ---------- Повторы одного счёта: раньше находилась только первая схема ----------

def test_two_night_series_of_one_account():
    rows = USUAL + [tx(24 * d + 3 + i / 30, "X", f"N{d}{i}", 60_000) for d in (6, 9) for i in range(5)]
    assert len(cases(rows, "night")) == 2


def test_night_series_over_midnight():
    assert len(cases(USUAL + [tx(24 * 6 + 23.8 + i / 12, "X", f"N{i}", 60_000) for i in range(5)], "night")) == 1


def test_structuring_with_similar_payment_later():
    rows = [tx(10 + i, "X", "Y", 49_800) for i in range(5)] + [tx(240, "X", "Y", 49_900)]
    found = cases(rows, "structuring")
    assert len(found) == 1 and len(found[0]["tx"]) == 5


def test_collector_works_twice():
    rows = [tx(24 * d + i, f"P{d}{i}", "C", 20_000 + i) for d in (0, 10) for i in range(10)]
    rows += [tx(24 * d + 20, "C", "Z", 190_000, age=9) for d in (0, 10)]
    assert len(cases(rows, "collector")) == 2


def test_split_time_counts_the_last_part():
    rows = [tx(10, "S", "A", 100_000), tx(10.1, "S", "B", 100_000), tx(11, "A", "T", 95_000), tx(10.5, "B", "T", 95_000)]
    found = cases(sorted(rows), "split")
    assert len(found) == 1 and len(found[0]["tx"]) == 4 and "за 1\u00a0ч" in found[0]["summary"]


# ---------- Обычная жизнь ----------

def test_big_sum_with_short_history_is_a_warning():
    rows = [tx(12, "X", "A", 5000), tx(40, "X", "B", 5200), tx(80, "X", "C", 130_000)]
    found = cases(rows, "amount")
    assert found[0]["level"] == "medium" and "мало истории" in found[0]["summary"]
    assert not cases([tx(12, "X", "A", 600_000), tx(40, "X", "B", 700_000)], "amount")  # счёт всегда переводит крупно
    assert cases([tx(12, "X", "A", 600_000)], "amount")[0]["level"] == "medium"


def test_card_in_two_cities():
    assert round(distance("Актобе", "Алматы"), -1) == 1690 and distance("Актобе", "Марс") is None
    first = tx(150, "X", "SHOP", 3000, "card")
    far = cases(USUAL + [first, tx(151.2, "X", "SHOP2", 90_000, "card", "Алматы")], "two_cities")
    assert far and far[0]["score"] >= 70
    assert not cases(USUAL + [first, tx(155, "X", "SHOP2", 90_000, "card", "Алматы")], "two_cities")   # успел долететь
    near = [tx(24 * d + 12, "X", "SHOP", 3000, "card", "Алматы") for d in range(5)]
    assert not cases(near + [tx(100.7, "X", "SHOP2", 90_000, "card", "Конаев")], "two_cities")          # соседние города


def test_city_age_and_channel_alone_are_not_high_risk():
    result = check(USUAL + [tx(150, "X", "SHOP", 3000, "card"), tx(150.3, "X", "SHOP2", 3100, "card", "Алматы")])
    assert max(t["score"] for t in result["transactions"]) < 70
    result = check([tx(3, "NEW", "SHOP", 900_000, "atm", "Уральск", age=1)])
    assert result["transactions"][0]["score"] < 70


def test_salary_and_gift_stay_low():
    result = {t["id"]: t for t in analyze(load_csv(DEMO)[0])["transactions"]}
    assert "зарплату" in result["T000097"]["reasons"][0] and result["T000097"]["level"] == "low"
    assert "сбор" in result["T000460"]["reasons"][0] and result["T000460"]["level"] == "low"


def test_gift_paid_in_a_shop_is_not_high_risk():
    shop = [tx(24 * d + 12 + p / 60, f"B{p}", "SHOP", 4000, "card") for d in range(12) for p in range(13)]
    rows = shop + [tx(200 + i / 4, f"P{i}", "FRIEND", 6000) for i in range(9)] + [tx(204, "FRIEND", "SHOP", 52_000, "card")]
    found = cases(rows, "collector")
    assert found and found[0]["level"] == "medium"


# ---------- Скорость: раньше такие файлы вешали программу ----------

def spend(rows):
    raw, start = make_csv(rows), time.perf_counter()
    analyze(load_csv(raw)[0])
    return time.perf_counter() - start


def test_no_hang_on_dense_data():
    pingpong = [tx(i / 30, *(("A", "B") if i % 2 else ("B", "A")), 100_000) for i in range(1000)]
    ladder = [tx(k / 6 + j / 60, f"M{k}", f"M{k + 1}", 900_000 - k * 100) for k in range(200) for j in range(4)]
    itself = [tx(i / 60, "A", "A", 100_000) for i in range(1000)]
    night = [tx(22 + i / 700, "A", f"N{i}", 60_000) for i in range(5000)]
    assert max(map(spend, (pingpong, ladder, itself, night))) < 5


def test_ten_thousand_operations_are_fast():
    rows = []
    for seed in range(10):
        rows += [(t, a if a.startswith("SHOP") else f"{a}_{seed}", b if b.startswith("SHOP") else f"{b}_{seed}", *rest)
                 for t, a, b, *rest in generate(seed)]
    raw, start = to_csv(rows), time.perf_counter()
    assert len(analyze(load_csv(raw)[0])["transactions"]) > 9000
    assert time.perf_counter() - start < 2
