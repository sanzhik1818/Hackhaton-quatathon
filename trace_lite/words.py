"""Оформление чисел и слов в объяснениях.

Между числом и словом стоит неразрывный пробел, чтобы сумма не делилась на две строки."""

GAP = "\u00a0"


def number(value):
    return f"{value:,.0f}".replace(",", GAP)


def money(value):
    return number(value) + GAP + "₸"


def plural(count, one, few, many):
    """1 перевод, 2 перевода, 5 переводов."""
    if count % 10 == 1 and count % 100 != 11:
        word = one
    elif count % 10 in (2, 3, 4) and count % 100 not in (12, 13, 14):
        word = few
    else:
        word = many
    return f"{number(count)}{GAP}{word}"


def span(delta):
    hours, minutes = divmod(int(delta.total_seconds() // 60), 60)
    if not hours:
        return f"{minutes or 1}{GAP}мин"
    if hours >= 48:
        return f"{hours // 24}{GAP}дн."
    return f"{hours}{GAP}ч" + (f"{GAP}{minutes}{GAP}мин" if minutes and hours < 10 else "")


def percent(part):
    return f"{part:.0%}"
