"""Граф связей на NetworkX: счета — узлы, переводы — стрелки."""
import networkx as nx

from .scoring import HIGH, MEDIUM, level
from .words import plural

NEAR, FAR, ALL = 6, 5, 16  # сколько соседей показываем по отдельности: рядом, на втором шаге, по кнопке «все»


def build(result):
    graph = nx.DiGraph()
    for t in result["transactions"]:
        if not graph.has_edge(t["from"], t["to"]):
            graph.add_edge(t["from"], t["to"], tx=[], amount=0, risk=0)
        edge = graph[t["from"]][t["to"]]
        edge["tx"].append(t["id"])
        edge["amount"] += t["amount"]
        edge["risk"] = max(edge["risk"], t["score"])
    return graph


def neighborhood(graph, accounts, center, hops, everyone=False):
    """Картинка связей счёта на 1–2 шага, понятная без подготовки.

    Рискованные соседи показаны по отдельности, обычные собраны в одну строку.
    Колонка меньше нуля: деньги пришли, больше нуля: ушли."""
    nodes, links, hidden = [{"key": "0", "id": center, "column": 0}], [], 0

    def connect(side, near, far, edges):
        """near ближе к центру, far дальше от него."""
        links.append({"from": far if side < 0 else near, "to": near if side < 0 else far,
                      "amount": sum(e["amount"] for e in edges), "tx": [i for e in edges for i in e["tx"]],
                      "hot": any(e["risk"] >= MEDIUM for e in edges)})

    for side in (-1, 1):
        def around(account):
            edges = graph.in_edges(account, data=True) if side < 0 else graph.out_edges(account, data=True)
            found = [(a if side < 0 else b, edge) for a, b, edge in edges if a != b]
            return sorted(found, key=lambda x: (-x[1]["risk"], -accounts[x[0]]["score"], -x[1]["amount"], x[0]))

        first = around(center)
        risky = [x for x in first if x[1]["risk"] >= MEDIUM or accounts[x[0]]["score"] >= MEDIUM]
        shown = first[:ALL] if everyone else risky[:NEAR]
        for other, edge in shown:
            nodes.append({"key": f"{side}:{other}", "id": other, "column": side})
            connect(side, "0", f"{side}:{other}", [edge])
        rest = first[ALL:] if everyone else [x for x in first if x not in shown]
        for kind in ("account", "shop"):
            pack = [(other, edge) for other, edge in rest if accounts[other]["shop"] == (kind == "shop")]
            if pack:
                nodes.append({"key": f"{side}:{kind}", "id": None, "kind": kind, "column": side, "count": len(pack),
                              "risky": sum(accounts[other]["score"] >= MEDIUM for other, _ in pack)})
                connect(side, "0", f"{side}:{kind}", [edge for _, edge in pack])
        if hops < 2:
            continue
        # На втором шаге идём только по подозрительным переводам, остальные счета лишь считаем
        seen, others = {}, set()
        for near, _ in shown:
            for other, edge in around(near):
                key = f"{2 * side}:{other}"
                if edge["risk"] < MEDIUM or (key not in seen and len(seen) == FAR):
                    others.add(other)
                    continue
                if key not in seen:
                    seen[key] = other
                    nodes.append({"key": key, "id": other, "column": 2 * side})
                connect(side, f"{side}:{near}", key, [edge])
        hidden += len(others - set(seen.values()) - {center})
    return {"center": center, "nodes": nodes, "links": links, "hidden": hidden}


def groups(result):
    """Поиск сообществ: счета, связанные рискованными операциями, попадают в одну группу.

    Общий магазин счета не связывает: в нём платят все. Показываем только группы,
    где сошлись хотя бы два случая."""
    shops = {a for a, info in result["accounts"].items() if info["shop"]}
    risky = nx.Graph()
    amounts = {}
    for t in result["transactions"]:
        if t["score"] >= HIGH:
            risky.add_edges_from([(t["from"], t["to"])] if t["to"] not in shops else [(t["from"], t["from"])])
            amounts[t["id"]] = t["amount"]
    cases = [(c, set(c["accounts"]) - shops) for c in result["cases"] if c["level"] == "high"]
    found = []
    for members in nx.connected_components(risky):
        inside = [c for c, accounts in cases if accounts and accounts <= members]
        if len(inside) < 2:
            continue
        shared = {}
        for case in inside:
            for account in set(case["accounts"]) - shops:
                shared[account] = shared.get(account, 0) + 1
        links = sorted((a for a, count in shared.items() if count > 1), key=lambda a: (-shared[a], a))
        tx = sorted({i for c in inside for i in c["tx"]})
        score = max(c["score"] for c in inside)
        found.append({
            "id": f"group-{links[0]}", "title": f"{plural(len(inside), 'случай', 'случая', 'случаев')} вокруг {links[0]}", "score": score, "level": level(score),
            "accounts": sorted(members), "cases": [c["id"] for c in inside], "links": links, "tx": tx,
            "amount": sum(amounts.get(i, 0) for i in tx),
        })
    return sorted(found, key=lambda g: (-len(g["cases"]), -g["amount"]))
