"""Создаёт results.csv теми же функциями, что и интерфейс: python make_results.py"""
import sys
from pathlib import Path

from trace_lite.loader import load_csv
from trace_lite.scoring import analyze

ROOT = Path(__file__).parent

if __name__ == "__main__":
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "transactions.csv"
    tx = analyze(load_csv(source.read_bytes()).data).transactions
    out = tx[["transaction_id", "risk_score"]].sort_values("transaction_id")
    out.to_csv(ROOT / "results.csv", index=False, lineterminator="\n")
    print(f"results.csv: операций {len(out)}, с оценкой 70 и выше: {(out.risk_score >= 70).sum()}")
