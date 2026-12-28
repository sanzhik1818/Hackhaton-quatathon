// Общие данные и мелкие помощники. Все оценки считает Python, здесь только показ.
import { inBrowser, request } from "./server.js";

export const state = { data: null, tx: {}, cases: {}, groups: {}, current: null, hops: 1, everyone: false };

export const $ = selector => document.querySelector(selector);
export const $$ = selector => document.querySelectorAll(selector);
export const esc = value => String(value).replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
export const capital = text => text[0].toUpperCase() + text.slice(1);
export const number = value => Math.round(value).toLocaleString("ru-RU");
export const money = value => number(value) + "\u00a0₸";
export const percent = part => Math.round(part * 100) + "%";

const MONTHS = ["января", "февраля", "марта", "апреля", "мая", "июня", "июля", "августа", "сентября", "октября", "ноября", "декабря"];
export const day = text => `${Number(text.slice(8, 10))}\u00a0${MONTHS[Number(text.slice(5, 7)) - 1]}`;
export const time = text => `${text.slice(8, 10)}.${text.slice(5, 7)}.${text.slice(0, 4)} ${text.slice(11, 16)}`;

export function plural(n, one, few, many) {
  const last = n % 10, two = n % 100;
  const word = last === 1 && two !== 11 ? one : last > 1 && last < 5 && (two < 12 || two > 14) ? few : many;
  return `${number(n)}\u00a0${word}`;
}

export const LEVEL = { high: "высокий риск", medium: "средний риск", low: "низкий риск" };
export const VICTIM = "возможно, пострадавший";  // подпись счёта, у владельца которого могли украсть деньги
export const CHANNEL = { mobile: "телефон", card: "карта", web: "сайт", atm: "банкомат" };

// Ссылка на любой объект: страница откроет его и запомнит для кнопки «Назад»
export const link = (kind, id) => `#${kind}/${encodeURIComponent(id)}`;

export function find(kind, id) {
  const all = { case: state.cases, group: state.groups, tx: state.tx, account: state.data.accounts }[kind];
  return all && Object.hasOwn(all, id) ? all[id] : undefined;
}

// Решения и заметки хранятся в этом браузере и никуда не отправляются
export const STATUS = {
  check: { ask: "Отметить для проверки", done: "На проверке" },
  colleague: { ask: "Передать коллеге", done: "Передано коллеге" },
  fine: { ask: "Обычная операция", done: "Обычная операция" },
};
const KEY = "trace-lite-decisions";
let unsaved = null;  // браузер запретил сохранять: решения живут до закрытия страницы
export const decisions = {
  all() { if (unsaved) return unsaved; try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } },
  get(kind, id) { return this.all()[`${state.data.id}/${kind}/${id}`] || { status: "", note: "" }; },
  set(kind, id, changes) {
    const all = this.all(), key = `${state.data.id}/${kind}/${id}`, next = { ...this.get(kind, id), ...changes };
    if (next.status || next.note) all[key] = next; else delete all[key];
    try { localStorage.setItem(KEY, JSON.stringify(all)); } catch { unsaved = all; }
  },
};

export async function api(path, options) {
  let response;
  try { response = await request(path, options); }
  catch { throw new Error(inBrowser ? "Программа не запустилась. Проверьте интернет и обновите страницу." : "Программа не отвечает. Проверьте, что окно запуска открыто."); }
  const answer = await response.json().catch(() => ({ error: "Программа вернула непонятный ответ." }));
  if (!response.ok) throw Object.assign(new Error(answer.error), { code: response.status });
  return answer;
}

// Сообщение вверху: high — ошибка, medium — предупреждение, low — всё хорошо (исчезает само), wait — подождите
export function message(text, color = "high") {
  const box = $("#message");
  box.hidden = !text; box.className = `signal ${color}`;
  box.querySelector("i").textContent = { low: "✓", wait: "…" }[color] || "!";
  box.querySelector("span").textContent = text;
  clearTimeout(message.timer);
  if (color === "low") message.timer = setTimeout(() => { box.hidden = true; }, 6000);
}

// Мягкое появление по очереди. Меняется только вид, поэтому данные на экране верны в любой момент
export function appear(boxes, gap = 45, from = "translateY(7px)") {
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) return;
  [...boxes].slice(0, 12).forEach((box, i) => box.animate([{ opacity: 0, transform: from }, { opacity: 1, transform: "none" }], { duration: 300, delay: i * gap, easing: "cubic-bezier(.2, .8, .3, 1)", fill: "backwards" }));
}

// Перед печатью всё появляется сразу
addEventListener("beforeprint", () => { for (const a of document.getAnimations()) if (a.effect.getTiming().iterations === 1) a.finish(); });

// Причина на экране: красный — важно, жёлтый — предупреждение, зелёный — хорошо
export const signal = (text, color) => `<li class="signal ${color}"><i aria-hidden="true">${color === "low" ? "✓" : "!"}</i><span>${esc(capital(text))}</span></li>`;

// Показывает длинный список частями: следующая часть появляется при прокрутке
export function lazyList(box, draw, size) {
  let items = [], shown = 0;
  const end = document.createElement(box.tagName === "TBODY" ? "tr" : "li");
  end.className = "end"; end.setAttribute("aria-hidden", "true");
  const more = () => {
    end.remove();
    box.insertAdjacentHTML("beforeend", items.slice(shown, shown + size).map(draw).join(""));
    shown += size;
    if (shown < items.length) box.append(end);
  };
  new IntersectionObserver(seen => seen.some(s => s.isIntersecting) && more(), { root: box.closest(".scroll, #list"), rootMargin: "400px" }).observe(end);
  return next => { items = next; shown = 0; box.textContent = ""; more(); };
}
