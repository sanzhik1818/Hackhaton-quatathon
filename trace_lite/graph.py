"""Граф связей одного счёта: счета как узлы, переводы как стрелки."""
from __future__ import annotations

import math

import networkx as nx
import pandas as pd
import plotly.graph_objects as go

from .detectors import money
from .scoring import Analysis

STAGE, MONEY = "#00463c", "#e6f5c8"                         # те же цвета, что в flow.html
COLORS = {"высокий": "#ff7a63", "средний": "#f3bd57", "низкий": "#9fbfb5"}
MAX_NODES = 45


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
                     key=lambda x: (-risk[x], x))
        free = MAX_NODES - len(ring)
        hidden += max(0, len(new) - free)
        frontier = new[:free]
        seen |= set(new)
        ring |= {x: step for x in frontier}
    part = tx[tx["sender_account"].isin(ring) & tx["receiver_account"].isin(ring)]
    return _draw(a, part, _rings(part, ring), center=account), hidden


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


def _draw(a: Analysis, part: pd.DataFrame, pos: dict, center: str) -> go.Figure:
    info = a.accounts.set_index("account")
    fig = go.Figure()
    pairs = part.groupby(["sender_account", "receiver_account"]).agg(
        total=("amount", "sum"), n=("amount", "size"), risk=("level", lambda s: _worst(s)),
        first=("timestamp", "min"), ids=("transaction_id", lambda s: ", ".join(s.head(4))))
    labels = len(pairs) <= 14
    mid_x, mid_y, hover, arrows, sums, names = [], [], [], [], [], []
    for (src, dst), e in pairs.iterrows():
        (x0, y0), (x1, y1) = pos[src], pos[dst]
        arrows.append(dict(x=x1, y=y1, ax=x0, ay=y0, xref="x", yref="y", axref="x", ayref="y",
                           showarrow=True, arrowhead=2, arrowsize=1.1, standoff=20, startstandoff=18,
                           arrowwidth=2.4 if e.risk == "высокий" else 1.2, arrowcolor=MONEY,
                           opacity=0.9 if e.risk != "низкий" else 0.45, text=""))
        mx, my = x0 * 0.45 + x1 * 0.55, y0 * 0.45 + y1 * 0.55
        mid_x.append(mx)
        mid_y.append(my)
        hover.append(f"<b>{src} → {dst}</b><br>{money(e.total)}, переводов: {e.n}"
                     f"<br>первый: {e['first']:%d.%m %H:%M}<br>{e.ids}")
        if labels:
            sums.append(dict(x=mx, y=my, text=money(e.total), showarrow=False, yshift=11,
                               font=dict(size=12, color="white"), bgcolor=STAGE))
    fig.add_scatter(x=mid_x, y=mid_y, mode="markers", marker=dict(size=16, opacity=0), hovertext=hover,
                    hoverinfo="text", showlegend=False)
    xs, ys = [p[0] for p in pos.values()], [p[1] for p in pos.values()]
    tallest = pd.Series(xs).round(3).value_counts().max()
    for level in COLORS:
        nodes = [n for n in pos if info.at[n, "level"] == level]
        if not nodes:
            continue
        role = info["role"]
        names += [dict(x=pos[n][0], y=pos[n][1], yshift=-30 if n == center else 23 if pos[n][1] > 0.01 else -23, text=f"<b>{n}</b>" if n == center else n,
                       showarrow=False, font=dict(size=12, color="white"), bgcolor=STAGE, borderpad=0) for n in nodes]
        fig.add_scatter(
            x=[pos[n][0] for n in nodes], y=[pos[n][1] for n in nodes], mode="markers+text",
            text=[f"<b>{info.at[n, 'risk_score']}</b>" for n in nodes], textposition="middle center",
            textfont=dict(size=12, color="#1d1206"), name=f"{level} риск",
            marker=dict(size=[42 if n == center else 30 for n in nodes], color=COLORS[level], opacity=1, line=dict(width=0)),
            hovertext=[f"<b>{n}</b><br>{role[n]}<br>риск {info.at[n, 'risk_score']}<br>"
                       + "<br>".join(info.at[n, "reasons"]) for n in nodes], hoverinfo="text")
    pad = 0.45
    fig.update_xaxes(visible=False, range=[min(xs) - pad, max(xs) + pad])
    fig.update_yaxes(visible=False, range=[min(ys) - pad - 0.15, max(ys) + pad])
    fig.update_layout(annotations=arrows + sums + names,            # одним списком: по одной очень медленно
                      height=max(360 if tallest == 1 else 480, min(900, 62 * int(tallest) + 120)), margin=dict(l=8, r=8, t=8, b=8),
                      plot_bgcolor=STAGE, paper_bgcolor=STAGE, font=dict(color="white", family="Golos Text, sans-serif"),
                      legend=dict(orientation="h", y=1.04, x=0, font=dict(color="white", size=13)), hoverlabel=dict(align="left", bgcolor="white", font=dict(color="#10201c")))
    return fig


def _worst(levels: pd.Series) -> str:
    return next((x for x in COLORS if (levels == x).any()), "низкий")
