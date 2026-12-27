"""Чтение и проверка CSV. Плохой файл даёт понятное сообщение, а не падение."""
from __future__ import annotations

import io
from dataclasses import dataclass, field

import pandas as pd

from .config import REQUIRED_COLUMNS


class CsvError(ValueError):
    """Файл нельзя разобрать. Текст ошибки показываем пользователю."""


@dataclass
class LoadResult:
    data: pd.DataFrame
    warnings: list[str] = field(default_factory=list)


def load_csv(raw: bytes) -> LoadResult:
    if not raw.strip():
        raise CsvError("Файл пустой.")
    for encoding in ("utf-8-sig", "cp1251"):
        try:
            text = raw.decode(encoding)
            break
        except UnicodeDecodeError:
            continue
    else:
        raise CsvError("Не удалось прочитать текст. Сохраните файл как CSV в кодировке UTF-8.")

    header = text.lstrip().splitlines()[0]
    sep = max(",;\t", key=header.count)
    try:
        df = pd.read_csv(io.StringIO(text), sep=sep, dtype=str, skipinitialspace=True)
    except (pd.errors.ParserError, pd.errors.EmptyDataError) as err:
        raise CsvError("Таблица повреждена: в строках разное число колонок.") from err

    df.columns = [str(c).strip().lower() for c in df.columns]
    missing = [c for c in REQUIRED_COLUMNS if c not in df.columns]
    if missing:
        raise CsvError("Не хватает колонок: " + ", ".join(missing))
    return _clean(df[REQUIRED_COLUMNS].copy())


def _clean(df: pd.DataFrame) -> LoadResult:
    warnings: list[str] = []
    total = len(df)
    for col in ("transaction_id", "sender_account", "receiver_account", "channel", "city"):
        df[col] = df[col].str.strip()
    df["timestamp"] = pd.to_datetime(df["timestamp"], errors="coerce", format="mixed")
    number = df["amount"].str.replace(r"[\s\u00a0₸]", "", regex=True).str.replace(",", ".")
    df["amount"] = pd.to_numeric(number, errors="coerce")
    df["sender_account_age_days"] = pd.to_numeric(df["sender_account_age_days"], errors="coerce")

    keys = ["transaction_id", "sender_account", "receiver_account"]
    checks = {
        "без номера операции или счёта": df[keys].isna().any(axis=1) | (df[keys] == "").any(axis=1),
        "с неверной датой": df["timestamp"].isna(),
        "с неверной суммой": df["amount"].isna() | (df["amount"] <= 0),
        "с повторным номером операции": df["transaction_id"].duplicated() & df["transaction_id"].notna(),
    }
    bad = pd.Series(False, index=df.index)
    for label, mask in checks.items():
        if mask.any():
            warnings.append(f"Пропущено строк {label}: {int(mask.sum())}")
        bad |= mask
    df = df[~bad]
    if df.empty:
        raise CsvError(f"Ни одна из {total} строк не прошла проверку. Проверьте даты и суммы.")
    df["channel"] = df["channel"].fillna("не указан")
    df["city"] = df["city"].fillna("не указан")
    return LoadResult(df.sort_values("timestamp", kind="stable").reset_index(drop=True), warnings)
