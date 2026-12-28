"""Файлы, адреса сервера, отчёты и справка."""
import csv
import io
import json
import re
import socket
import urllib.error
from pathlib import Path

import pytest

import app as server
from tests.helpers import make_csv, send, tx
from tests.synthetic import HEAD
from trace_lite import assistant
from trace_lite.guide import GUIDE
from trace_lite.loader import load_csv
from trace_lite.rules import SCHEMES

ROOT = Path(__file__).parent.parent
GOOD = "T1,2026-11-14 03:12:45,A,B,49900,card,Актобе,12"


# ---------- Чтение файлов ----------

@pytest.mark.parametrize("raw", [
    f"{HEAD}\n{GOOD}".encode(),
    f"{HEAD}\n{GOOD}\n\n\n".encode("utf-8-sig"),
    f"{HEAD}\r\n{GOOD}\r\n".encode("cp1251"),
    f"{HEAD}\n{GOOD}".encode("utf-16"),
    f"{HEAD}\n{GOOD}".replace(",", ";").encode(),
    f"{HEAD}\n{GOOD}".replace(",", "\t").encode(),
    f"{HEAD.upper()}\n{GOOD}".encode(),
    f"{HEAD},note\n{GOOD},привет".encode(),
    f"{HEAD}\n{GOOD}".replace("2026-11-14 03:12:45", "2026-11-14T03:12:45").encode(),
    f"{HEAD}\n{GOOD}".replace("2026-11-14 03:12:45", "14.11.2026 3:12:45").encode(),
    f"{HEAD}\n{GOOD}".replace("49900", '"49 900,00"').encode(),
    f"{HEAD}\n{GOOD}".replace("49900", '"49,900.00"').encode(),
])
def test_files_from_excel(raw):
    (t,), labels, skipped = load_csv(raw)
    assert (t.id, str(t.time), t.amount, t.city, t.age, labels) == ("T1", "2026-11-14 03:12:45", 49900, "Актобе", 12, None)
    assert not skipped


BROKEN = {
    "Неверная дата (нужен вид 2026-11-14 03:12:45)": GOOD.replace("2026-11-14", "2026-99-99"),
    "Неверная сумма (нужно число больше нуля)": GOOD.replace("49900", "много"),
    "Пустые значения": GOOD.replace("Актобе", ""),
    "Другое число полей (нужно 8)": GOOD + ",лишнее",
    "Повторяется transaction_id": GOOD,
}


def test_rows_with_mistakes_are_skipped_and_named(client):
    rows = [GOOD.replace("T1", f"G{i}") for i in range(8)] + [GOOD]
    rows += [row if why.startswith("Повт") else row.replace("T1", f"B{i}") for i, (why, row) in enumerate(BROKEN.items())]
    answer = send(client, "\n".join([HEAD, *rows]).encode())
    assert answer.status_code == 200 and len(answer.json["transactions"]) == 9
    assert [(p["why"], p["count"], p["lines"]) for p in answer.json["skipped"]] == [(why, 1, str(11 + i)) for i, why in enumerate(BROKEN)]
    assert client.get("/api/files/demo").json["skipped"] == []


@pytest.mark.parametrize("raw, message", [
    (b"", "пустой"),
    (b" \n \n", "пустой"),
    (HEAD.encode(), "нет транзакций"),
    (b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR", "не похоже на CSV"),
    (b"\xff\xfe\x00", "не похоже на CSV"),
    (b"a,b\n1,2", "transaction_id"),
    ("\n".join([HEAD, GOOD, *[GOOD.replace("T1", f"T{i}").replace("2026-11-14", "2026-99-99") for i in (2, 3)]]).encode(), "слишком много ошибок. Неверная дата (нужен вид 2026-11-14 03:12:45), строки: 3, 4"),
    (f"{HEAD}\n{GOOD.replace('49900', 'много')}".encode(), "сумма (нужно число больше нуля), строки: 2"),
    (f"{HEAD}\n{GOOD.replace('49900', '-5')}".encode(), "сумма"),
    (f"{HEAD}\n{GOOD.replace('49900', '1e999')}".encode(), "сумма"),
    (f"{HEAD}\n{GOOD.replace('Актобе', '')}".encode(), "Пустые значения, строки: 2"),
    (f"{HEAD}\n{GOOD},лишнее".encode(), "Другое число полей (нужно 8), строки: 2"),
    ("\n".join([HEAD, *[GOOD.replace("T1", f"T{i}") for i in range(50_001)]]).encode(), "больше 50 000"),
])
def test_bad_files_give_clear_errors(client, raw, message):
    answer = send(client, raw)
    assert answer.status_code == 400 and message in answer.json["error"]
    assert len(client.get("/api/files/demo").json["transactions"]) == 1000


def test_unexpected_failure_is_reported(client, monkeypatch):
    monkeypatch.setattr(server, "analyze", lambda _: 1 / 0)
    answer = send(client, f"{HEAD}\n{GOOD}".encode())
    assert answer.status_code == 500 and "Внутренняя ошибка" in answer.json["error"]
    assert client.post("/api/files").status_code == 400
    assert client.get("/нет").status_code == 404


# ---------- Каждый файл живёт отдельно ----------

def test_files_do_not_mix(client):
    first = send(client, make_csv([tx(12, "A", "B", 100)]), "one.csv").json
    second = send(client, make_csv([tx(12, "C", "D", 200)]), "two.csv").json
    assert first["id"] != second["id"]
    assert "A" in client.get(f"/api/files/{first['id']}").json["accounts"]
    assert client.get(f"/api/files/{first['id']}/graph?account=C").status_code == 404
    assert "сервер не помнит" in client.get("/api/files/unknown").json["error"].lower()
    for i in range(server.KEEP_FILES + 3):
        send(client, make_csv([tx(12, "A", "B", 1000 + i)]))
    assert len(server.files) == server.KEEP_FILES
    client.get("/api/files/demo")
    send(client, make_csv([tx(12, "A", "B", 5000)]))
    assert "demo" in server.files and len(server.files) == server.KEEP_FILES + 1  # демо-файл остаётся всегда


def test_results_file_matches_interface(client):
    api = {t["id"]: t["score"] for t in client.get("/api/files/demo").json["transactions"]}
    text = (ROOT / "results.csv").read_text(encoding="utf-8")
    assert text.splitlines()[0] == "transaction_id,risk_score"
    assert {r["transaction_id"]: int(r["risk_score"]) for r in csv.DictReader(io.StringIO(text))} == api and len(api) == 1000
    assert client.get("/api/files/demo/results.csv").get_data(as_text=True) == text


# ---------- Граф, группы, отчёт, метрики ----------

def test_graph_and_groups(client):
    data = client.get("/api/files/demo").json
    chain = next(c for c in data["cases"] if c["rule"] == "chain")
    near = client.get(f"/api/files/demo/graph?account={chain['path'][1]}&hops=1").json
    far = client.get(f"/api/files/demo/graph?account={chain['path'][1]}&hops=2").json
    assert {chain["path"][0], chain["path"][2]} <= {n["id"] for n in near["nodes"]}
    assert len(far["nodes"]) > len(near["nodes"]) and chain["path"][3] in {n["id"] for n in far["nodes"]}
    schemes = {c["id"]: c for c in data["cases"]}
    assert data["groups"]
    for group in data["groups"]:
        assert len(group["cases"]) >= 2 and group["links"]
        for account in group["links"]:
            assert not data["accounts"][account]["shop"]
            assert sum(account in schemes[c]["accounts"] for c in group["cases"]) >= 2


@pytest.mark.parametrize("name", ["demo", "labeled"])
def test_neighbours_fit_on_one_picture(client, name):
    data = client.get(f"/api/files/{name}").json
    for account, info in data["accounts"].items():
        for query in ("hops=1", "hops=2", "hops=1&all=1"):
            picture = client.get(f"/api/files/{name}/graph?account={account}&{query}").json
            assert len(picture["nodes"]) <= (40 if "all" in query else 30)
            keys = {n["key"] for n in picture["nodes"]}
            assert len(keys) == len(picture["nodes"]) and all({x["from"], x["to"]} <= keys for x in picture["links"])
            if query == "hops=1":  # ни одна операция счёта не потерялась
                assert sum(x["amount"] for x in picture["links"]) == pytest.approx(info["sent"] + info["received"])


def test_report_keeps_the_decision(client):
    case = client.get("/api/files/demo").json["cases"][0]
    url = f"/api/files/demo/report.csv?case={case['id']}"
    text = client.post(url, data={"status": "На проверке", "note": "=1+1 позвонить"}).data.decode("utf-8-sig")
    assert text.splitlines()[-2:] == ["Решение аналитика;На проверке", "Заметка;'=1+1 позвонить"]
    assert client.post(url, data={"status": "", "note": ""}).data == client.get(url).data


def test_report_opens_in_excel(client):
    data = client.get("/api/files/demo").json
    case = data["cases"][0]
    for query, count in ((f"case={case['id']}", len(case["tx"])), ("account=ACC0126", 12), (f"case={data['groups'][0]['id']}", len(data["groups"][0]["tx"]))):
        raw = client.get(f"/api/files/demo/report.csv?{query}").data
        rows = list(csv.reader(io.StringIO(raw.decode("utf-8-sig")), delimiter=";"))
        assert raw.startswith(b"\xef\xbb\xbf") and len(rows) == count + 1 and len(set(map(len, rows))) == 1
    assert client.get("/api/files/demo/report.csv?case=нет").status_code == 404
    danger = send(client, make_csv([tx(12, "=1+1", "B", 100)])).json["id"]
    assert "'=1+1" in client.get(f"/api/files/{danger}/report.csv?account=B").get_data(as_text=True)


def test_quality_matches_manual_count(client):
    data = client.get("/api/files/labeled").json
    with open(ROOT / "data" / "labeled_example.csv", encoding="utf-8") as file:
        bad = {r["transaction_id"] for r in csv.DictReader(file) if r["is_suspicious"] == "1"}
    flagged = {t["id"] for t in data["transactions"] if t["score"] >= 70}
    assert data["quality"]["precision"] == pytest.approx(len(bad & flagged) / len(flagged))
    assert data["quality"]["recall"] == pytest.approx(len(bad & flagged) / len(bad))
    assert set(data["quality"]["false_alarms"]) == flagged - bad and set(data["quality"]["misses"]) == bad - flagged
    assert client.get("/api/files/demo").json["quality"] is None


# ---------- Справка ----------

def test_explain_with_and_without_gemini(client, monkeypatch):
    chain = next(c for c in client.get("/api/files/demo").json["cases"] if c["rule"] == "chain")
    url, sent = f"/api/files/demo/explain?account={chain['path'][1]}", {}
    plain = client.post(url).json
    assert plain["source"] == "готовый шаблон" and chain["tx"][0] in plain["text"] and not plain["note"]
    assert "проверять не нужно" in client.post("/api/files/demo/explain?account=ACC0033").json["text"]
    first = client.post(f"/api/files/demo/explain?account={chain['path'][0]}").json["text"]
    assert "возможно, пострадавший" in first and "пострадавший" not in plain["text"]

    def reply(text):
        def urlopen(request, timeout):
            sent.update(json.loads(request.data), key=request.headers["X-goog-api-key"])
            return io.BytesIO(json.dumps({"steps": [{"type": "thought"}, {"type": "model_output", "content": [{"type": "text", "text": text}]}]}).encode())
        monkeypatch.setattr(assistant.urllib.request, "urlopen", urlopen)

    monkeypatch.setenv("GEMINI_API_KEY", "test")
    reply(f"Посмотрите {chain['tx'][0]}: деньги быстро ушли дальше.")
    assert client.post(url).json["source"] == "Gemini"
    assert sent["store"] is False and sent["key"] == "test" and not {"city", "channel", "age"} & set(json.loads(sent["input"])["transactions"][0])
    for wrong in ("Подозрительна операция T999999.", "Счёт нужно заблокировать, см. " + chain["tx"][0], "Просто текст.", ""):
        reply(wrong)
        answer = client.post(url).json
        assert answer["source"] == "готовый шаблон" and "не прошёл проверку" in answer["note"]

    def broken(error):
        def urlopen(*_, **__):
            raise error
        monkeypatch.setattr(assistant.urllib.request, "urlopen", urlopen)
    broken(urllib.error.HTTPError("", 403, "", {}, None))
    assert "ключ не подошёл" in client.post(url).json["note"]
    broken(urllib.error.URLError("нет сети"))
    assert "не ответил" in client.post(url).json["note"]


# ---------- Этика и запуск ----------

def test_no_accusations_in_interface():
    files = [ROOT / "index.html", *(p for p in (ROOT / "static").rglob("*.*") if p.suffix != ".whl"), ROOT / "trace_lite" / "guide.py", ROOT / "trace_lite" / "rules.py"]
    text = "\n".join(p.read_text(encoding="utf-8") for p in files).lower()
    assert not re.search(r"заблокир|виновен|виновн|преступник", text)
    assert "решение принимает человек" in text and "отметить для проверки" in text


def test_every_rule_has_a_guide(client):
    rules = {c["rule"] for name in ("demo", "labeled") for c in client.get(f"/api/files/{name}").json["cases"]}
    assert rules <= set(GUIDE) and len(GUIDE) == len(SCHEMES)
    assert all(g["ordinary"] and len(g["steps"]) == 3 for g in GUIDE.values())


def test_works_offline():
    """engine.js нужен только на GitHub Pages: там Python приходит из интернета."""
    for path in [ROOT / "index.html", *(ROOT / "static").rglob("*.*")]:
        if path.suffix == ".whl" or path.name == "engine.js":
            continue
        assert not re.search(r"(src|href|url\(|import)[^\n]{0,20}https?://", path.read_text(encoding="utf-8")), path


def test_site_without_server_has_every_file():
    """На GitHub Pages браузер сам берёт файлы программы: ни один не должен потеряться."""
    engine = (ROOT / "static" / "js" / "engine.js").read_text(encoding="utf-8")
    for path in (ROOT / "trace_lite").glob("*.py"):
        assert f'"{path.stem}"' in engine, path.name
    for path in (ROOT / "static" / "wheels").glob("*.whl"):
        assert f'"{path.name.removesuffix("-py3-none-any.whl")}"' in engine
    for path in [ROOT / "index.html", *(ROOT / "static" / "js").glob("*.js")]:
        assert not re.search(r"""["'`]/(api|static)/""", path.read_text(encoding="utf-8")), path.name
    assert (ROOT / ".nojekyll").exists()


def test_busy_port_is_skipped():
    with socket.socket() as busy:
        busy.bind(("127.0.0.1", 0))
        busy.listen()
        port = busy.getsockname()[1]
        assert server.free_port(port) > port
