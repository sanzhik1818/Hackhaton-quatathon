"""Рисует граф: счета как узлы, переводы как стрелки."""
from __future__ import annotations

import math

import networkx as nx
import pandas as pd
import plotly.graph_objects as go

from .detectors import Scheme, money
from .scoring import Analysis

COLORS = {"высокий": "#c8374a", "средний": "#d98a1f", "низкий": "#6f8399"}
SYMBOLS = {"высокий": "diamond", "средний": "square", "низкий": "circle"}  # риск виден и без цвета
MAX_NODES = 45


def scheme_figure(a: Analysis, scheme: Scheme) -> go.Figure:
    part = a.transactions[a.transactions["transaction_id"].isin(scheme.tx_ids)]
    pos = _circle(part) if scheme.kind == "Деньги по кругу" else _left_to_right(part)
    return _draw(a, part, pos, roles=scheme.roles)


def account_figure(a: Analysis, account: str, steps: int, only_risky: bool) -> tuple[go.Figure, int]:
    """Счёт и его соседи на 1–2 шага. Второе значение: сколько счетов не поместилось."""
    tx = a.transactions
    if only_risky:
        tx = tx[tx["risk_score"] >= 40]
    risk = a.accounts.set_index("account")["risk_score"]
    ring, hidden, seen = {account: 0}, 0, {account}
    frontier = [account]
    for step in range(1, steps + 1):
        # через магазин проходят все подряд, такие связи ничего не объясняют
        base = [x for x in frontier if x == account or x not in a.merchants]
        touch = tx[tx["sender_account"].isin(base) | tx["receiver_account"].isin(base)]
        new = sorted((set(touch["sender_account"]) | set(touch["receiver_account"])) - seen,
                     key=lambda x: -risk[x])
        free = MAX_NODES - len(ring)
        hidden += max(0, len(new) - free)
        frontier = new[:free]
        seen |= set(new)
        ring |= {x: step for x in frontier}
    part = tx[tx["sender_account"].isin(ring) & tx["receiver_account"].isin(ring)]
    return _draw(a, part, _rings(part, ring), center=account), hidden


def _left_to_right(part: pd.DataFrame) -> dict:
    layer: dict[str, int] = {}
    for row in part.sort_values("timestamp").itertuples():
        layer.setdefault(row.sender_account, 0)
        layer[row.receiver_account] = max(layer.get(row.receiver_account, 0), layer[row.sender_account] + 1)
    columns: dict[int, list[str]] = {}
    for account, x in layer.items():
        columns.setdefault(x, []).append(account)
    return {acc: (x, (len(col) - 1) / 2 - i) for x, col in columns.items() for i, acc in enumerate(col)}


def _circle(part: pd.DataFrame) -> dict:
    order = list(dict.fromkeys(part.sort_values("timestamp")["sender_account"]))
    return {acc: (math.sin(2 * math.pi * i / len(order)), math.cos(2 * math.pi * i / len(order)))
            for i, acc in enumerate(order)}


def _rings(part: pd.DataFrame, ring: dict[str, int]) -> dict:
    g = nx.Graph(list(zip(part["sender_account"], part["receiver_account"])))
    pos, angle = {}, {}
    for step in range(max(ring.values(), default=0) + 1):
        nodes = [n for n, s in ring.items() if s == step]
        if step == 2:                                      # соседей ставим рядом с их связями
            nodes.sort(key=lambda n: min((angle[p] for p in g.neighbors(n) if ring.get(p) == 1), default=0)
                       if n in g else 0)
        for i, node in enumerate(nodes):
            angle[node] = 2 * math.pi * i / max(1, len(nodes))
            pos[node] = (step * math.sin(angle[node]), step * math.cos(angle[node]))
    return pos


def _draw(a: Analysis, part: pd.DataFrame, pos: dict, roles=None, center=None) -> go.Figure:
    info = a.accounts.set_index("account")
    fig = go.Figure()
    pairs = part.groupby(["sender_account", "receiver_account"]).agg(
        total=("amount", "sum"), n=("amount", "size"), risk=("level", lambda s: _worst(s)),
        first=("timestamp", "min"), ids=("transaction_id", lambda s: ", ".join(s.head(4))))
    labels = len(pairs) <= 14
    mid_x, mid_y, hover, arrows, sums = [], [], [], [], []
    for (src, dst), e in pairs.iterrows():
        (x0, y0), (x1, y1) = pos[src], pos[dst]
        arrows.append(dict(x=x1, y=y1, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y",
                           showarrow=True, arrowhead=2, arrowsize=1.1, standoff=15, startstandoff=13,
                           arrowwidth=2.4 if e.risk == "высокий" else 1.2, arrowcolor=COLORS[e.risk],
                           opacity=0.9 if e.risk != "низкий" else 0.45, text=""))
        mx, my = x0 * 0.45 + x1 * 0.55, y0 * 0.45 + y1 * 0.55
        mid_x.append(mx)
        mid_y.append(my)
        hover.append(f"<b>{src} → {dst}</b><br>{money(e.total)}, переводов: {e.n}"
                     f"<br>первый: {e['first']:%d.%m %H:%M}<br>{e.ids}")
        if labels:
            sums.append(dict(x=mx, y=my, text=money(e.total), showarrow=False, yshift=11,
                               font=dict(size=12, color="#22303c"), bgcolor="rgba(255,255,255,0.85)"))
    fig.add_scatter(x=mid_x, y=mid_y, mode="markers", marker=dict(size=16, opacity=0), hovertext=hover,
                    hoverinfo="text", showlegend=False)
    xs, ys = [p[0] for p in pos.values()], [p[1] for p in pos.values()]
    tallest = pd.Series(xs).round(3).value_counts().max()
    crowded = center is None and tallest > 4               # длинный столбец: подписи слева, чтобы не мешали стрелкам
    for level in COLORS:
        nodes = [n for n in pos if info.at[n, "level"] == level]
        if not nodes:
            continue
        role = {n: (roles or {}).get(n, info.at[n, "role"]) for n in nodes}
        text = [f"<b>{n}</b><br>{role[n]}" if labels or n == center else n for n in nodes]
        fig.add_scatter(
            x=[pos[n][0] for n in nodes], y=[pos[n][1] for n in nodes], mode="markers+text", text=text,
            textposition=["middle left" if crowded and pos[n][0] == min(xs) else "bottom center" for n in nodes], textfont=dict(size=12, color="#22303c"), name=f"{level} риск",
            marker=dict(size=[30 if n == center else 22 for n in nodes], color=COLORS[level],
                        symbol=SYMBOLS[level], opacity=1, line=dict(width=2, color="white")),
            hovertext=[f"<b>{n}</b><br>{role[n]}<br>риск {info.at[n, 'risk_score']}<br>"
                       + "<br>".join(info.at[n, "reasons"]) for n in nodes], hoverinfo="text")
    pad = 0.45
    fig.update_xaxes(visible=False, range=[min(xs) - pad * (1.6 if crowded else 1), max(xs) + pad])
    fig.update_yaxes(visible=False, range=[min(ys) - pad - 0.15, max(ys) + pad])
    fig.update_layout(annotations=arrows + sums,            # одним списком: по одной очень медленно
                      height=max(360 if tallest == 1 else 480, min(900, 62 * int(tallest) + 120)), margin=dict(l=8, r=8, t=8, b=8),
                      plot_bgcolor="white", paper_bgcolor="white", font=dict(color="#22303c"),
                      legend=dict(orientation="h", y=1.04, x=0), hoverlabel=dict(align="left"))
    return fig


def _worst(levels: pd.Series) -> str:
    return next((x for x in COLORS if (levels == x).any()), "низкий")
