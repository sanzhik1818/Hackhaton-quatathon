// Левая колонка: с чего начать проверку.
import { $, $$, STATUS, VICTIM, appear, capital, day, decisions, esc, lazyList, link, money, plural, state } from "./common.js";

const WORDS = {
  case: ["случай", "случая", "случаев"], group: ["группа", "группы", "групп"],
  tx: ["операция", "операции", "операций"], account: ["счёт", "счёта", "счетов"],
};
const EMPTY = {
  case: "Подозрительных случаев не найдено. Посмотрите вкладку «Операции».", group: "Связанных случаев не найдено.",
  tx: "Операций нет.", account: "Счетов нет.",
};
const HEADS = { high: "Высокий риск, проверьте первыми", medium: "Средний риск, посмотрите потом", low: "Низкий риск, всё спокойно" };
const byRisk = (a, b) => b.score - a.score || String(a.id).localeCompare(String(b.id));
let lists = {}, kind = "case", fill;

const isCurrent = i => state.current?.kind === i.kind && state.current.id === i.id;
const chip = i => {
  const { status, note } = decisions.get(i.kind, i.id);
  return status || note ? `<span class="chip ${status}">${status ? STATUS[status].done : "Есть заметка"}</span>` : "";
};
const item = i => i.head ? `<li class="head ${i.head}">${HEADS[i.head]}<b>${i.count}</b></li>`
  : `<li><a href="${esc(link(i.kind, i.id))}" data-key="${esc(`${i.kind}/${i.id}`)}" ${isCurrent(i) ? 'aria-current="true"' : ""}>
    <b class="tag ${i.level}">${i.score}</b><span class="name">${esc(i.title)}</span>
    <small>${esc(i.note)}${i.own ? ' <span class="own">свой признак</span>' : ""}</small><i class="go">›</i>${chip(i)}</a></li>`;

export function prepareQueue() {
  const { cases, groups, transactions, accounts, guide } = state.data;
  lists = {
    case: cases.map(c => ({ ...c, kind: "case", find: [c.title, guide[c.rule].name, ...c.accounts, ...c.tx], note: `${guide[c.rule].name}, ${day(c.start)}` })),
    group: groups.map(g => ({ ...g, kind: "group", find: [g.title, ...g.accounts], note: `${plural(g.accounts.length, ...WORDS.account)}, всего ${money(g.amount)}` })),
    tx: transactions.map(t => ({ ...t, kind: "tx", title: money(t.amount), find: [t.id, t.from, t.to], note: `${t.id}, ${t.from} → ${t.to}. ${t.reasons[0]}` })).sort(byRisk),
    account: Object.values(accounts).map(a => ({ ...a, kind: "account", title: a.id, find: [a.id, a.victim ? VICTIM : ""], note: a.victim ? `${capital(VICTIM)}. ${a.reasons[0]}` : a.reasons[0] })).sort(byRisk),
  };
  for (const list of Object.values(lists)) for (const i of list) i.find = i.find.join(" ").toLowerCase();
  fill ||= lazyList($("#list"), item, 60);
  $("#search").value = ""; $("#only-mine").checked = false;
  drawCalm();
}

// Кого программа не обвинила: операции похожи на схему, но есть обычное объяснение
function drawCalm() {
  const { calm } = state.data, box = $("#calm"), sum = list => list.reduce((all, g) => all + g.amount, 0);
  const salary = calm.filter(g => g.kind === "salary"), gift = calm.filter(g => g.kind === "gift");
  const about = [
    salary.length && `${plural(salary.length, "рассылка похожа", "рассылки похожи", "рассылок похожи")} на зарплату`,
    gift.length && `${plural(gift.length, "сбор", "сбора", "сборов")} денег`,
  ].filter(Boolean).join(", ");
  box.open = false;
  box.innerHTML = `<summary><i aria-hidden="true">✓</i><span><b>Похоже на схему, но тревоги нет</b>
    <small>${plural(calm.reduce((n, g) => n + g.count, 0), ...WORDS.tx)} на ${money(sum(calm))}. ${about}</small></span></summary>
    <div>${calm.map(g => `<details><summary><span><b>${esc(g.account)}</b>, ${plural(g.count, ...WORDS.tx)}
      <small>${money(g.amount)}, ${day(g.start)}. ${esc(g.reason)}</small></span></summary>
      <p><a href="${esc(link("account", g.account))}">Открыть счёт</a>${g.tx.map(id => `<a href="${esc(link("tx", id))}">${esc(id)}</a>`).join("")}</p></details>`).join("")}</div>`;
}

export function openList(next, words) {
  kind = next;
  if (words !== undefined) { $("#search").value = words; $("#only-mine").checked = false; }
  $$("[data-list]").forEach(b => b.setAttribute("aria-pressed", b.dataset.list === kind));
  drawQueue();
  appear($$("#list li"), 28);
}

export function drawQueue() {
  const words = $("#search").value.trim().toLowerCase(), mine = $("#only-mine").checked;
  const items = lists[kind].filter(i => i.find.includes(words) && (!mine || chip(i)));
  $("#calm").hidden = kind !== "case" || !state.data.calm.length;
  fill(["high", "medium", "low"].flatMap(level => {
    const part = items.filter(i => i.level === level);
    return part.length ? [{ head: level, count: part.length }, ...part] : [];
  }));
  drawCount(words || mine ? items.length : null);
  if (!items.length) $("#list").innerHTML = `<li><p>${mine ? "Здесь появятся случаи, по которым вы приняли решение или оставили заметку." : words ? "Ничего не найдено. Проверьте номер." : EMPTY[kind]}</p></li>`;
}

let found = null;  // сколько строк осталось после поиска
function drawCount(next = found) {
  found = next;
  const all = lists[kind], done = all.filter(chip).length, chains = state.data.cases.some(c => ["chain", "round_trip", "split"].includes(c.rule));
  if (found !== null) { $("#count").textContent = `Найдено: ${found} из ${all.length}`; return; }
  $("#count").textContent = plural(all.length, ...WORDS[kind]) + (done ? `, разобрано ${done}` : "") + (kind === "case" && !chains ? ". Цепочки не найдены" : "");
}

const currentRow = () => [...$$("#list a")].find(a => a.dataset.key === `${state.current.kind}/${state.current.id}`);

// Обновляет метку решения у открытого объекта, не сбивая прокрутку списка
export function refreshChip() {
  drawCount();
  const row = currentRow();
  row?.querySelector(".chip")?.remove();
  row?.insertAdjacentHTML("beforeend", chip(state.current));
}

// Выделяет открытый объект, не перерисовывая список
export function highlight() {
  $$("#list [aria-current]").forEach(a => a.removeAttribute("aria-current"));
  const row = currentRow();
  if (!row) return;
  row.setAttribute("aria-current", "true");
  const list = $("#list"), top = row.getBoundingClientRect().top - list.getBoundingClientRect().top;  // прокручиваем только сам список
  if (top < 0 || top + row.offsetHeight > list.clientHeight) list.scrollBy({ top: top - list.clientHeight / 3, behavior: "smooth" });
}
