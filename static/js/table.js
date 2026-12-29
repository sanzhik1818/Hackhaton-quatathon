// Страница «Данные»: проверка файла, все операции и качество правил по правильным ответам.
import { $, CHANNEL, esc, lazyList, link, money, number, percent, plural, signal, state, time } from "./common.js";

const ORDER = {
  risk: (a, b) => b.score - a.score || a.id.localeCompare(b.id),
  time: (a, b) => a.time.localeCompare(b.time) || a.id.localeCompare(b.id),
  amount: (a, b) => b.amount - a.amount || a.id.localeCompare(b.id),
};
let fill;

const row = t => `<tr data-href="${esc(link("tx", t.id))}"><td><a class="pill" href="${esc(link("tx", t.id))}">${esc(t.id)}</a></td><td>${time(t.time)}</td><td>${esc(t.from)}</td><td>${esc(t.to)}</td>
  <td class="num">${money(t.amount)}</td><td>${esc(CHANNEL[t.channel] || t.channel)}</td><td>${esc(t.city)}</td><td class="num"><b class="tag ${t.level}">${t.score}</b></td><td>${esc(t.reasons[0])}</td></tr>`;

export function drawTable() {
  const words = $("#table-search").value.trim().toLowerCase(), level = $("#table-level").value;
  const items = state.data.transactions.filter(t => (!level || t.level === level)
    && (!words || `${t.id} ${t.from} ${t.to} ${t.city} ${t.reasons[0]}`.toLowerCase().includes(words))).sort(ORDER[$("#table-order").value]);
  fill ||= lazyList($("#rows"), row, 80);
  fill(items);
  $("#table-count").textContent = `Показано: ${number(items.length)} из ${number(state.data.transactions.length)}`;
}

export const skippedCount = () => state.data.skipped.reduce((n, p) => n + p.count, 0);
export const skippedText = () => state.data.skipped.map(p => `${p.why}, строки: ${p.lines}.`).join(" ");

export function drawChecks() {
  const q = state.data.quality, count = skippedCount(), { transactions, accounts, total } = state.data;
  const inside = `${plural(transactions.length, "операция", "операции", "операций")}, ${plural(Object.keys(accounts).length, "счёт", "счёта", "счетов")}, всего ${money(total)}.`;
  const file = count ? signal(`В файле ${inside} Пропущено ${plural(count, "строка", "строки", "строк")} с ошибками, остальные посчитаны. ${skippedText()}`, "medium")
    : signal(`В файле ${inside} Все колонки на месте, строк с ошибками нет.`, "low");
  if (!q) {
    $("#checks").innerHTML = `<ul class="signals">${file}</ul><p class="hint">Точность правил видна на файле с правильными ответами. Откройте готовый пример кнопкой ниже
      или добавьте в свой CSV колонку <code>is_suspicious</code> со значениями 1 и 0.</p>`;
    return;
  }
  const items = ids => ids.length ? ids.slice(0, 40).map(i => `<a class="pill" href="${esc(link("tx", i))}">${esc(i)}</a>`).join(" ") + (ids.length > 40 ? ` и ещё ${ids.length - 40}` : "") : "нет";
  const measure = (value, name, text) => `<div class="measure"><b>${value === null ? "нет данных" : percent(value)}</b><span><strong>${name}</strong><br>${text}</span></div>`;
  $("#checks").innerHTML = `<ul class="signals">${file}</ul><div class="measures">
    ${measure(q.precision, "Точность (precision)", `из ${q.flagged} тревог верны ${q.hits}`)}${measure(q.recall, "Полнота (recall)", `из ${q.bad} подозрительных операций найдено ${q.hits}`)}
    <div class="errors"><p><i class="dot high"></i>Ложные тревоги, ${q.false_alarms.length}: ${items(q.false_alarms)}</p><p><i class="dot medium"></i>Пропуски, ${q.misses.length}: ${items(q.misses)}</p></div></div>`;
}
