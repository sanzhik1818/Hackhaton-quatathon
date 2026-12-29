"""SafetyTrace: запуск командой  python app.py"""
import hashlib
import mimetypes
import os
import socket
import sys
import webbrowser
from collections import OrderedDict
from pathlib import Path
from threading import Timer

from flask import Flask, Response, jsonify, request, send_file
from werkzeug.exceptions import HTTPException

from export_results import results_csv
from trace_lite import assistant, graph, quality, report
from trace_lite.guide import GUIDE
from trace_lite.loader import DataError, load_csv
from trace_lite.scoring import analyze

ROOT = Path(__file__).parent
SAMPLES = {"demo": "transactions.csv", "labeled": "labeled_example.csv"}  # файлы из папки data
KEEP_FILES = 5  # сколько загруженных файлов помнит сервер

mimetypes.add_type("text/javascript", ".js")  # на части компьютеров с Windows этот тип записан неверно
app = Flask(__name__, static_folder="static", static_url_path="/static")
app.config["MAX_CONTENT_LENGTH"] = 20 * 1024 * 1024
app.json.ensure_ascii = False
app.json.sort_keys = False
files = OrderedDict()  # номер файла -> посчитанный результат


def prepare(raw, name, file_id=None):
    """Считает файл и запоминает его. Каждый файл живёт отдельно, вкладки друг другу не мешают."""
    transactions, labels, skipped = load_csv(raw)
    result = analyze(transactions)
    result["skipped"] = skipped
    result["groups"] = graph.groups(result)
    result["quality"] = quality.measure(result, labels) if labels else None
    file_id = file_id or hashlib.sha256(raw).hexdigest()[:16]
    files[file_id] = {"id": file_id, "name": name, "result": result, "graph": graph.build(result)}
    files.move_to_end(file_id)
    for old in [key for key in files if key not in SAMPLES][:-KEEP_FILES]:
        del files[old]
    return files[file_id]


def find(file_id):
    if file_id in SAMPLES and file_id not in files:
        name = SAMPLES[file_id]
        prepare((ROOT / "data" / name).read_bytes(), name, file_id)
    return files.get(file_id)


def problem(text, code):
    return jsonify(error=text), code


@app.errorhandler(Exception)
def failed(error):
    if isinstance(error, HTTPException):
        text = "Файл больше 20 МБ. Разделите его на части." if error.code == 413 else "Такой страницы нет."
        return problem(text, error.code)
    app.logger.exception("Ошибка сервера")
    return problem("Внутренняя ошибка программы. Подробности записаны в окне запуска.", 500)


@app.get("/")
def index():
    return send_file(ROOT / "index.html")


def full(file):
    result = file["result"]
    return jsonify(id=file["id"], name=file["name"], total=sum(t["amount"] for t in result["transactions"]),
                   guide=GUIDE, **result)


@app.post("/api/files")
def upload():
    sent = request.files.get("file")
    if not sent:
        return problem("Файл не выбран.", 400)
    try:
        return full(prepare(sent.read(), sent.filename or "без названия"))
    except DataError as error:
        return problem(str(error), 400)


@app.get("/api/files/<file_id>")
def data(file_id):
    file = find(file_id)
    return full(file) if file else problem("Сервер не помнит этот файл. Загрузите его ещё раз.", 404)


@app.get("/api/files/<file_id>/graph")
def account_graph(file_id):
    file, account = find(file_id), request.args.get("account")
    if not file or account not in file["result"]["accounts"]:
        return problem("Счёт не найден. Загрузите файл ещё раз.", 404)
    hops, everyone = 2 if request.args.get("hops") == "2" else 1, request.args.get("all") == "1"
    return jsonify(graph.neighborhood(file["graph"], file["result"]["accounts"], account, hops, everyone))


@app.post("/api/files/<file_id>/explain")
def explain(file_id):
    file, account = find(file_id), request.args.get("account")
    if not file or account not in file["result"]["accounts"]:
        return problem("Счёт не найден. Загрузите файл ещё раз.", 404)
    return jsonify(assistant.explain(file["result"], account))


@app.get("/api/files/<file_id>/results.csv")
def results(file_id):
    file = find(file_id)
    if not file:
        return problem("Сервер не помнит этот файл. Загрузите его ещё раз.", 404)
    return download(results_csv(file["result"]).encode("utf-8"), "results.csv")


@app.route("/api/files/<file_id>/report.csv", methods=["GET", "POST"])
def report_file(file_id):
    """Отчёт по счёту (?account=) или по случаю либо группе (?case=). Решение и заметка приходят из формы."""
    file, account, case_id = find(file_id), request.args.get("account"), request.args.get("case")
    if not file:
        return problem("Сервер не помнит этот файл. Загрузите его ещё раз.", 404)
    result = file["result"]
    if account:
        rows, name = [t for t in result["transactions"] if account in (t["from"], t["to"])], account
    else:
        case = next((c for c in result["cases"] + result["groups"] if c["id"] == case_id), None)
        wanted, name = set(case["tx"]) if case else set(), case_id
        rows = [t for t in result["transactions"] if t["id"] in wanted]
    if not rows:
        return problem("Операций для отчёта нет.", 404)
    ascii_name = "".join(c if c.isascii() and (c.isalnum() or c in "-_") else "_" for c in name)
    decision = [("Решение аналитика", request.form.get("status", "")), ("Заметка", request.form.get("note", ""))]
    return download(report.to_csv(rows, decision), f"SafetyTrace_{ascii_name}.csv")


def download(body, name):
    return Response(body, mimetype="text/csv", headers={"Content-Disposition": f'attachment; filename="{name}"'})


def read_env():
    """Читает ключ из файла .env, если он есть."""
    path = ROOT / ".env"
    if path.exists():
        for line in path.read_text(encoding="utf-8-sig").splitlines():
            name, sign, value = line.partition("=")
            if sign and not name.strip().startswith("#"):
                os.environ.setdefault(name.strip(), value.strip().strip("\"'"))


def free_port(first):
    """Берёт первый свободный порт, чтобы вторая программа не мешала запуску."""
    for port in range(first, first + 50):
        with socket.socket() as probe:
            probe.settimeout(0.2)
            if probe.connect_ex(("127.0.0.1", port)):
                return port
    return first


if __name__ == "__main__":
    read_env()
    find("demo")
    port = int(os.environ.get("PORT") or free_port(8050))
    address = f"http://127.0.0.1:{port}"
    print(f"\n  SafetyTrace работает: {address}\n  Чтобы остановить, нажмите Ctrl+C.\n", flush=True)
    if "--open" in sys.argv:
        Timer(1, webbrowser.open, [address]).start()
    app.run(host="127.0.0.1", port=port)
