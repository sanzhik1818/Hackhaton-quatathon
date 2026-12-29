// Страница «Обзор»: весь файл на одном экране. Все числа берутся из посчитанных данных.
import { $, $$, LEVEL, day, decisions, esc, link, money, number, plural, state } from "./common.js";
import { timeline } from "./detail.js";

const CASES = ["случай", "случая", "случаев"], TX = ["операция", "операции", "операций"], ACCOUNTS = ["счёт", "счёта", "счетов"];
const short = value => value >= 1e6 ? `${(value / 1e6).toLocaleString("ru-RU", { maximumFractionDigits: 1 })}\u00a0млн\u00a0₸` : money(value);
const total = list => list.reduce((sum, t) => sum + t.amount, 0);
const highTx = () => state.data.transactions.filter(t => t.level === "high");
const reviewed = () => state.data.cases.filter(c => decisions.get("case", c.id).status).length;

// Нажатие на часть виджета открывает подробный график с нужным днём, временем или риском
const more = view => `data-detail="${esc(JSON.stringify(view))}"`;

// ---- Виджеты ----
const PARTS = ["Ночь", "Утро", "День", "Вечер"];
function drawMap() {
  const { n, name, of } = timeline(), cells = Array.from({ length: 4 * n }, () => ({ count: 0, high: 0 }));
  for (const t of state.data.transactions) {
    const cell = cells[Math.floor(Number(t.time.slice(11, 13)) / 6) * n + of(t)];
    cell.count++; if (t.level === "high") cell.high++;
  }
  const most = Math.max(...cells.map(c => c.count));
  return `<div class="map" style="--n:${n}" role="group" aria-label="Операции по дням и времени суток. С высоким риском: ${highTx().length}">
    ${PARTS.map((part, p) => `<span>${part}</span>${cells.slice(p * n, (p + 1) * n).map((c, i) => `<i class="${c.high ? "high" : ""}" ${c.count ? more({ bucket: i, hours: [p * 6, p * 6 + 5] }) : ""} style="--k:${c.count ? 0.25 + 0.75 * c.count / most : 0}"
      title="${name(i)}, ${part.toLowerCase()}: ${plural(c.count, ...TX)}${c.high ? `, с высоким риском ${c.high}` : ""}"></i>`).join("")}`).join("")}</div>
    <p class="legend"><i class="usual"></i>обычные операции <i class="high"></i>есть высокий риск</p>`;
}

function drawBars() {
  const { n, name, of } = timeline(), sums = Array(n).fill(0);
  for (const t of highTx()) sums[of(t)] += t.amount;
  const most = Math.max(1, ...sums);
  return `<div class="bars" role="group" aria-label="Сумма с высоким риском по времени">${sums.map((s, i) => `<span ${s ? more({ level: "high", by: "amount", bucket: i, title: "Операции с высоким риском" }) : ""} title="${name(i)}: ${money(s)}"><i style="height:${s ? Math.max(6, 100 * s / most) : 3}%" class="${s ? "high" : ""}"></i></span>`).join("")}</div>`;
}

function drawSchemes() {
  const counts = new Map();
  for (const c of state.data.cases) {
    const name = state.data.guide[c.rule].name, was = counts.get(name) || { count: 0, amount: 0, id: c.id };  // случаи уже стоят по убыванию риска
    counts.set(name, { ...was, count: was.count + 1, amount: was.amount + c.amount });
  }
  const rows = [...counts].sort((a, b) => b[1].amount - a[1].amount), most = Math.max(...rows.map(([, r]) => r.amount));
  return rows.length ? `<ul class="schemes">${rows.map(([name, r]) => `<li><a href="${esc(link("case", r.id))}" data-scheme="${esc(name)}" title="Показать эти случаи"><span>${esc(name)}</span><i><b style="width:${100 * r.amount / most}%"></b></i>
    <em>${short(r.amount)}</em><small>${r.count}</small><i class="go">›</i></a></li>`).join("")}</ul>` : '<p class="hint">Подозрительных случаев не найдено.</p>';
}

function drawLevels() {
  const count = level => state.data.transactions.filter(t => t.level === level).length, all = state.data.transactions.length;
  const names = { high: "Высокий", medium: "Средний", low: "Низкий" };
  return `<div class="levels">${Object.keys(names).map(l => `<button type="button" ${more({ level: l })}><i class="dot ${l}"></i>${names[l]}<b>${number(count(l))}</b><i class="go">›</i></button>`).join("")}</div>
    <div class="share" aria-hidden="true">${Object.keys(names).map(l => `<i class="${l}" style="flex:${Math.max(count(l) / all, count(l) ? .02 : 0)}"></i>`).join("")}</div>`;
}

const WIDGETS = {
  map: { wide: true, name: "Операции за период", go: "График", open: more({}), draw: () => [number(state.data.transactions.length), plural(Object.keys(state.data.accounts).length, ...ACCOUNTS), drawMap()] },
  cases: { name: "Случаи для проверки", go: "Список", open: 'data-find="case"', draw() {
    const all = state.data.cases, done = reviewed();
    return [number(all.length), `высокий риск: ${all.filter(c => c.level === "high").length}`, `<p class="hint">Разобрано ${done} из ${all.length}</p><div class="share">${done ? `<i class="done" style="flex:${done}"></i>` : ""}<i style="flex:${all.length - done}"></i></div>`];
  } },
  money: { name: "Сумма с высоким риском", go: "График", open: more({ level: "high", by: "amount", title: "Операции с высоким риском" }), draw() {
    const sum = total(highTx());
    return [short(sum), `${Math.round(100 * sum / (state.data.total || 1))}% от всех денег`, drawBars()];
  } },
  victims: { name: "Возможные пострадавшие", go: "Список", open: 'data-find="account" data-words="пострадавший"', draw() {
    const all = Object.values(state.data.accounts).filter(a => a.victim).sort((a, b) => b.score - a.score);
    return [number(all.length), "сначала поговорить с ними", all.length ? `<p class="people">${all.slice(0, 4).map(a => `<a class="pill" href="${esc(link("account", a.id))}">${esc(a.id)}</a>`).join("")}${all.length > 4 ? `<span class="hint">и ещё ${all.length - 4}</span>` : ""}</p>` : ""];
  } },
  schemes: { wide: true, name: "Что нашли правила", note: "сумма и число случаев", go: "Список", open: 'data-find="case"', draw: () => ["", "", drawSchemes()] },
  levels: { name: "Риск операций", go: "График", open: more({}), draw: () => ["", "", drawLevels()] },
};
const KEY = "trace-lite-widgets";
let order = Object.keys(WIDGETS);
try { const saved = JSON.parse(localStorage.getItem(KEY)); if (Array.isArray(saved) && saved.length === order.length && order.every(k => saved.includes(k))) order = saved; } catch { /* порядок по умолчанию */ }

function drawWidgets() {
  $("#widgets").innerHTML = order.map(key => {
    const w = WIDGETS[key], [big, note, body] = w.draw();
    return `<section class="widget ${w.wide ? "wide-widget" : ""}" data-widget="${key}" ${w.open} tabindex="0" aria-label="${w.name}" aria-describedby="widgets-hint">
      <h3><i class="grip" title="Потяните, чтобы переставить" aria-hidden="true"></i><span>${w.name}</span>${w.note ? `<small>${w.note}</small>` : ""}<button type="button" class="open" ${w.open} aria-label="${w.name}: ${w.go.toLowerCase()}"><b>${w.go}</b> ›</button></h3>${big ? `<p class="big">${big}</p>` : ""}${note ? `<p class="note">${note}</p>` : ""}<div class="body">${body}</div></section>`;
  }).join("");
}

// ---- Как программа находит подозрительное ----
function drawPipeline() {
  const { transactions, cases, guide } = state.data, high = highTx().length;
  const steps = [
    ["Файл", plural(transactions.length, ...TX), "переводы и покупки", 'data-page="table"', "Все операции"],
    ["Правила", plural(Object.keys(guide).length, "признак", "признака", "признаков"), "ищут знакомые схемы", "data-rules", "Какие признаки"],
    ["Оценка", "От 0 до 100", `высокий риск: ${plural(high, ...TX)}`, more({ level: "high", title: "Операции с высоким риском" }), "Показать на графике"],
    ["Человек", plural(cases.length, ...CASES), `разобрано ${reviewed()}`, 'data-find="case"', "К расследованию"],
  ];
  $("#pipeline").innerHTML = steps.map(([label, title, note, open, go], i) => (i ? '<i class="wire" aria-hidden="true"></i>' : "")
    + `<button type="button" class="stage" ${open}><small>${label}</small><b>${title}</b><span>${note}</span><em>${go} ›</em></button>`).join("");
}

// ---- С каких счетов начать ----
const NAMES = { high: "Высокий", medium: "Средний", low: "Низкий" }, BARS = { high: 3, medium: 2, low: 1 };
function spark(list) {
  const { n, of } = timeline(15), sums = Array(n).fill(0);
  let sum = 0;
  for (const t of list) sums[of(t)] += t.amount;
  const points = sums.map((s, i) => [3 + 84 * i / Math.max(1, n - 1), sum += s]).map(([x, s]) => `${x.toFixed(1)},${(23 - 20 * s / (sum || 1)).toFixed(1)}`);
  return `<svg width="92" height="26" aria-hidden="true"><polyline points="${points.join(" ")}"/><circle cx="87" cy="3" r="2.5"/></svg>`;
}

function drawLeads() {
  const { accounts, transactions, guide } = state.data;
  const best = Object.values(accounts).filter(a => a.score >= 40 && !a.victim).sort((a, b) => b.score - a.score || b.sent + b.received - a.sent - a.received).slice(0, 8);
  $("#leads").innerHTML = best.map(a => {
    const own = transactions.filter(t => t.from === a.id || t.to === a.id), last = own.reduce((m, t) => t.time > m ? t.time : m, "");
    const rule = a.cases.length ? guide[state.cases[a.cases[0]].rule].name : "Нет связанных случаев", decision = decisions.get("account", a.id).status;
    return `<tr data-href="${esc(link("account", a.id))}"><td><a class="lead" href="${esc(link("account", a.id))}"><i>${esc(a.id.slice(-2))}</i><span><b>${esc(a.id)}</b><small>${plural(own.length, ...TX)}</small></span></a></td>
      <td><span class="badge blue">${esc(rule)}</span></td><td><b>${money(a.received)}</b></td><td><b>${money(a.sent)}</b></td><td class="spark ${a.level}"><button type="button" ${more({ account: a.id, by: "amount", title: `Операции счёта ${a.id}` })} title="Открыть подробный график" aria-label="Подробный график счёта ${esc(a.id)}">${spark(own)}</button></td>
      <td><span class="badge ${a.level}" title="${LEVEL[a.level]}"><i class="signal-bars" data-n="${BARS[a.level]}"></i>${NAMES[a.level]} ${a.score}</span></td><td class="when">${day(last)}${decision ? ' <span class="badge">есть решение</span>' : ""}</td>
      <td class="acts"><button type="button" class="button small" data-play="${esc(link("account", a.id))}" title="Открыть счёт и показать переводы по порядку">▶ По шагам</button><i class="go">›</i></td></tr>`;
  }).join("") || '<tr><td colspan="8">Счетов со средним и высоким риском нет.</td></tr>';
}

export function drawHome() { drawWidgets(); drawPipeline(); drawLeads(); }

// ---- Перестановка виджетов: мышь сразу, палец после удержания, клавиатура Alt и стрелки ----
const still = matchMedia("(prefers-reduced-motion: reduce)");
function move(change, skip) {
  const boxes = [...$$(".widget")], before = new Map(boxes.map(b => [b, b.getBoundingClientRect()]));
  change();
  order = [...$$(".widget")].map(b => b.dataset.widget);
  if (still.matches) return;
  for (const b of boxes) {
    if (b === skip) continue;
    const from = before.get(b), to = b.getBoundingClientRect(), x = from.left - to.left, y = from.top - to.top;
    if (x || y) b.animate([{ transform: `translate(${x}px, ${y}px)` }, { transform: "none" }], { duration: 320, easing: "cubic-bezier(.2, .8, .3, 1)" });
  }
}
const save = () => { try { localStorage.setItem(KEY, JSON.stringify(order)); } catch { /* порядок живёт до закрытия страницы */ } };
const swap = (box, other) => box.compareDocumentPosition(other) & Node.DOCUMENT_POSITION_FOLLOWING ? other.after(box) : other.before(box);

export function listenHome() {
  const root = $("#widgets");
  let drag = null, swallow = 0;
  const lift = () => { drag.on = true; drag.box.classList.add("lifted"); drag.box.setPointerCapture(drag.id); };
  const place = event => {
    drag.box.style.transform = "none";
    const home = drag.box.getBoundingClientRect();
    drag.box.style.transform = `translate(${event.clientX - drag.dx - home.left}px, ${event.clientY - drag.dy - home.top}px) scale(1.03)`;
  };
  const end = () => {
    if (!drag) return;
    clearTimeout(drag.timer);
    if (drag.on) {
      const box = drag.box, from = getComputedStyle(box).transform;
      box.classList.remove("lifted"); box.style.transform = "";
      if (!still.matches) box.animate([{ transform: from }, { transform: "none" }], { duration: 260, easing: "cubic-bezier(.2, .8, .3, 1)" });
      swallow = performance.now() + 300; save();
    }
    drag = null;
  };
  root.addEventListener("pointerdown", event => {
    const box = event.target.closest(".widget");
    if (!box || event.button || !event.isPrimary) return;
    const at = box.getBoundingClientRect(), touch = event.pointerType === "touch";
    drag = { box, id: event.pointerId, touch, x: event.clientX, y: event.clientY, dx: event.clientX - at.left, dy: event.clientY - at.top, on: false, last: 0 };
    if (touch) drag.timer = setTimeout(() => drag && lift(), 350);
  });
  root.addEventListener("pointermove", event => {
    if (!drag || event.pointerId !== drag.id) return;
    if (!drag.on) {
      if (Math.hypot(event.clientX - drag.x, event.clientY - drag.y) < 7) return;
      if (drag.touch) return end();  // палец поехал раньше удержания: это прокрутка
      lift();
    }
    place(event);
    if (performance.now() - drag.last < 220) return;
    const at = drag.box.getBoundingClientRect(), x = at.left + at.width / 2, y = at.top + at.height / 2;
    const other = [...$$(".widget")].find(b => { const r = b.getBoundingClientRect(); return b !== drag.box && x > r.left && x < r.right && y > r.top && y < r.bottom; });
    if (other) { drag.last = performance.now(); move(() => swap(drag.box, other), drag.box); place(event); }
  });
  for (const name of ["pointerup", "pointercancel"]) root.addEventListener(name, end);
  root.addEventListener("touchmove", event => { if (drag?.on) event.preventDefault(); }, { passive: false });
  root.addEventListener("contextmenu", event => { if (drag?.touch) event.preventDefault(); });
  root.addEventListener("click", event => { if (event.target.closest(".grip")) event.stopPropagation(); }, true);  // за точки только переставляют
  root.addEventListener("dragstart", event => event.preventDefault());
  root.addEventListener("click", event => { if (performance.now() < swallow) { event.preventDefault(); event.stopPropagation(); } }, true);
  root.addEventListener("keydown", event => {
    const box = event.target.closest(".widget"), way = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[event.key];
    const other = event.altKey && way && (way > 0 ? box.nextElementSibling : box.previousElementSibling);
    if (!event.altKey || !way) return;
    event.preventDefault();
    if (other) { move(() => swap(other, box)); box.focus(); save(); }
  });
}
