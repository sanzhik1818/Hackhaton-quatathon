"""Доказательства для защиты. Запуск:  python -m tests.evidence

1. Что находят простые правила из условия кейса и что добавляют наши.
2. Что потеряется без каждого правила.
3. Насколько результат зависит от порогов: меняем каждый в обе стороны."""
from datetime import timedelta
from pathlib import Path
from statistics import median

from trace_lite import rules
from trace_lite.loader import load_csv
from trace_lite.scoring import HIGH, analyze

DEMO = load_csv((Path(__file__).parent.parent / "data" / "transactions.csv").read_bytes())[0]
HOUR, MINUTE = timedelta(hours=1), timedelta(minutes=1)


def high():
    return {t["id"] for t in analyze(DEMO)["transactions"] if t["score"] >= HIGH}


def simple_rules():
    """Шесть примеров из условия, каждый сам по себе, без связи между операциями."""
    ledger, marked = rules.Ledger(DEMO), {}
    for t in DEMO:
        own = ledger.sent[t.sender]
        others = [x.amount for x in own if x.id != t.id]
        around = [x for x in ledger.received[t.receiver] if abs(x.time - t.time) <= 24 * HOUR]
        arrived = rules.between(ledger.received.get(t.sender, []), t.time - HOUR, t.time)
        signs = {
            "сумма в 8 раз выше обычной": len(others) >= 2 and t.amount >= 8 * median(others),
            "ночь или серия за 10 минут": t.time.hour < 6 or len([x for x in own if abs(x.time - t.time) <= 10 * MINUTE]) >= 4,
            "новый счёт, крупная сумма": t.age < 30 and t.amount >= 100_000,
            "транзит за час": any(0.85 <= t.amount / x.amount <= 1 for x in arrived if x.id != t.id),
            "8 и больше отправителей за сутки": len({x.sender for x in around}) >= 8,
            "чуть ниже круглой суммы": any(0.98 * x <= t.amount < x for x in rules.LIMITS),
        }
        marked[t.id] = [name for name, found in signs.items() if found]
    return marked


VARIANTS = {
    "CHAIN_GAP": [60 * MINUTE, 6 * HOUR], "CHAIN_KEEP": [0.70, 0.90],
    "RING_GAP": [24 * HOUR, 96 * HOUR], "RING_KEEP": [0.75, 0.95],
    "SPLIT_GAP": [2 * HOUR, 8 * HOUR], "SPLIT_KEEP": [0.75, 0.95], "SPLIT_PARTS": [3],
    "CROWD": [4, 10], "CROWD_GAP": [36 * HOUR, 96 * HOUR], "CROWD_KEEP": [0.60, 0.95],
    "NEAR_LIMIT": [0.90, 0.98], "LIMIT_COUNT": [2, 5], "NIGHT_GAP": [6 * MINUTE, 60 * MINUTE], "NIGHT_NEW": [2, 5],
    "CARD_TIMES": [1, 2.5], "UNUSUAL_TIMES": [5, 15], "UNUSUAL_SUM": [60_000, 190_000], "LARGE": [30_000, 100_000],
}


def show(value):
    if isinstance(value, timedelta):
        return f"{value / HOUR:g} ч" if value >= HOUR else f"{value / MINUTE:g} мин"
    return f"{value:g}"


def main():
    ours, marked = high(), simple_rules()
    simple = {i for i, signs in marked.items() if signs}
    print(f"Простые правила отметили {len(simple)} операций, наша система {len(ours)}.")
    print(f"  общих {len(simple & ours)}, только у простых {len(simple - ours)}, только у нас {len(ours - simple)}: {sorted(ours - simple)}")
    own = {i for c in analyze(DEMO)["cases"] if c["own"] for i in c["tx"]}
    print(f"Свои признаки объясняют {len(own)} операций, из них простые правила не видят {len(own - simple)}: {sorted(own - simple)}\n")

    print("Без каждого правила из высокого риска пропадёт:")
    schemes = rules.SCHEMES
    for rule in schemes:
        rules.SCHEMES = [r for r in schemes if r is not rule]
        print(f"  {rule.__name__:18} {len(ours - high())}")
    rules.SCHEMES = schemes

    print("\nМеняем пороги. Справа: новое значение и сколько операций вошло в высокий риск или вышло из него")
    checks = same = 0
    for name, values in VARIANTS.items():
        now, changes = getattr(rules, name), []
        for value in values:
            setattr(rules, name, value)
            moved = len(high() ^ ours)
            checks, same = checks + 1, same + (moved == 0)
            changes.append(f"{show(value):>7}: {moved}")
        setattr(rules, name, now)
        print(f"  {name:14} сейчас {show(now):>7}   " + "   ".join(changes))
    print(f"Проверок {checks}, список не изменился в {same}.")


if __name__ == "__main__":
    main()
