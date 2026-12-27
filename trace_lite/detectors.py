"""Признаки риска. Каждый детектор возвращает сигналы с причиной простыми словами."""
from __future__ import annotations

import math
from dataclasses import dataclass, field

import networkx as nx
import pandas as pd

from . import config as c


@dataclass(frozen=True)
class Signal:
    tx_id: str
    code: str
    weight: float
    reason: str


@dataclass
class Scheme:
    """Связанная группа операций: то, что аналитик проверяет как одно дело."""
    kind: str
    tx_ids: list[str]
    roles: dict[str, str]
    amount: float
    note: str
    id: str = ""


@dataclass
class Findings:
    signals: list[Signal] = field(default_factory=list)
    schemes: list[Scheme] = field(default_factory=list)
    merchants: set[str] = field(default_factory=set)

    def add(self, tx_ids, code, weight, reason):
        self.signals += [Signal(t, code, weight, reason) for t in tx_ids]


def money(value: float) -> str:
    return f"{value:,.0f} ₸".replace(",", " ")


def duration(delta: pd.Timedelta) -> str:
    minutes = max(1, round(delta.total_seconds() / 60))
    return f"{minutes} мин" if minutes < 90 else f"{minutes / 60:.1f} ч".replace(".0", "").replace(".", ",")


def times(value: float) -> str:
    """«в 28 раз», «в 33 раза», «в 2,4 раза»."""
    if value < 10:
        return f"в {value:.1f} раза".replace(".", ",")
    n = round(value)
    return f"в {n} раза" if n % 10 in (2, 3, 4) and n % 100 not in (12, 13, 14) else f"в {n} раз"


def run_all(df: pd.DataFrame) -> Findings:
    found = Findings(merchants=find_merchants(df))
    ratio = amount_ratio(df)
    detect_amount(df, ratio, found)
    detect_bursts(df, found)
    detect_structuring(df, found)
    detect_flows(df, found)
    detect_collectors(df, found)
    detect_travel(df, ratio, found)
    detect_context(df, found)
    for number, scheme in enumerate(sorted(found.schemes, key=lambda s: -s.amount), 1):
        scheme.id = f"Дело {number}"
    found.schemes.sort(key=lambda s: -s.amount)
    return found


def find_merchants(df: pd.DataFrame) -> set[str]:
    """Магазины и сервисы: их крупные поступления чаще всего обычные покупки."""
    income = df.groupby("receiver_account").agg(
        senders=("sender_account", "nunique"), total=("amount", "sum"),
        days=("timestamp", lambda t: t.dt.date.nunique()))
    out = df.groupby("sender_account")["amount"].sum().reindex(income.index).fillna(0)
    mask = ((income.senders >= c.MERCHANT_MIN_SENDERS) & (income.days >= c.MERCHANT_MIN_DAYS)
            & (out <= c.MERCHANT_MAX_OUT_SHARE * income.total))
    return set(income.index[mask])


def amount_ratio(df: pd.DataFrame) -> pd.DataFrame:
    """Во сколько раз сумма выше обычной для счёта (сама операция в расчёт не входит)."""
    typical_all = df["amount"].median()
    rows = {}
    for _, group in df.groupby("sender_account"):
        for i, amount in group["amount"].items():
            others = group["amount"].drop(i)
            n = len(others)
            own = others.median() if n else 0.0
            typical = (n * own + c.HISTORY_PRIOR * typical_all) / (n + c.HISTORY_PRIOR)
            rows[i] = (amount / typical, typical, n)
    return pd.DataFrame.from_dict(rows, orient="index", columns=["ratio", "typical", "history"]).sort_index()


def detect_amount(df, ratio, found):
    first_pair = ~df.duplicated(["sender_account", "receiver_account"])
    scale = math.log(c.AMOUNT_RATIO_FULL / c.AMOUNT_RATIO_START)
    for i, row in df.iterrows():
        r = ratio.at[i, "ratio"]
        if r <= c.AMOUNT_RATIO_START:
            continue
        weight = c.W_AMOUNT * min(1.0, math.log(r / c.AMOUNT_RATIO_START) / scale)
        base = "для счёта" if ratio.at[i, "history"] >= c.HISTORY_PRIOR else "(у счёта мало истории)"
        reason = f"сумма {times(r)} выше обычной {base}, обычно около {money(ratio.at[i, 'typical'])}"
        if row.receiver_account in found.merchants:
            weight *= c.MERCHANT_DISCOUNT
            reason += "; получатель похож на магазин, поэтому риск снижен"
        found.add([row.transaction_id], "amount", weight, reason)
        if weight >= 0.35 and first_pair[i] and row.receiver_account not in found.merchants:
            found.add([row.transaction_id], "new_receiver", c.W_NEW_RECEIVER,
                      "новый получатель: раньше этому счёту не переводили")


def detect_bursts(df, found):
    """Серия быстрых переводов: ночью это риск, днём многим людям похоже на зарплату."""
    window = pd.Timedelta(minutes=c.BURST_MINUTES)
    for sender, group in df.groupby("sender_account"):
        if len(group) < c.BURST_MIN_TX:
            continue
        moments, picked = group["timestamp"], set()
        for start in moments:
            inside = group.index[(moments >= start) & (moments <= start + window)]
            if len(inside) >= c.BURST_MIN_TX:
                picked.update(inside)
        for _, part in _sessions(group.loc[sorted(picked)], window):
            receivers = part["receiver_account"].nunique()
            start, span = part["timestamp"].iloc[0], part["timestamp"].iloc[-1] - part["timestamp"].iloc[0]
            ids = part["transaction_id"].tolist()
            if start.hour in c.NIGHT_HOURS:
                found.add(ids, "night_burst", c.W_NIGHT_BURST,
                          f"серия из {len(part)} переводов ночью за {duration(span)}, начало в {start:%H:%M}")
                roles = {sender: "возможный пострадавший"}
                roles |= {r: "получатель ночной серии" for r in part["receiver_account"]}
                found.schemes.append(Scheme("Ночная серия", ids, roles, part["amount"].sum(),
                    f"{len(part)} переводов {receivers} получателям за {duration(span)}"))
            elif receivers >= c.PAYROLL_MIN_RECEIVERS:
                found.add(ids, "payroll", 0.0,
                          f"днём сразу {receivers} получателям: похоже на выплату зарплаты")
            else:
                found.add(ids, "day_burst", c.W_DAY_BURST,
                          f"{len(part)} переводов подряд за {duration(span)}")


def _sessions(group, gap):
    if group.empty:
        return []
    return group.groupby((group["timestamp"].diff() > gap).cumsum())


def detect_structuring(df, found):
    """Несколько переводов одному получателю чуть ниже круглого порога."""
    window = pd.Timedelta(hours=c.STRUCT_HOURS)
    for limit in c.ROUND_LIMITS:
        near = df[(df["amount"] < limit) & (df["amount"] >= limit * (1 - c.LIMIT_GAP))]
        for (sender, receiver), group in near.groupby(["sender_account", "receiver_account"]):
            for _, part in _sessions(group, window):
                if len(part) < c.STRUCT_MIN_TX:
                    continue
                ids, total = part["transaction_id"].tolist(), part["amount"].sum()
                found.add(ids, "structuring", c.W_STRUCTURING,
                          f"{len(part)} переводов одному получателю чуть ниже {money(limit)}, всего {money(total)}")
                found.schemes.append(Scheme("Дробление суммы", ids,
                    {sender: "дробит суммы", receiver: "получатель частей"}, total,
                    f"{len(part)} переводов чуть ниже {money(limit)}"))


def detect_flows(df, found):
    """Связывает «деньги пришли» и «почти столько же ушло», затем ищет цепочки и круги."""
    floor = c.MIN_FLOW_MEDIANS * df["amount"].median()
    window, (low, high) = pd.Timedelta(hours=c.TRANSIT_HOURS), c.TRANSIT_SHARE
    outgoing = dict(tuple(df.groupby("sender_account")))
    incoming = dict(tuple(df.groupby("receiver_account")))
    links = nx.DiGraph()
    for account in outgoing.keys() & incoming.keys():
        ins, outs = incoming[account], outgoing[account]
        for i, tx in ins[ins["amount"] >= floor].iterrows():       # один вход, один или несколько выходов
            after = outs[(outs["timestamp"] > tx.timestamp) & (outs["timestamp"] <= tx.timestamp + window)]
            if low <= after["amount"].sum() / tx.amount <= high:
                links.add_edges_from((i, j) for j in after.index[after["amount"] >= 0.1 * tx.amount])
        for j, tx in outs[outs["amount"] >= floor].iterrows():     # несколько входов, один выход
            before = ins[(ins["timestamp"] < tx.timestamp) & (ins["timestamp"] >= tx.timestamp - window)]
            if len(before) > 1 and low <= tx.amount / before["amount"].sum() <= high:
                links.add_edges_from((i, j) for i in before.index[before["amount"] >= 0.1 * tx.amount])
    for nodes in nx.weakly_connected_components(links):
        _describe_flow(df, links.subgraph(nodes), found)


def _describe_flow(df, flow, found):
    part = df.loc[sorted(flow.nodes, key=lambda i: df.at[i, "timestamp"])]
    ids = part["transaction_id"].tolist()
    hops = len(nx.dag_longest_path(flow, weight=None, default_weight=1))
    span = part["timestamp"].iloc[-1] - part["timestamp"].iloc[0]
    starts = [n for n in flow if flow.in_degree(n) == 0]
    ends = [n for n in flow if flow.out_degree(n) == 0]
    source = set(df.loc[starts, "sender_account"])
    final = set(df.loc[ends, "receiver_account"])
    middle = (set(part["sender_account"]) | set(part["receiver_account"])) - source - final
    start_sum = df.loc[starts, "amount"].sum()
    is_cycle = any(df.at[s, "sender_account"] == df.at[e, "receiver_account"]
                   for s in starts for e in ends if nx.has_path(flow, s, e))
    split_merge = (any(flow.out_degree(n) > 1 for n in flow)
                   and df.loc[ends, "receiver_account"].duplicated().any())

    if is_cycle and hops >= 3:
        kind, code, weight = "Деньги по кругу", "cycle", c.W_CYCLE
        text = f"деньги прошли по кругу и вернулись на {', '.join(sorted(source & final))} за {duration(span)}"
        roles = {a: "участник круга" for a in source | middle | final}
    elif split_merge:
        kind, code, weight = "Разделили и собрали", "split_merge", c.W_SPLIT_MERGE
        text = f"сумму разделили между несколькими счетами и за {duration(span)} снова собрали на {', '.join(sorted(final))}"
        roles = None
    elif hops >= 3:
        kind, code, weight = "Цепочка посредников", "chain", c.W_CHAIN
        text = f"часть цепочки из {hops} переводов за {duration(span)}: почти вся сумма сразу уходит дальше"
        roles = None
    else:
        to_shop = bool(final & found.merchants)
        weight = c.W_TRANSIT_TO_MERCHANT if to_shop else c.W_SHORT_TRANSIT
        found.add(ids, "transit", weight, f"деньги пришли и почти полностью ушли дальше за {duration(span)}")
        return
    if roles is None:
        roles = {a: "источник денег" for a in source} | {a: "конечный получатель" for a in final}
        roles |= {a: "посредник" for a in middle}
    found.add(ids, code, weight, text)
    found.schemes.append(Scheme(kind, ids, roles, start_sum,
                                f"переводов: {len(part)}, промежуточных счетов: {len(middle)}, время: {duration(span)}"))
    for node in flow:
        for prev in flow.predecessors(node):
            wait = df.at[node, "timestamp"] - df.at[prev, "timestamp"]
            found.add([df.at[node, "transaction_id"]], "fast_forward", 0.20,
                      f"счёт получил деньги и отправил их дальше через {duration(wait)}")
            break


def detect_collectors(df, found):
    """Много разных людей переводят на один счёт, затем он выводит почти всё."""
    collect, cashout = pd.Timedelta(hours=c.FANIN_HOURS), pd.Timedelta(hours=c.FANIN_OUT_HOURS)
    outgoing = dict(tuple(df.groupby("sender_account")))
    for account, ins in df.groupby("receiver_account"):
        if (account in found.merchants or account not in outgoing
                or ins["sender_account"].nunique() < c.FANIN_MIN_SENDERS):
            continue
        best = None
        for _, out in outgoing[account].iterrows():
            before = ins[(ins["timestamp"] < out.timestamp) & (ins["timestamp"] >= out.timestamp - collect)]
            if before.empty or before["sender_account"].nunique() < c.FANIN_MIN_SENDERS:
                continue
            outs = outgoing[account]
            outs = outs[(outs["timestamp"] >= out.timestamp) & (outs["timestamp"] <= out.timestamp + cashout)]
            share = outs["amount"].sum() / before["amount"].sum()
            if c.FANIN_OUT_SHARE <= share <= c.TRANSIT_SHARE[1] and (best is None or len(before) > len(best[0])):
                best = (before, outs, share)
        if best is None:
            continue
        before, outs, share = best
        senders, total = before["sender_account"].nunique(), before["amount"].sum()
        found.add(before["transaction_id"], "collector", c.W_FANIN,
                  f"{account} за двое суток получил деньги от {senders} разных людей и вывел {share:.0%}")
        found.add(outs["transaction_id"], "collector", c.W_FANIN,
                  f"вывод {share:.0%} денег, собранных от {senders} разных людей")
        roles = {s: "отправитель сборщику" for s in before["sender_account"]}
        roles |= {r: "конечный получатель" for r in outs["receiver_account"]} | {account: "сборщик"}
        found.schemes.append(Scheme("Сборщик денег", [*before["transaction_id"], *outs["transaction_id"]],
                                    roles, total, f"{senders} отправителей, выведено {share:.0%}"))


def _distance_km(a, b):
    (lat1, lon1), (lat2, lon2) = ([math.radians(x) for x in c.CITY_COORDS[k]] for k in (a, b))
    h = math.sin((lat2 - lat1) / 2) ** 2 + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    return 12742 * math.asin(math.sqrt(h))


def _min_travel_hours(km):
    return km / 120 if km <= 300 else km / 800 + 1.0      # машина или самолёт плюс час на аэропорт


def detect_travel(df, ratio, found):
    """Две операции счёта в разных городах быстрее, чем туда можно доехать."""
    for _, group in df.groupby("sender_account"):
        usual = group["city"].mode().iloc[0]
        rows = list(group.itertuples())
        for prev, cur in zip(rows, rows[1:]):
            if prev.city == cur.city or not {prev.city, cur.city} <= c.CITY_COORDS.keys():
                continue
            km, gap = _distance_km(prev.city, cur.city), cur.timestamp - prev.timestamp
            if gap.total_seconds() / 3600 >= _min_travel_hours(km):
                continue
            tx, other = (cur, prev) if cur.city != usual else (prev, cur)
            found.add([tx.transaction_id], "travel", c.W_TRAVEL,
                      f"{'за' if tx is cur else 'через'} {duration(gap)} {'до этого' if tx is cur else 'после этого'} "
                      f"со счёта платили в другом городе ({other.city}, {km:.0f} км): так быстро не доехать")
            r = ratio.at[tx.Index, "ratio"]
            if r >= c.TRAVEL_AMOUNT_RATIO:
                found.add([tx.transaction_id], "travel_amount", c.W_TRAVEL_AMOUNT,
                          f"при этом сумма {times(r)} выше обычной для счёта")


def detect_context(df, found):
    """Слабые признаки: сами по себе высокий риск не дают."""
    floor = c.MIN_FLOW_MEDIANS * df["amount"].median()
    for row in df.itertuples():
        if row.timestamp.hour in c.NIGHT_HOURS:
            found.add([row.transaction_id], "night", c.W_NIGHT, f"операция ночью, в {row.timestamp:%H:%M}")
        if row.sender_account_age_days <= c.NEW_ACCOUNT_DAYS and row.amount >= floor:
            found.add([row.transaction_id], "new_account", c.W_NEW_ACCOUNT,
                      f"счёту отправителя всего {row.sender_account_age_days:.0f} дн., а сумма крупная")
