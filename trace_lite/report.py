"""Отчёт для аналитика: таблица операций, которую сразу открывает Excel."""
import csv
import io

LEVELS = {"high": "высокий", "medium": "средний", "low": "низкий"}
HEADER = ["Операция", "Время", "Откуда", "Куда", "Сумма, тенге", "Канал", "Город", "Риск", "Уровень", "Причины"]


def safe(value):
    """Excel выполняет ячейки, которые начинаются с =, +, - или @. Превращаем их в обычный текст."""
    text = str(value)
    return "'" + text if text[:1] in ("=", "+", "-", "@", "\t") else text


def to_csv(transactions, decision=()):
    """decision: строки с решением аналитика, они стоят под таблицей."""
    out = io.StringIO()
    writer = csv.writer(out, delimiter=";", lineterminator="\r\n")
    writer.writerow(HEADER)
    for t in transactions:
        amount = f"{t['amount']:.2f}".rstrip("0").rstrip(".").replace(".", ",")
        writer.writerow([safe(t["id"]), t["time"], safe(t["from"]), safe(t["to"]), amount, safe(t["channel"]),
                         safe(t["city"]), t["score"], LEVELS[t["level"]], "; ".join(t["reasons"])])
    if any(value for _, value in decision):
        writer.writerow([])
        writer.writerows([name, safe(value)] for name, value in decision if value)
    return out.getvalue().encode("utf-8-sig")
