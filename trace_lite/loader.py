"""Чтение и проверка CSV. Строки с ошибками пропускаем и называем, непонятный файл не принимаем."""
import csv
import io
import math
import re
from datetime import datetime
from typing import NamedTuple

COLUMNS = (
    "transaction_id", "timestamp", "sender_account", "receiver_account",
    "amount", "channel", "city", "sender_account_age_days",
)
# Необязательная колонка с правильными ответами: по ней считаем качество правил
LABELS = ("is_suspicious", "is_fraud", "suspicious", "fraud", "label")
YES, NO = {"1", "true", "yes", "да"}, {"0", "false", "no", "нет"}
MAX_ROWS = 50_000


class DataError(ValueError):
    """Ошибка в файле, текст которой можно показать пользователю."""


class Transaction(NamedTuple):
    id: str
    time: datetime
    sender: str
    receiver: str
    amount: float
    channel: str
    city: str
    age: int  # сколько дней существует счёт отправителя


class Loaded(NamedTuple):
    transactions: list  # операции по времени
    labels: dict | None  # правильные ответы, если они есть в файле
    skipped: list        # пропущенные строки: [{"why": ..., "count": ..., "lines": ...}]


def decode(raw: bytes) -> str:
    """Excel сохраняет CSV в разных кодировках, поэтому пробуем по очереди."""
    if raw[:2] in (b"\xff\xfe", b"\xfe\xff"):
        encodings = ["utf-16"]
    else:
        encodings = ["utf-8-sig", "cp1251"]
    for encoding in encodings:
        try:
            text = raw.decode(encoding)
        except UnicodeDecodeError:
            continue
        if "\0" not in text:
            return text
    raise DataError("Это не похоже на CSV. Выберите таблицу с транзакциями в формате .csv.")


def parse_time(text: str):
    """Понимает 2026-11-14 03:12:45 и вид из русского Excel: 14.11.2026 3:12."""
    if ":" not in text:
        return None
    try:
        return datetime.fromisoformat(text).replace(tzinfo=None)
    except ValueError:
        pass
    for form in ("%d.%m.%Y %H:%M:%S", "%d.%m.%Y %H:%M"):
        try:
            return datetime.strptime(text, form)
        except ValueError:
            pass
    return None


def parse_number(text: str):
    """Понимает 49900, 49 900,50 и 49,900.50."""
    text = re.sub(r"\s", "", text)
    if re.fullmatch(r"-?\d{1,3}(,\d{3})+(\.\d+)?", text):
        text = text.replace(",", "")
    try:
        value = float(text.replace(",", "."))
    except ValueError:
        return None
    return value if math.isfinite(value) else None


def lines_text(lines):
    more = len(lines) - 5
    return ", ".join(map(str, lines[:5])) + (f" и ещё {more}" if more > 0 else "")


def load_csv(raw: bytes) -> Loaded:
    if not raw.strip():
        raise DataError("Файл пустой.")
    text = decode(raw)
    first_line = next((line for line in text.splitlines() if line.strip()), "")
    if not first_line:
        raise DataError("Файл пустой.")
    delimiter = max(",;\t", key=first_line.count)
    reader = csv.reader(io.StringIO(text, newline=""), delimiter=delimiter)
    try:
        return read_rows(reader)
    except csv.Error:
        raise DataError(f"Не удалось прочитать строку {reader.line_num}. Проверьте кавычки в файле.") from None


def read_rows(reader):
    filled = (row for row in reader if any(cell.strip() for cell in row))
    header = [name.strip().lower() for name in next(filled)]
    missing = [name for name in COLUMNS if name not in header]
    if missing:
        raise DataError("Не хватает колонок: " + ", ".join(missing) + ".")
    places = [header.index(name) for name in COLUMNS]
    label_place = next((header.index(name) for name in LABELS if name in header), None)

    transactions, labels, problems, seen = [], {}, {}, set()
    for row in filled:
        if len(transactions) == MAX_ROWS:
            raise DataError("В файле больше 50 000 операций. Разделите его на части.")
        problem = None
        if len(row) != len(header):
            problem = f"Другое число полей (нужно {len(header)})"
        else:
            tx_id, time, sender, receiver, amount, channel, city, age = (row[p].strip() for p in places)
            when, money, days = parse_time(time), parse_number(amount), parse_number(age)
            if not all((tx_id, time, sender, receiver, amount, channel, city, age)):
                problem = "Пустые значения"
            elif when is None:
                problem = "Неверная дата (нужен вид 2026-11-14 03:12:45)"
            elif money is None or money <= 0:
                problem = "Неверная сумма (нужно число больше нуля)"
            elif days is None or days < 0:
                problem = "Неверный возраст счёта (нужно число дней)"
            elif tx_id in seen:
                problem = "Повторяется transaction_id"
        if problem:
            problems.setdefault(problem, []).append(reader.line_num)
            continue
        seen.add(tx_id)
        transactions.append(Transaction(tx_id, when, sender, receiver, money, channel.lower(), city, int(days)))
        if label_place is not None:
            labels[tx_id] = row[label_place].strip().lower()

    skipped = [{"why": why, "count": len(lines), "lines": lines_text(lines)} for why, lines in problems.items()]
    if sum(p["count"] for p in skipped) > len(transactions):
        raise DataError("В файле слишком много ошибок. " + " ".join(f"{p['why']}, строки: {p['lines']}." for p in skipped))
    if not transactions:
        raise DataError("В файле есть заголовок, но нет транзакций.")
    transactions.sort(key=lambda t: (t.time, t.id))
    marked = labels and all(value in YES | NO for value in labels.values())
    return Loaded(transactions, {i: value in YES for i, value in labels.items()} if marked else None, skipped)
