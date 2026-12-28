// Правая колонка: насколько это опасно, почему, решение аналитика и отчёт.
import { $, $$, CHANNEL, LEVEL, STATUS, VICTIM, api, appear, capital, decisions, esc, link, message, plural, signal, state } from "./common.js";

const CASES = ["случай", "случая", "случаев"];
const lower = text => text[0].toLowerCase() + text.slice(1);
const block = (title, body) => body ? `<section><h3>${title}</h3>${body}</section>` : "";
const list = (items, tag) => `<${tag}>${items.map(i => `<li>${esc(i)}</li>`).join("")}</${tag}>`;
const signals = (texts, colors) => `<ul class="signals">${texts.map((t, i) => signal(t, colors[i])).join("")}</ul>`;
const inCases = ids => ids.length ? `<ul class="rows">${ids.map(i => state.cases[i]).map(c => `<li><a href="${esc(link("case", c.id))}"><span>${esc(c.title)}</span><b class="tag ${c.level}">${c.score}</b><i class="go">›</i></a></li>`).join("")}</ul>` : "";

const CARDS = {
  case(c) {
    const guide = state.data.guide[c.rule];
    return {
      name: guide.name, own: c.own,
      why: signals([guide.meaning, ...c.reasons, `Обычное объяснение: ${lower(guide.ordinary)}`], [c.level, ...c.colors, "low"]),
      more: block("Что проверить", list(guide.steps, "ol")),
    };
  },
  group: g => ({
    name: `${plural(g.cases.length, ...CASES)}, связанных между собой`,
    why: signals([`Общих счетов: ${g.links.length}. Они участвуют сразу в нескольких случаях.`, "Обычное объяснение: семья или коллеги, которые часто переводят деньги друг другу."], [g.level, "low"]),
    more: block("Что проверить", list(["Начните с общих счетов: они важнее всего.", "Откройте каждый случай и проверьте его по шагам.", "Сравните владельцев: телефон, адрес, дата открытия счёта."], "ol"))
      + block("Общие счета", `<ul class="rows">${g.links.map(a => `<li><a href="${esc(link("account", a))}"><span>${esc(a)}, ${plural(state.data.accounts[a].cases.length, ...CASES)}</span><b class="tag ${state.data.accounts[a].level}">${state.data.accounts[a].score}</b><i class="go">›</i></a></li>`).join("")}</ul>`),
  }),
  tx: t => ({
    name: `Операция ${t.id}`, why: signals(t.reasons, t.colors),
    more: block("Подробности", `<dl class="facts"><dt>Откуда</dt><dd><a class="pill" href="${esc(link("account", t.from))}">${esc(t.from)}</a>, счёту ${t.age} дн.</dd>
      <dt>Куда</dt><dd><a class="pill" href="${esc(link("account", t.to))}">${esc(t.to)}</a></dd><dt>Способ</dt><dd>${esc(CHANNEL[t.channel] || t.channel)}</dd><dt>Город</dt><dd>${esc(t.city)}</dd></dl>`)
      + block("Входит в случаи", inCases(t.cases)),
  }),
  account: a => ({
    name: a.victim ? capital(VICTIM) : a.cases.length ? `Участвует в случаях: ${a.cases.length}` : "В подозрительных случаях не участвует",
    why: a.victim ? signals([`${capital(a.victim)}. Сначала поговорите с владельцем.`, ...a.reasons], ["medium", ...a.colors]) : signals(a.reasons, a.colors),
    more: block("Участвует в случаях", inCases(a.cases)),
  }),
};

export function drawCard() {
  const { kind, id, object } = state.current, card = CARDS[kind](object), { note } = decisions.get(kind, id);
  const report = `api/files/${state.data.id}/report.csv?${kind === "account" ? "account" : "case"}=${encodeURIComponent(id)}`;
  $("#card").innerHTML = `
    <div class="info">
    <div class="risk ${object.level}"><b>${object.score}</b><span>${capital(LEVEL[object.level])}<small>из 100 баллов</small></span></div>
    <p class="kind">${esc(card.name)}${card.own ? ' <span class="own">свой признак</span>' : ""}</p>
    ${block("Почему", card.why)}
    <p class="print-only" id="decision-text"></p>
    ${kind === "account" ? '<button type="button" class="button wide" id="explain">Объясни этот счёт</button><div id="answer" aria-live="polite" hidden></div>' : ""}
    ${card.more}
    ${kind === "tx" ? "" : `<section class="report"><h3>Отчёт</h3><form method="post" action="${esc(report)}"><input type="hidden" name="status"><input type="hidden" name="note">
      <button class="button">Таблица CSV</button><button type="button" class="button" id="print">Документ PDF</button></form></section>`}
    </div>
    <section class="decision"><h3>Ваше решение</h3><div class="choices">${Object.keys(STATUS).map(s => `<button type="button" class="button" data-status="${s}"></button>`).join("")}</div>
      <textarea id="note" rows="1" placeholder="Заметка: что вы узнали" aria-label="Заметка">${esc(note)}</textarea></section>`;
  drawDecision();
}

function drawDecision() {
  const { status, note } = decisions.get(state.current.kind, state.current.id);
  $$("[data-status]").forEach(b => {
    const on = b.dataset.status === status;
    b.setAttribute("aria-pressed", on);
    b.textContent = on ? `✓ ${STATUS[b.dataset.status].done}` : STATUS[b.dataset.status].ask;
  });
  const words = [status && `Решение: ${lower(STATUS[status].done)}.`, note && `Заметка: ${note}`].filter(Boolean).join(" ");
  $("#decision-text").textContent = words;
  const form = $("#card form");
  if (form) { form.elements.status.value = status ? STATUS[status].done : ""; form.elements.note.value = note; }
}

// Повторное нажатие на ту же кнопку отменяет решение
export function decide(changes) {
  const { kind, id } = state.current;
  if (changes.status && changes.status === decisions.get(kind, id).status) changes = { status: "" };
  decisions.set(kind, id, changes);
  drawDecision();
  if (changes.status) appear($$(`[data-status=${changes.status}]`), 0, "scale(.92)");
}

export async function explain() {
  const button = $("#explain"), box = $("#answer");
  button.disabled = true; button.textContent = "Пишу справку…";
  try {
    const answer = await api(`api/files/${state.data.id}/explain?account=${encodeURIComponent(state.current.id)}`, { method: "POST" });
    box.innerHTML = `<b>Черновик для аналитика</b>${answer.text.split(/\n+/).map(p => `<p>${esc(p)}</p>`).join("")}<small>Источник: ${esc(answer.source)}. ${esc(answer.note)}</small>`;
    box.hidden = false;
    appear(box.children);
  } catch (error) { message(error.message); }
  button.disabled = false; button.textContent = "Объясни этот счёт";
}
