// Где работает Python. Обычно на сервере, его запускает python app.py. На GitHub Pages сервера нет,
// поэтому тот же код работает внутри браузера (engine.js), и загруженный файл никуда не отправляется.
export const inBrowser = location.hostname.endsWith("github.io") || location.search === "?browser";
const waiting = new Map();  // номер запроса -> кто ждёт ответа
let engine, turn = 0;

// tell(что происходит, сколько процентов готово) показывает, как идёт запуск
export function connect(tell) {
  engine = new Worker(new URL("engine.js", import.meta.url), { type: "module" });
  engine.onmessage = ({ data }) => {
    if (!data.turn) return tell(data.text, data.part);
    const { resolve, reject } = waiting.get(data.turn);
    waiting.delete(data.turn);
    if (data.error) reject(new Error(data.error)); else resolve(new Response(data.body, { status: data.status, headers: data.headers }));
  };
  engine.onerror = event => { for (const { reject } of waiting.values()) reject(new Error(event.message)); waiting.clear(); };
}

export async function request(path, options) {
  if (!inBrowser) return fetch(path, options);
  const sent = new Request(new URL(path, document.baseURI), options), body = await sent.arrayBuffer();
  return new Promise((resolve, reject) => {
    waiting.set(++turn, { resolve, reject });
    engine.postMessage({ turn, path: `/${path}`, method: sent.method, kind: sent.headers.get("content-type") ?? undefined, body }, [body]);
  });
}

// Отчёт или results.csv без сервера: собираем файл здесь и отдаём браузеру на сохранение
export async function download(path, options) {
  const answer = await request(path, options), file = document.createElement("a");
  if (!answer.ok) throw new Error((await answer.json()).error);
  file.download = answer.headers.get("content-disposition").match(/filename="(.+)"/)[1];
  file.href = URL.createObjectURL(await answer.blob());
  file.click();
  setTimeout(() => URL.revokeObjectURL(file.href), 10000);
}
