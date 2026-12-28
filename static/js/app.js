// Запуск, загрузка файлов и переходы между объектами.
import { $, $$, api, appear, find, link, message, money, number, plural, state } from "./common.js";
import { decide, drawCard, explain } from "./card.js";
import { render, showGraph } from "./graph.js";
import { finish, listen, toggle } from "./player.js";
import { drawQueue, highlight, openList, prepareQueue, refreshChip } from "./queue.js";
import { connect, download, inBrowser } from "./server.js";
import { drawStory, titleOf } from "./story.js";
import { drawChecks, drawTable, skippedCount, skippedText } from "./table.js";

let trail = [];  // открытые объекты по порядку: по ним работает «Назад» в карточке
let page = "desk";  // какой раздел показать после открытия файла

// ---- Файл ----
const remember = { get() { try { return sessionStorage.getItem("trace-file"); } catch { return null; } },
  set(id) { try { sessionStorage.setItem("trace-file", id); } catch { /* после обновления страницы откроется демо-файл */ } } };

function start(data, keepPlace = false) {
  state.data = data; state.current = null; trail = [];
  state.tx = Object.fromEntries(data.transactions.map(t => [t.id, t]));
  state.cases = Object.fromEntries(data.cases.map(c => [c.id, c]));
  state.groups = Object.fromEntries(data.groups.map(g => [g.id, g]));
  remember.set(data.id);
  const stats = [["Файл", data.name], ["Операций", number(data.transactions.length)], ["Счетов", number(Object.keys(data.accounts).length)], ["Общая сумма", money(data.total)]];
  $("#stats").replaceChildren(...stats.map(([name, value]) => {
    const box = document.createElement("div"), dt = document.createElement("dt"), dd = document.createElement("dd");
    dt.textContent = name; dd.textContent = dd.title = value; box.append(dt, dd); return box;
  }));
  const skipped = skippedCount();
  $("#check").className = `chip ${skipped ? "warning" : "fine"}`;
  $("#check").textContent = skipped ? `! Пропущено строк: ${skipped}` : "✓ Ошибок нет";
  $("#results").href = `api/files/${data.id}/results.csv`;
  prepareQueue(); openList(data.cases.length ? "case" : "tx"); drawTable(); drawChecks();
  if (keepPlace && opened()) return show();
  const best = data.cases[0] || [...data.transactions].sort((a, b) => b.score - a.score)[0];
  const first = link(data.cases.length ? "case" : "tx", best.id);
  if (location.hash === first) show(); else location.replace(first);
}

async function openFile(id, keepPlace) {
  try { start(await api(`api/files/${id}`), keepPlace); }
  catch (error) {
    if (error.code !== 404 || id === "demo") return message(error.message);
    await openFile("demo");
    message("Программа перезапускалась и забыла ваш файл. Открыт демо-файл, свой загрузите ещё раз.", "medium");
  }
}

async function upload(file) {
  if (!file) return;
  const body = new FormData();
  body.append("file", file);
  $("#upload").classList.add("busy"); $("#file").disabled = true;
  message("Считаю риск…", "wait");
  try {
    const data = await api("api/files", { method: "POST", body });
    start(data);
    const found = `${plural(data.transactions.length, "операция", "операции", "операций")}, случаев для проверки: ${data.cases.length}`, skipped = skippedCount();
    message(skipped ? `Файл загружен, но ${plural(skipped, "строка пропущена", "строки пропущены", "строк пропущено")}. ${skippedText()}` : `Файл проверен, ошибок нет: ${found}.`, skipped ? "medium" : "low");
  } catch (error) { message(`${error.message} Прежние данные остались на экране.`); }
  $("#upload").classList.remove("busy"); $("#file").disabled = false; $("#file").value = "";
}

// ---- Переходы ----
function opened() {
  if (!state.data) return null;  // файл ещё загружается
  const [, kind, id] = location.hash.match(/^#(\w+)\/(.+)$/) || [];
  let name;
  try { name = decodeURIComponent(id); } catch { return null; }
  return kind && find(kind, name) ? { kind, id: name } : null;
}

function show() {
  const next = opened();
  if (!next) return;
  const key = next.kind + "/" + next.id, returned = trail.at(-2)?.key === key;
  if (returned) trail.pop();
  const object = find(next.kind, next.id);
  if (!returned && trail.at(-1)?.key !== key) trail.push({ key, title: titleOf(next.kind, object) });
  state.current = { ...next, object }; state.everyone = false;
  openPage(page); page = "desk";
  highlight(); drawStory(trail.at(-2)?.title); drawCard();
  appear($$("#graph-title, #graph-note, #story"));
  appear($$(".risk, .kind, .signals > .signal, #card .info > section"));
  appear($$(".risk b"), 0, "scale(.5)");
  showGraph().catch(error => message(error.message));
  if (innerWidth <= 900 && trail.length > 1) $(".canvas").scrollIntoView({ behavior: "smooth" });  // на телефоне рисунок ниже списка
}

function openPage(name) {
  $$("[data-page]").forEach(b => b.dataset.page === name ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  $("#desk").hidden = name !== "desk"; $("#table").hidden = name !== "table";
  if (name !== "desk") { finish(); appear($$("#checks > *, .table-tools, #table .scroll")); }
}

// ---- События ----
addEventListener("hashchange", show);
const redraw = () => showGraph().catch(error => message(error.message));
document.addEventListener("click", event => {
  if (event.target.closest(".pack")) { state.everyone = true; return redraw(); }
  const target = event.target.closest("button");
  if (!target) return;
  if (target.dataset.status) { decide({ status: target.dataset.status }); refreshChip(); }
  else if (target.id === "explain") explain();
  else if (target.id === "print") print();
  else if (target.id === "back") history.back();
  else if (target.id === "play") toggle();
  else if (target.dataset.list) openList(target.dataset.list);
  else if (target.dataset.page) openPage(target.dataset.page);
  else if (target.dataset.sample) { page = target.dataset.sample === "labeled" ? "table" : "desk"; openFile(target.dataset.sample); }
  else if (target.dataset.hops) {
    state.hops = Number(target.dataset.hops);
    $$("[data-hops]").forEach(b => b.setAttribute("aria-pressed", b === target));
    redraw();
  } else if (target.id === "everyone") { state.everyone = !state.everyone; redraw(); }
  else if (target.closest("#message")) message("");
});
document.addEventListener("keydown", event => {
  if ((event.key === "Enter" || event.key === " ") && event.target.closest?.(".pack")) { event.preventDefault(); state.everyone = true; redraw(); }
});
document.addEventListener("input", event => {
  if (event.target.id === "note") { decide({ note: event.target.value }); refreshChip(); }
});
new ResizeObserver(render).observe($("#graph"));
listen();
$("#search").addEventListener("input", drawQueue);
$("#only-mine").addEventListener("change", drawQueue);
$("#table-search").addEventListener("input", drawTable);
$("#table-level").addEventListener("change", drawTable);
$("#table-order").addEventListener("change", drawTable);
$("#file").addEventListener("change", event => upload(event.target.files[0]));

// Файл можно перетащить на страницу
let dragged = 0;
const withFile = event => event.dataTransfer?.types.includes("Files");
addEventListener("dragenter", event => { if (withFile(event)) { dragged++; $("#drop").hidden = false; } });
addEventListener("dragleave", event => { if (withFile(event) && --dragged <= 0) { dragged = 0; $("#drop").hidden = true; } });
addEventListener("dragover", event => withFile(event) && event.preventDefault());
addEventListener("drop", event => { if (withFile(event)) { event.preventDefault(); dragged = 0; $("#drop").hidden = true; upload(event.dataTransfer.files[0]); } });

// На GitHub Pages сервера нет: Python запускается в браузере, а файлы для скачивания собирает страница
if (inBrowser) {
  $("#boot").hidden = false;
  connect((text, part) => { $("#boot-text").textContent = text; $("#boot i").style.width = `${part}%`; });
  const save = (event, path, options) => { event.preventDefault(); download(path, options).catch(error => message(error.message)); };
  document.addEventListener("click", event => { const file = event.target.closest("a[download]"); if (file) save(event, file.getAttribute("href")); });
  document.addEventListener("submit", event => save(event, event.target.getAttribute("action"), { method: "POST", body: new FormData(event.target) }));
}
openFile(remember.get() || "demo", true).finally(() => { $("#boot").hidden = true; });
