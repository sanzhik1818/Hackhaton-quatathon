"""Анимированная схема дела: переводы появляются в том порядке, в котором шли деньги."""
from __future__ import annotations

import json
import math
from pathlib import Path

import pandas as pd

from .detectors import Scheme, duration
from .scoring import Analysis

TEMPLATE = Path(__file__).with_name("flow.html")


def flow_html(a: Analysis, scheme: Scheme) -> tuple[str, int]:
    """Готовая страница со схемой и её высота в пикселях."""
    part = (a.transactions[a.transactions["transaction_id"].isin(scheme.tx_ids)]
            .sort_values("timestamp", kind="stable"))
    pos = _circle(part) if scheme.kind == "Деньги по кругу" else _left_to_right(part)
    info = a.accounts.set_index("account")
    income, spent = part.groupby("receiver_account")["amount"].sum(), part.groupby("sender_account")["amount"].sum()
    column = pd.Series([round(x, 3) for x, _ in pos.values()]).value_counts()
    circle = scheme.kind == "Деньги по кругу"
    nodes = []
    for account, (x, y) in pos.items():
        role, kept = scheme.roles.get(account, info.at[account, "role"]), ""
        if role in ("посредник", "сборщик") and account in spent and account in income:
            share = 1 - spent[account] / income[account]
            kept = f"оставил {share:.1%}".replace(".", ",") if share > 0 else ""
        crowded = not circle and column[round(x, 3)] > 4          # в длинном столбце подпись ставим сбоку
        nodes.append({"side": ("left" if x < 0.5 else "right") if crowded else "", "id": account, "x": x, "y": y, "role": role, "kept": kept,
                      "score": int(info.at[account, "risk_score"]), "level": info.at[account, "level"]})
    start = part["timestamp"].iloc[0]
    pair_total = part.groupby(["sender_account", "receiver_account"]).size()
    pair_seen: dict[tuple, int] = {}
    edges = []
    for row in part.itertuples():
        pair = (row.sender_account, row.receiver_account)
        pair_seen[pair] = pair_seen.get(pair, 0) + 1
        edges.append({"id": row.transaction_id, "from": pair[0], "to": pair[1], "amount": row.amount,
                      "date": f"{row.timestamp:%d.%m}", "time": f"{row.timestamp:%H:%M}",
                      "at": (row.timestamp - start).total_seconds(),
                      "after": duration(row.timestamp - start) if row.timestamp > start else "",
                      "shift": pair_seen[pair] - (pair_total[pair] + 1) / 2})
    tallest = max(n * (46 if n > 4 else 118) for n in column)
    parallel = int(pair_total.max())
    flat = not circle and parallel == 1 and column.max() == 1
    # толщина самого большого потока: подпись с суммой должна поместиться внутри
    thick = 30 if circle else 54 if flat else 21 * parallel if parallel > 1 else 120 if column.max() > 4 and len(edges) < 8 else 84
    height = 430 if circle else int(max(200 if flat else 250, tallest + 40, 40 * parallel + 80))
    # «<» экранируем: названия счетов приходят из файла пользователя
    data = json.dumps({"nodes": nodes, "edges": edges, "height": height, "thick": thick, "circle": circle}, ensure_ascii=False, default=float)
    return TEMPLATE.read_text(encoding="utf-8").replace("/*DATA*/null", data.replace("<", "\\u003c")), height + 82


def _left_to_right(part: pd.DataFrame) -> dict[str, tuple[float, float]]:
    layer: dict[str, int] = {}
    for row in part.itertuples():
        layer.setdefault(row.sender_account, 0)
        layer[row.receiver_account] = max(layer.get(row.receiver_account, 0), layer[row.sender_account] + 1)
    columns: dict[int, list[str]] = {}
    for account, x in layer.items():
        columns.setdefault(x, []).append(account)
    last = max(columns)
    return {acc: (x / last, (i + 0.5) / len(col)) for x, col in columns.items() for i, acc in enumerate(col)}


def _circle(part: pd.DataFrame) -> dict[str, tuple[float, float]]:
    order = list(dict.fromkeys(part["sender_account"]))
    turn = [2 * math.pi * i / len(order) for i in range(len(order))]
    return {acc: (0.5 + 0.36 * math.sin(t), 0.5 - 0.36 * math.cos(t)) for acc, t in zip(order, turn)}
