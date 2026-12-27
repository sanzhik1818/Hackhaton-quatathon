"""Точность на новых синтетических данных, где ответы известны: python evaluate.py"""
from trace_lite.scoring import analyze
from trace_lite.synthetic import generate

if __name__ == "__main__":
    tp = fp = fn = 0
    for seed in range(1, 11):
        df, truth = generate(seed)
        tx = analyze(df).transactions
        flagged = set(tx.loc[tx["risk_score"] >= 70, "transaction_id"])
        a, b, m = len(flagged & truth), len(flagged - truth), len(truth - flagged)
        tp, fp, fn = tp + a, fp + b, fn + m
        print(f"набор {seed:2}: найдено {a}/{len(truth)}, ложных тревог {b}")
    print(f"Итого: precision {tp / (tp + fp):.1%}, recall {tp / (tp + fn):.1%}")
    print("Это наши синтетические данные. Точность на разметке жюри может отличаться.")
