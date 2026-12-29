// Заголовок в центре и рассказ под рисунком: что произошло, по шагам и обычными словами.
import { $, day, esc, link, money, plural, state } from "./common.js";

const clock = t => t.time.slice(11, 16);
const ACCOUNTS = ["счёт", "счёта", "счетов"];

export const titleOf = (kind, o) => kind === "tx" ? `Перевод ${o.id}, ${money(o.amount)}` : kind === "account" ? `Счёт ${o.id}` : o.title;

const NOTES = {
  case: c => c.summary,
  group: g => `${plural(g.accounts.length, ...ACCOUNTS)}, всего ${money(g.amount)}. Случаи связаны общими счетами, возможно, за ними стоят одни и те же люди.`,
  tx: t => `${t.from} отправил ${money(t.amount)} на ${t.to}, ${day(t.time)} в ${clock(t)}.`
    + (t.cases.length ? ` Это часть случая «${state.cases[t.cases[0]].title}».` : ""),
  account: a => `${plural(a.count, "операция", "операции", "операций")}: получил ${money(a.received)}, отправил ${money(a.sent)}.${a.shop ? " Похож на магазин или сервис." : ""}`,
};

const step = (t, i, all) => `<li><a class="${t.id === state.current.id ? "here" : ""}" href="${esc(link("tx", t.id))}" data-part="${esc(t.id)}">
  <time>${clock(t)}${i && all[i - 1].time.slice(0, 10) === t.time.slice(0, 10) ? "" : `<small>${day(t.time)}</small>`}</time>
  <span><b>${money(t.amount)}</b> ${esc(t.from)} → ${esc(t.to)}${t.score ? `<small>${esc(t.reasons[0])}</small>` : ""}</span><i class="dot ${t.level}"></i><i class="go">›</i></a></li>`;
const caseRow = c => `<li><a href="${esc(link("case", c.id))}" data-part="${esc(c.id)}"><time>${clock({ time: c.start })}<small>${day(c.start)}</small></time>
  <span><b>${esc(c.title)}</b><small>${esc(state.data.guide[c.rule].name)}</small></span><i class="dot ${c.level}"></i><i class="go">›</i></a></li>`;

export function drawStory(back) {
  const { kind, object } = state.current, title = titleOf(kind, object);
  document.title = `${title}, SafetyTrace`;  // так же называется файл отчёта в PDF
  $("#print-head").textContent = `Отчёт SafetyTrace, файл ${state.data.name}. Это подсказка для проверки, а не обвинение.`;
  $("#back").hidden = !back; $("#back").textContent = `← Назад: ${back || ""}`;
  $("#graph-title").textContent = title;
  $("#graph-note").textContent = NOTES[kind](object);

  $("#story").innerHTML = parts(kind, object).filter(([, rows]) => rows.length).map(([name, rows]) => {
    const rest = rows.length > 60 ? `<details><summary class="button small">Показать ещё ${rows.length - 60}</summary><ol>${rows.slice(60).join("")}</ol></details>` : "";
    return `<h3>${name}</h3><ol>${rows.slice(0, 60).join("")}</ol>${rest}`;
  }).join("");
  $("#story").scrollTop = 0;
}

function parts(kind, object) {
  if (kind === "group") return [["Случаи этой группы", object.cases.map(i => caseRow(state.cases[i]))]];
  const inTime = list => [...list].sort((a, b) => a.time.localeCompare(b.time)).map(step);
  if (kind === "account") {
    const all = state.data.transactions.filter(t => t.from === object.id || t.to === object.id);
    return [["Подозрительные операции", inTime(all.filter(t => t.score >= 40))], ["Обычные операции", inTime(all.filter(t => t.score < 40))]];
  }
  const inside = kind === "case" ? object : state.cases[object.cases[0]];
  return [["Как это было", inTime((inside ? [...inside.related, ...inside.tx] : [object.id]).map(i => state.tx[i]))]];
}
