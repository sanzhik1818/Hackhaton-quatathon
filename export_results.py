"""Создаёт results.csv тем же кодом, который считает оценки в интерфейсе."""
import sys
from pathlib import Path

from trace_lite.loader import load_csv
from trace_lite.scoring import HIGH, analyze

ROOT = Path(__file__).parent


def results_csv(result):
    lines = sorted(f"{t['id']},{t['score']}" for t in result["transactions"])
    return "transaction_id,risk_score\n" + "\n".join(lines) + "\n"


if __name__ == "__main__":
    source = Path(sys.argv[1]) if len(sys.argv) > 1 else ROOT / "data" / "transactions.csv"
    result = analyze(load_csv(source.read_bytes()).transactions)
    (ROOT / "results.csv").write_text(results_csv(result), encoding="utf-8", newline="\n")
    high = sum(t["score"] >= HIGH for t in result["transactions"])
    print(f"results.csv: {len(result['transactions'])} операций, из них с оценкой {HIGH}+: {high}")
