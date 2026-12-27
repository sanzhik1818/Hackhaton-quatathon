import csv
from pathlib import Path

import pytest
from streamlit.testing.v1 import AppTest

from trace_lite.config import CONTEXT_ONLY, REQUIRED_COLUMNS
from trace_lite.graph import account_figure, scheme_figure
from trace_lite.loader import CsvError, load_csv
from trace_lite.scoring import NO_RISK, analyze
from trace_lite.synthetic import generate

ROOT = Path(__file__).parent.parent
HEAD = ",".join(REQUIRED_COLUMNS)
ROW = "T1,2026-11-01 10:00:00,A,B,5000,card,Актобе,100"


@pytest.fixture(scope="module")
def demo():
    return analyze(load_csv((ROOT / "data/transactions.csv").read_bytes()).data)


@pytest.mark.parametrize("raw, text", [
    (b"", "пустой"), (b"a,b\n1,2\n", "Не хватает колонок"),
    (f"{HEAD}\nT1,когда-то,A,B,много,card,X,1\n".encode(), "Ни одна"),
])
def test_bad_file_gives_clear_error(raw, text):
    with pytest.raises(CsvError, match=text):
        load_csv(raw)


def test_bad_rows_are_skipped_and_reported():
    raw = f"{HEAD}\n{ROW}\n{ROW}\nT2,2026-11-01,A,B,-5,card,Актобе,1\n".encode()
    result = load_csv(raw)
    assert len(result.data) == 1 and len(result.warnings) == 2


def test_excel_style_file_is_read():
    raw = f"{HEAD}\n{ROW}\n".replace(",", ";").encode("cp1251")
    result = load_csv(raw).data
    assert result.loc[0, "city"] == "Актобе"
    assert len(analyze(result).transactions) == 1


def test_scores_have_reasons_and_levels(demo):
    tx = demo.transactions
    assert len(tx) == 1000 and tx["risk_score"].between(0, 100).all()
    assert tx["reasons"].map(len).between(1, 3).all()
    high = tx[tx["risk_score"] >= 70]
    assert not high["reasons"].map(lambda r: NO_RISK in r).any()
    assert not high["codes"].map(lambda c: set(c) <= CONTEXT_ONLY).any()


def test_salary_is_not_high_risk(demo):
    tx = demo.transactions
    salary = tx[tx["codes"].map(lambda c: "payroll" in c)]
    assert len(salary) == 48 and (salary["risk_score"] < 40).all()


def test_all_scheme_kinds_found(demo):
    assert {s.kind for s in demo.schemes} == {"Цепочка посредников", "Деньги по кругу", "Разделили и собрали",
                                              "Сборщик денег", "Дробление суммы", "Ночная серия"}


def test_every_graph_can_be_drawn(demo):
    for scheme in demo.schemes:
        assert scheme_figure(demo, scheme).data
    for account in demo.accounts["account"]:
        assert account_figure(demo, account, 2, False)[0].data


def test_results_file_matches_interface(demo):
    with open(ROOT / "results.csv", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    assert list(rows[0]) == ["transaction_id", "risk_score"]
    assert {r["transaction_id"]: int(r["risk_score"]) for r in rows} == dict(
        zip(demo.transactions["transaction_id"], demo.transactions["risk_score"]))


def test_quality_on_new_data():
    df, truth = generate(seed=101)
    tx = analyze(df).transactions
    flagged = set(tx.loc[tx["risk_score"] >= 70, "transaction_id"])
    assert len(flagged & truth) / len(truth) > 0.9 and len(flagged - truth) <= 3


@pytest.mark.parametrize("page", ["Данные", "Риски", "Граф"])
def test_pages_open_without_errors(page):
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60)
    app.session_state["page"] = page
    app.run()
    assert not app.exception


def test_bad_upload_shows_message_and_app_survives():
    app = AppTest.from_file(str(ROOT / "app.py"), default_timeout=60).run()
    app.file_uploader[0].upload("bad.csv", b"a,b\n1,2\n", "text/csv").run()
    assert not app.exception and "Не хватает колонок" in app.error[0].value
