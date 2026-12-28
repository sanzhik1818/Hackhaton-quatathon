"""«Объясни этот счёт»: короткая справка по уже посчитанным признакам.

С ключом Gemini текст пишет модель, без ключа или при сбое — готовый шаблон.
Модель получает только признаки вымышленных счетов и не меняет оценку."""
import json
import os
import re
import urllib.error
import urllib.request

from .guide import GUIDE
from .words import money

API = "https://generativelanguage.googleapis.com/v1beta/interactions"
MODEL = "gemini-3.8-flash"
TASK = (
    "Ты помогаешь аналитику банка. По фактам в JSON напиши справку на русском, 4–6 коротких предложений: "
    "что произошло, почему это необычно, какое может быть обычное объяснение и что проверить первым. "
    "Ссылайся на номера операций. Используй только эти факты. Никого не обвиняй и не предлагай "
    "блокировать счёт: решение принимает человек. Пиши обычным текстом без разметки."
)


def facts(result, account):
    info = result["accounts"][account]
    cases = [c for c in result["cases"] if c["id"] in info["cases"]]
    risky = [t for t in result["transactions"] if account in (t["from"], t["to"]) and t["score"] >= 40]
    risky.sort(key=lambda t: (-t["score"], t["time"]))
    return {
        "account": account, "score": info["score"], "reasons": info["reasons"], "operations": info["count"],
        "received": info["received"], "sent": info["sent"],
        "owner": f"возможно, пострадавший: {info['victim']}" if info["victim"] else "",
        "schemes": [{"rule": c["rule"], "name": GUIDE[c["rule"]]["name"], "summary": c["summary"],
                     "role": c["roles"].get(account, {}).get("name", "участник")} for c in cases],
        "transactions": [{k: t[k] for k in ("id", "time", "from", "to", "amount", "score", "reasons")}
                         for t in risky[:12]],
    }


def template(data):
    lines = [f"Счёт {data['account']}, риск {data['score']} из 100. Операций: {data['operations']}, "
             f"получено {money(data['received'])}, отправлено {money(data['sent'])}."]
    if not data["transactions"]:
        return lines[0] + "\nОпераций со средним или высоким риском нет, в первую очередь проверять не нужно."
    if data["owner"]:
        lines.append(f"Владелец счёта, {data['owner']}. Сначала поговорите с ним.")
    for scheme in data["schemes"][:3]:
        lines.append(f"{scheme['name']}, роль счёта: {scheme['role']}. {scheme['summary']}")
    if not data["schemes"]:
        lines.append("В схемы этот счёт не входит, но через него прошли рискованные операции.")
    top = data["transactions"][:3]
    lines.append("Начните с операций: " + ", ".join(f"{t['id']} на {money(t['amount'])}" for t in top) + ".")
    if data["schemes"]:
        advice = GUIDE[data["schemes"][0]["rule"]]
        lines.append(f"Что проверить первым: {advice['steps'][0][0].lower() + advice['steps'][0][1:]}")
        lines.append(f"Возможное обычное объяснение: {advice['ordinary'][0].lower() + advice['ordinary'][1:]}")
    return "\n".join(lines)


def ask_gemini(data, key):
    body = {"model": os.environ.get("GEMINI_MODEL") or MODEL, "system_instruction": TASK,
            "input": json.dumps(data, ensure_ascii=False), "store": False}  # store=False: Google не хранит запрос
    request = urllib.request.Request(API, method="POST", data=json.dumps(body).encode(),
                                     headers={"Content-Type": "application/json", "x-goog-api-key": key})
    with urllib.request.urlopen(request, timeout=30) as response:
        answer = json.load(response)
    return "".join(part.get("text", "") for step in answer["steps"] if step.get("type") == "model_output"
                   for part in step.get("content", []) if part.get("type") == "text").strip()


def acceptable(text, data):
    """Ответ модели годится, если он ссылается только на настоящие операции и никого не обвиняет."""
    known = {t["id"] for t in data["transactions"]}
    mentioned = {word for word in re.findall(r"[\w-]+", text) if word in known or re.fullmatch(r"T\d{3,}", word)}
    return bool(mentioned) and mentioned <= known and not re.search(r"заблокир|виновен|виновн|преступник", text.lower())


def explain(result, account):
    data = facts(result, account)
    key, note = os.environ.get("GEMINI_API_KEY", "").strip(), ""
    if key and data["transactions"]:
        try:
            text = ask_gemini(data, key)
            if acceptable(text, data):
                return {"text": text, "source": "Gemini", "note": ""}
            note = "Ответ Gemini не прошёл проверку фактов, поэтому показан готовый шаблон."
        except urllib.error.HTTPError as error:
            why = {400: "ключ или запрос не подошли", 401: "ключ не подошёл", 403: "ключ не подошёл",
                   429: "закончился лимит запросов"}.get(error.code, f"ошибка {error.code}")
            note = f"Gemini не ответил: {why}. Показан готовый шаблон."
        except (OSError, ValueError, KeyError, TypeError, AttributeError):
            note = "Gemini не ответил. Показан готовый шаблон."
    return {"text": template(data), "source": "готовый шаблон", "note": note}
