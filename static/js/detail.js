// Окно «Подробнее»: большой график по дням и часам, а под ним операции, из которых он сложен.
// Столбцы работают как фильтр: выбрали день, и часы со списком пересчитались.
import { $, day, esc, link, money, number, plural, state } from "./common.js";

const TX = ["операция", "операции", "операций"], LEVELS = { "": "Любой риск", high: "Высокий", medium: "Средний", low: "Низкий" };
const ROWS = 60;
let view = {};

// Делит время файла на равные части, обычно это дни
export function timeline(limit = 31) {
  const dates = state.data.transactions.map(t => t.time.slice(0, 10)).sort(), at = date => Date.parse(date + "T00:00:00Z") / 864e5;
  const first = at(dates[0]), days = at(dates.at(-1)) - first + 1, size = Math.ceil(days / limit), n = Math.ceil(days / size);
  const date = k => new Date((first + k) * 864e5).toISOString(), end = i => Math.min(days - 1, (i + 1) * size - 1);
  return { n, of: t => Math.floor((at(t.time.slice(0, 10)) - first) / size),
    name: i => size === 1 ? day(date(i)) : `с ${day(date(i * size))} по ${day(date(end(i)))}`,
    short: i => `${date(i * size).slice(8, 10)}.${date(i * size).slice(5, 7)}` };
}

const hour = t => Number(t.time.slice(11, 13)), two = n => String(n).padStart(2, "0");
const inHours = t => !view.hours || (hour(t) >= view.hours[0] && hour(t) <= view.hours[1]);
const total = list => list.reduce((sum, t) => sum + t.amount, 0);
const size = list => view.by === "amount" ? total(list) : list.length;
const short = value => view.by !== "amount" ? number(value) : value >= 1e6 ? `${(value / 1e6).toLocaleString("ru-RU", { maximumFractionDigits: 1 })}\u00a0млн` : value >= 1e3 ? `${number(value / 1e3)}\u00a0тыс` : number(value);

function chart(kind, title, groups, name, label, chosen, every) {
  const most = Math.max(...groups.map(size)) || 1;
  const columns = groups.map((list, i) => {
    const parts = ["high", "medium", "low"].map(l => [l, size(list.filter(t => t.level === l))]).filter(([, s]) => s);
    const words = `${name(i)}: ${plural(list.length, ...TX)}, ${money(total(list))}`;
    return `<button type="button" data-${kind}="${i}" aria-pressed="${chosen(i)}" ${list.length ? "" : "disabled"} title="${words}" aria-label="${words}">
      <span>${parts.map(([l, s]) => `<i class="${l}" style="height:${100 * s / most}%"></i>`).join("")}</span><small>${i % every ? "" : label(i)}</small></button>`;
  });
  return `<section><h3>${title}</h3><div class="chart"><p aria-hidden="true"><span>${short(most)}</span><span>${short(most / 2)}</span><span>0</span></p><div class="columns">${columns.join("")}</div></div></section>`;
}

const row = t => `<li><a href="${esc(link("tx", t.id))}"><time>${t.time.slice(11, 16)}<small>${day(t.time)}</small></time>
  <span><b>${money(t.amount)}</b> ${esc(t.from)} → ${esc(t.to)}<small>${esc(t.reasons[0])}</small></span><b class="tag ${t.level}">${t.score}</b><i class="go">›</i></a></li>`;

function draw() {
  const { n, of, name, short: label } = timeline();
  const pool = view.ids ? view.ids.map(i => state.tx[i]) : view.account ? state.data.transactions.filter(t => t.from === view.account || t.to === view.account) : state.data.transactions;
  const same = pool.filter(t => !view.level || t.level === view.level);
  const days = Array.from({ length: n }, () => []), hours = Array.from({ length: 24 }, () => []);
  for (const t of same) { if (inHours(t)) days[of(t)].push(t); if (view.bucket === null || of(t) === view.bucket) hours[hour(t)].push(t); }
  const list = same.filter(t => inHours(t) && (view.bucket === null || of(t) === view.bucket)).sort((a, b) => b.score - a.score || a.time.localeCompare(b.time));
  const when = [view.bucket !== null && name(view.bucket), view.hours && `с ${two(view.hours[0])}:00 до ${two(view.hours[1])}:59`].filter(Boolean).join(", ");
  const tab = (key, value, text) => `<button type="button" data-${key}="${value}" aria-pressed="${view[key] === value}">${text}</button>`;
  $("#detail").innerHTML = `<div class="detail-head"><h2 id="detail-title">${esc(view.title || "Операции за период")}</h2>
      ${view.account ? `<a class="button small" href="${esc(link("account", view.account))}">Открыть счёт ›</a>` : ""}<button type="button" class="button small" data-close>✕ Закрыть</button></div>
    <div class="detail-tools"><div class="tabs" role="group" aria-label="Риск">${Object.entries(LEVELS).map(([l, text]) => tab("level", l, text)).join("")}</div>
      <div class="tabs" role="group" aria-label="Что считать">${tab("by", "count", "Число операций")}${tab("by", "amount", "Сумма")}</div></div>
    <div class="detail-body">
      ${chart("bucket", "По дням", days, name, label, i => view.bucket === i, Math.ceil(n / 8))}
      ${chart("hour", "По часам", hours, i => `с ${two(i)}:00 до ${two(i)}:59`, i => two(i), i => Boolean(view.hours && i >= view.hours[0] && i <= view.hours[1]), 3)}
      <p class="legend"><i class="high"></i>высокий риск <i class="medium"></i>средний <i class="low"></i>низкий</p>
      <div class="chosen" role="status"><p><b>${when || "Весь период"}</b>: ${plural(list.length, ...TX)}, ${money(total(list))}</p>
        ${when ? '<button type="button" class="button small" data-reset>Показать весь период</button>' : "<span>Нажмите на столбец, чтобы выбрать день или час</span>"}</div>
      <ol class="detail-list">${list.slice(0, ROWS).map(row).join("") || "<li><p>За это время таких операций нет.</p></li>"}</ol>
      ${list.length > ROWS ? `<p class="hint">Показаны ${ROWS} самых рискованных из ${number(list.length)}. Все операции есть в разделе «Данные».</p>` : ""}
    </div>`;
}

function open() {
  const box = $("#detail");
  if (!box.open) box.showModal();
  (box.querySelector(".detail-body") || box).scrollTop = 0;
}

// Что показать: level, bucket (номер дня), hours [с, до], by (count или amount), account или ids
export function openDetail(next = {}) {
  view = { level: "", bucket: null, hours: null, by: "count", ...next };
  draw(); open();
}

// Правила простыми словами и сколько случаев нашло каждое
export function openRules() {
  const rows = Object.entries(state.data.guide).map(([rule, g]) => ({ ...g, count: state.data.cases.filter(c => c.rule === rule).length })).sort((a, b) => b.count - a.count);
  const body = g => `<span><b>${esc(g.name)}</b><small>${esc(g.meaning)}</small></span><em>${g.count ? plural(g.count, "случай", "случая", "случаев") : "не найдено"}</em>`;
  $("#detail").innerHTML = `<div class="detail-head"><h2 id="detail-title">Какие признаки ищет программа</h2><button type="button" class="button small" data-close>✕ Закрыть</button></div>
    <div class="detail-body"><ul class="rules">${rows.map(g => `<li>${g.count ? `<button type="button" data-scheme="${esc(g.name)}">${body(g)}<i class="go">›</i></button>` : `<div>${body(g)}</div>`}</li>`).join("")}</ul></div>`;
  open();
}

export const closeDetail = () => $("#detail").close();

export function listenDetail() {
  const box = $("#detail");
  box.addEventListener("click", event => {
    if (event.target === box || event.target.closest("[data-close], a")) return closeDetail();  // мимо окна, крестик или переход
    const button = event.target.closest("button"), data = button?.dataset;
    if (!data || "scheme" in data) return;
    const key = Object.keys(data)[0], value = data[key];
    if (key === "bucket") view.bucket = view.bucket === Number(value) ? null : Number(value);
    else if (key === "hour") view.hours = view.hours?.[0] === Number(value) && view.hours[1] === Number(value) ? null : [Number(value), Number(value)];
    else if (key === "reset") { view.bucket = null; view.hours = null; }
    else view[key] = value;
    const top = box.querySelector(".detail-body").scrollTop;
    draw();
    box.querySelector(".detail-body").scrollTop = top;
    (box.querySelector(`[data-${key}="${value}"]`) || box.querySelector("[data-close]")).focus({ preventScroll: true });
  });
}
