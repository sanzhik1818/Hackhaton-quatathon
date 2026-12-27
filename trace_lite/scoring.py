"""Складывает сигналы в оценку от 0 до 100 для операций и счетов."""
from __future__ import annotations

from dataclasses import dataclass

import pandas as pd

from . import config as c
from .detectors import Findings, Scheme, run_all

NO_RISK = "заметных признаков риска нет"


@dataclass
class Analysis:
    transactions: pd.DataFrame
    accounts: pd.DataFrame
    schemes: list[Scheme]
    merchants: set[str]


def level(score: float) -> str:
    return "высокий" if score >= c.HIGH_FROM else "средний" if score >= c.MEDIUM_FROM else "низкий"


def combine(weights) -> int:
    """Каждый признак закрывает долю оставшегося сомнения: 0,5 и 0,5 дают 75, а не 100."""
    doubt = 1.0
    for w in weights:
        doubt *= 1 - w
    return round(100 * (1 - doubt))


def analyze(df: pd.DataFrame) -> Analysis:
    found = run_all(df)
    tx = _score_transactions(df, found)
    return Analysis(tx, _score_accounts(tx, found), found.schemes, found.merchants)


def _score_transactions(df, found: Findings) -> pd.DataFrame:
    by_tx: dict[str, dict] = {}
    for s in found.signals:                               # один код учитываем один раз, самый сильный
        best = by_tx.setdefault(s.tx_id, {})
        if s.code not in best or s.weight > best[s.code].weight:
            best[s.code] = s
    for best in by_tx.values():                           # сумму не считаем дважды
        if "travel_amount" in best and "amount" in best:
            del best[min("travel_amount", "amount", key=lambda k: best[k].weight)]
    scores, reasons, codes = [], [], []
    for tx_id in df["transaction_id"]:
        signals = sorted(by_tx.get(tx_id, {}).values(), key=lambda s: -s.weight)
        score = combine(s.weight for s in signals)
        if {s.code for s in signals if s.weight > 0} <= c.CONTEXT_ONLY:
            score = min(score, c.HIGH_FROM - 1)
        scores.append(score)
        reasons.append([s.reason for s in signals[:3]] or [NO_RISK])
        codes.append([s.code for s in signals])
    out = df.assign(risk_score=scores, reasons=reasons, codes=codes)
    out["level"] = out["risk_score"].map(level)
    case_of = {t: s.id for s in reversed(found.schemes) for t in s.tx_ids}
    out["scheme"] = [case_of.get(t, "") for t in out["transaction_id"]]
    return out


def _score_accounts(tx, found: Findings) -> pd.DataFrame:
    roles: dict[str, list[tuple[float, str, str]]] = {}
    for scheme in found.schemes:
        for account, role in scheme.roles.items():
            if account not in found.merchants:
                roles.setdefault(account, []).append(
                    (c.ROLE_WEIGHTS[role], role, f"{role}: {scheme.kind.lower()}, {scheme.note} ({scheme.id})"))
    solo = tx[(tx["risk_score"] >= c.HIGH_FROM) & (tx["scheme"] == "")]
    for row in solo.itertuples():                         # отдельные аномалии вне схем
        roles.setdefault(row.sender_account, []).append(
            (c.ROLE_WEIGHTS["возможный пострадавший"], "возможный пострадавший", f"{row.transaction_id}: {row.reasons[0]}"))
        if row.receiver_account not in found.merchants:
            roles.setdefault(row.receiver_account, []).append(
                (c.ROLE_WEIGHTS["получатель необычной суммы"], "получатель необычной суммы",
                 f"получил {row.transaction_id}, необычную для отправителя сумму"))

    out_sum, in_sum = tx.groupby("sender_account")["amount"].sum(), tx.groupby("receiver_account")["amount"].sum()
    count = pd.concat([tx["sender_account"], tx["receiver_account"]]).value_counts()
    rows = []
    for account in sorted(count.index):
        items = sorted(roles.get(account, []), reverse=True)
        score = combine(w for w, *_ in items) if items else 5
        if items and {role for _, role, _ in items} <= c.PASSIVE_ROLES:
            score = min(score, c.HIGH_FROM - 1)
        role = items[0][1] if items else "магазин или сервис" if account in found.merchants else "обычный счёт"
        why = [text for *_, text in items[:3]] or [
            "много разных покупателей, деньги дальше не пересылает" if account in found.merchants else NO_RISK]
        rows.append((account, score, level(score), role, int(count[account]),
                     in_sum.get(account, 0.0), out_sum.get(account, 0.0), why))
    return (pd.DataFrame(rows, columns=["account", "risk_score", "level", "role", "tx_count",
                                        "received", "sent", "reasons"])
            .sort_values(["risk_score", "received"], ascending=False).reset_index(drop=True))
