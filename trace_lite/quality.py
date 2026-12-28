"""Качество правил, если в файле есть правильные ответы (колонка is_suspicious)."""
from .scoring import HIGH


def measure(result, labels):
    """Precision: какая доля тревог верна. Recall: какую долю подозрительных операций нашли."""
    flagged = {t["id"] for t in result["transactions"] if t["score"] >= HIGH}
    bad = {tx_id for tx_id, suspicious in labels.items() if suspicious}
    hits = flagged & bad
    return {
        "flagged": len(flagged), "bad": len(bad), "hits": len(hits),
        "precision": len(hits) / len(flagged) if flagged else None,
        "recall": len(hits) / len(bad) if bad else None,
        "false_alarms": sorted(flagged - bad), "misses": sorted(bad - flagged),
    }
