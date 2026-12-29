// Запуск, загрузка файлов и переходы между объектами.
import { $, $$, api, appear, find, link, message, money, number, plural, state } from "./common.js";
import { decide, drawCard, explain } from "./card.js";
import { closeDetail, listenDetail, openDetail, openRules } from "./detail.js";
import { render, showGraph } from "./graph.js";
import { drawHome, listenHome } from "./home.js";
import { finish, listen, toggle } from "./player.js";
import { drawQueue, highlight, openList, prepareQueue, refreshChip } from "./queue.js";
import { isSimple, restoreMode, setMode } from "./simple.js";
import { connect, download, inBrowser } from "./server.js";
import { drawStory, titleOf } from "./story.js";
import { drawChecks, drawTable, skippedCount, skippedText } from "./table.js";

let shown = "", homeTop = 0, playNext = false, leftHome = "";  // какой раздел на экране, где остановились на «Обзоре», запустить ли показ по шагам
let trail = [];  // открытые объекты по порядку: по ним работает «Назад» в карточке

// ---- Файл ----
const remember = { get() { try { return sessionStorage.getItem("trace-file"); } catch { return null; } },
  set(id) { try { sessionStorage.setItem("trace-file", id); } catch { /* после обновления страницы откроется демо-файл */ } } };

let page = place() || (location.hash ? "desk" : "home");  // какой раздел показать после открытия файла
function place(name) {  // раздел переживает обновление страницы
  try { if (name) sessionStorage.setItem("trace-page", name); return sessionStorage.getItem("trace-page"); } catch { return name; }
}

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
    page = "home"; start(data);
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

const HOME = { home: true, title: "Обзор" };

function show() {
  const next = opened();
  if (!next) return;
  closeDetail();
  if (page === "desk" && shown === "home") trail = [HOME];  // «Назад» вернёт на «Обзор»
  if (isSimple()) trail = trail.filter(t => !t.home);  // в простом виде «Обзора» нет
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
  const play = playNext; playNext = false;
  showGraph().then(() => play && toggle()).catch(error => message(error.message));
  if (innerWidth <= 900 && trail.length > 1) $(".canvas").scrollIntoView({ behavior: "smooth" });  // на телефоне рисунок ниже списка
}

// Переход к объекту. Если он уже открыт, адрес не меняется, поэтому страницу показываем сами
function go(href) {
  if (location.hash !== href) location.hash = href;
  else if (shown !== "desk" || playNext) show();
}

function openPage(name) {
  if (isSimple() && name === "home") name = "desk";  // «Обзор» есть только в подробном виде
  if (shown === "home" && name !== "home") homeTop = $("#home").scrollTop || scrollY;
  const back = name === "home" && shown && shown !== "home";
  shown = name;
  place(name);
  $$("[data-page]").forEach(b => b.dataset.page === name ? b.setAttribute("aria-current", "page") : b.removeAttribute("aria-current"));
  $("#home").hidden = name !== "home"; $("#desk").hidden = name !== "desk"; $("#table").hidden = name !== "table";
  if (name === "home") { drawHome(); appear($$(".widget, .stage, .leads")); }
  if (back) { $("#home").scrollTop = homeTop; if (innerWidth <= 1080) scrollTo(0, homeTop); }
  else if (innerWidth <= 1080) scrollTo(0, 0);
  if (name !== "desk") finish();
  if (name === "table") appear($$("#checks > *, .table-tools, #table .scroll"));
}

// «Просто» и «Подробно»: открытый случай остаётся на экране, меняется только вид
function changeMode(mode) {
  if ((mode === "simple") === isSimple()) return;
  const back = mode === "full" && leftHome === location.hash;  // вернулись, ничего не открыв: снова «Обзор»
  leftHome = mode === "simple" && shown === "home" ? location.hash : "";
  setMode(mode); closeDetail();
  if (!state.data) return;
  if (back) openPage("home"); else if (shown === "table") openPage("table"); else { page = "desk"; show(); }
}

// ---- События ----
addEventListener("hashchange", show);
const redraw = () => showGraph().catch(error => message(error.message));
document.addEventListener("click", event => {
  if (event.target.closest(".pack")) { state.everyone = true; return redraw(); }
  const band = event.target.closest("[data-tx]");
  if (band) return openTransfers(band);
  const anchor = event.target.closest('a[href^="#"]');
  if (anchor) {
    if (event.ctrlKey || event.metaKey || event.shiftKey) return;
    if (anchor.dataset.scheme) openList("case", anchor.dataset.scheme);
    event.preventDefault();
    return go(anchor.getAttribute("href"));
  }
  const target = event.target.closest("button"), open = event.target.closest("[data-detail], [data-find]");
  if (open && (!target || target === open)) {
    if (open.dataset.detail) return openDetail(JSON.parse(open.dataset.detail));
    openList(open.dataset.find, open.dataset.words || ""); return openPage("desk");
  }
  const line = event.target.closest("tr[data-href]");
  if (line && !target) return String(getSelection()) ? undefined : go(line.dataset.href);  // текст в строке можно выделить
  if (!target) return;
  if (target.dataset.status) { decide({ status: target.dataset.status }); refreshChip(); }
  else if (target.id === "explain") explain();
  else if (target.id === "print") print();
  else if (target.id === "back") trail.at(-2)?.home ? openPage("home") : history.back();
  else if (target.dataset.play) { playNext = true; go(target.dataset.play); }
  else if ("rules" in target.dataset) openRules();
  else if (target.dataset.scheme) {
    openList("case", target.dataset.scheme);
    go(link("case", state.data.cases.find(c => state.data.guide[c.rule].name === target.dataset.scheme).id));
  }
  else if (target.id === "play") toggle();
  else if (target.dataset.mode) changeMode(target.dataset.mode);
  else if (target.dataset.list) openList(target.dataset.list);
  else if (target.dataset.page) openPage(target.dataset.page);
  else if (target.dataset.sample) { page = target.dataset.sample === "labeled" ? "table" : "home"; openFile(target.dataset.sample); }
  else if (target.dataset.hops) {
    state.hops = Number(target.dataset.hops);
    $$("[data-hops]").forEach(b => b.setAttribute("aria-pressed", b === target));
    redraw();
  } else if (target.id === "everyone") { state.everyone = !state.everyone; redraw(); }
  else if (target.closest("#message")) message("");
});
// Полоса на рисунке: один перевод открываем сразу, несколько показываем списком
function openTransfers(band) {
  const ids = JSON.parse(band.dataset.tx);
  if (ids.length === 1) return go(link("tx", ids[0]));
  openDetail({ ids, by: "amount", title: `Переводы ${band.querySelector("title").textContent.split(":")[0]}` });
}
document.addEventListener("keydown", event => {
  const band = event.target.closest?.("[data-tx]");
  if (band && (event.key === "Enter" || event.key === " ")) { event.preventDefault(); return openTransfers(band); }
  if ((event.key === "Enter" || event.key === " ") && event.target.closest?.(".pack")) { event.preventDefault(); state.everyone = true; redraw(); }
});
document.addEventListener("input", event => {
  if (event.target.id === "note") { decide({ note: event.target.value }); refreshChip(); }
});
new ResizeObserver(render).observe($("#graph"));
listen();
listenHome();
listenDetail();
restoreMode();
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
