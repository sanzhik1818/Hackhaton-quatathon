// Та же программа на Python, но внутри браузера: Flask отвечает здесь на те же запросы, что и на сервере.
// Работает в отдельном потоке, поэтому страница не замирает, пока идёт расчёт.
const PYTHON = "https://cdn.jsdelivr.net/pyodide/v0.29.5/full/";  // Python, собранный для браузера
const LIBRARIES = ["jinja2", "click", `${PYTHON}networkx-3.4.2-py3-none-any.whl`,
  ...["flask-3.1.3", "werkzeug-3.1.9", "itsdangerous-2.2.0", "blinker-1.9.0"].map(name => new URL(`../wheels/${name}-py3-none-any.whl`, import.meta.url).href)];
const FILES = ["app.py", "export_results.py", "data/transactions.csv", "data/labeled_example.csv",
  ...["__init__", "assistant", "cities", "graph", "guide", "loader", "quality", "report", "rules", "scoring", "words"].map(name => `trace_lite/${name}.py`)];
const tell = (text, part) => postMessage({ text, part });

async function start() {
  tell("Загружаю Python", 45);
  const files = Promise.all(FILES.map(async path => {
    const answer = await fetch(new URL(`../../${path}`, import.meta.url));
    if (!answer.ok) throw new Error(`Нет файла ${path}`);
    return [path, new Uint8Array(await answer.arrayBuffer())];
  }));
  const { loadPyodide } = await import(`${PYTHON}pyodide.mjs`), python = await loadPyodide();
  tell("Подключаю библиотеки", 80);
  await python.loadPackage(LIBRARIES, { messageCallback() {} });
  tell("Считаю риск операций", 97);
  for (const [path, content] of await files) {
    python.FS.mkdirTree(`/trace/${path}`.replace(/\/[^/]+$/, ""));
    python.FS.writeFile(`/trace/${path}`, content);
  }
  return python.runPython(`
import sys
sys.path.insert(0, "/trace")
from app import app
client = app.test_client()

def answer(path, method, kind, body):
    reply = client.open(path, method=method, content_type=kind, data=body.to_bytes())
    return reply.status_code, dict(reply.headers), reply.data

answer`);
}

const ready = start();
ready.catch(() => {});  // об ошибке запуска узнает тот, кто пришлёт запрос
onmessage = async ({ data: { turn, path, method, kind, body } }) => {
  try {
    const answer = await ready, reply = answer(path, method, kind, new Uint8Array(body));
    const [status, headers, content] = reply.toJs({ dict_converter: Object.fromEntries });
    reply.destroy();
    postMessage({ turn, status, headers, body: content });
  } catch (error) { postMessage({ turn, error: String(error) }); }
};
