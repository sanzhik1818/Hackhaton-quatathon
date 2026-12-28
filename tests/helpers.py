"""Короткая запись операций для тестов."""
import io
from datetime import datetime, timedelta

from tests.synthetic import HEAD
from trace_lite.loader import load_csv
from trace_lite.scoring import analyze

DAY = datetime(2026, 11, 3)


def tx(when, sender, receiver, amount, channel="mobile", city="Актобе", age=900):
    """when: сколько часов прошло от полуночи 3 ноября."""
    time = when if isinstance(when, datetime) else DAY + timedelta(hours=when)
    return time, sender, receiver, amount, channel, city, age


def make_csv(rows, head=HEAD):
    lines = [f"T{i:06},{t:%Y-%m-%d %H:%M:%S},{a},{b},{m},{c},{city},{age}"
             for i, (t, a, b, m, c, city, age) in enumerate(rows, 1)]
    return "\n".join([head, *lines]).encode("utf-8")


def check(rows):
    return analyze(load_csv(make_csv(rows)).transactions)


def cases(rows, rule):
    return [c for c in check(rows)["cases"] if c["rule"] == rule]


def send(client, raw, name="file.csv"):
    return client.post("/api/files", data={"file": (io.BytesIO(raw), name)})
