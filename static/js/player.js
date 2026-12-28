// Показ по шагам: один проигрыватель для всех рисунков.
// Рисунок помечает полосы номером шага (data-step), а счета моментом появления (data-appear).
// Позиция 2.5 значит, что третий перевод дошёл до середины, поэтому ползунок двигает деньги плавно в обе стороны.
import { $, $$ } from "./common.js";

const FLOW = 0.8;  // следующий перевод начинается чуть раньше, чем закончился предыдущий: деньги текут без остановок
export const startOf = step => step * FLOW;
const smooth = (x, from, to) => (1 - Math.cos(Math.PI * Math.min(1, Math.max(0, (x - from) / (to - from))))) / 2;
const put = (box, text) => { if (box.textContent !== text) box.textContent = text; };
const still = matchMedia("(prefers-reduced-motion: reduce)");
const clock = () => position / steps.length * (startOf(steps.length - 1) + 1);  // время рисунка: последний перевод заканчивается вместе с ползунком
let steps = [], parts = [], position = 0, mode = "", frame = 0, timer = 0;  // mode: "" стоит, "intro" рисунок появляется, "play" показ по шагам

// steps: [{ text: "что происходит", rows: [какие строки рассказа подсветить] }]
export function load(next) {
  stop();
  steps = next; position = 0;
  $("#progress").max = steps.length;
  $("#progress").style.setProperty("--n", steps.length);
  $("#progress").classList.toggle("many", steps.length > 30);
  collect();
  if (still.matches || document.hidden) { position = steps.length; show(); } else run("intro", Math.max(1000, 90 * steps.length) / steps.length);
}

// Вызывается после каждой перерисовки: находит новые полосы и счета
export function collect() {
  parts = [...$$("#graph [data-step]")].map(box => {
    const at = startOf(Number(box.dataset.step)), line = box.querySelector(".line, .fill"), rest = [...box.children].filter(e => e !== line && e.tagName !== "title");
    return now => {
      const p = smooth(now, at, at + 1);
      box.style.visibility = p ? "" : "hidden";
      if (line.matches(".fill")) line.style.transform = `scaleX(${p})`; else line.style.strokeDashoffset = 1 - p;
      for (const e of rest) e.style.opacity = smooth(p, 0.7, 1);
    };
  });
  for (const box of $$("#graph [data-appear]")) {
    const at = Number(box.dataset.appear), square = box.querySelector("rect");
    parts.push(now => {
      box.style.opacity = 0.12 + 0.88 * smooth(now, at, at + 0.35);
      // Деньги дошли: квадрат вырастает, чуть больше нужного, и встаёт на место
      if (square) square.style.transform = `scale(${0.8 + 0.2 * smooth(now, at, at + 0.35) + 0.12 * Math.sin(Math.PI * Math.min(1, Math.max(0, (now - at) / 0.6)))})`;
    });
  }
  show();
}

function show() {
  const done = position >= steps.length, now = done || mode === "intro" ? null : steps[Math.floor(position)], bar = $("#progress");
  $("#graph").classList.toggle("drawing", !done);
  if (done) for (const e of $$("#graph [style]")) for (const name of ["opacity", "visibility", "transform", "stroke-dashoffset"]) e.style.removeProperty(name);
  else { const time = clock(); for (const part of parts) part(time); }
  if (mode !== "intro") { bar.value = position; bar.style.setProperty("--part", `${100 * position / (steps.length || 1)}%`); }
  put($("#step"), now ? `Шаг ${steps.indexOf(now) + 1} из ${steps.length}. ${now.text}` : "Нажмите кнопку или тяните ползунок: деньги пойдут по шагам.");
  $("#step").classList.toggle("now", Boolean(now));
  for (const row of $$("#story [data-part]")) now?.rows.includes(row.dataset.part) ? row.setAttribute("aria-current", "step") : row.removeAttribute("aria-current");
  put($("#play"), mode === "play" ? "❚❚ Пауза" : now ? "▶ Продолжить" : "▶ Показать по шагам");
}

// Кадры выдаёт браузер. Если окно закрыто другим или вкладка в фоне, кадров нет, тогда показ ведёт таймер:
// рисунок не застывает на середине и заканчивается вовремя
function next(tick) { halt(); frame = requestAnimationFrame(tick); timer = setTimeout(tick, 200); }
function halt() { cancelAnimationFrame(frame); clearTimeout(timer); }

function run(kind, pace, target = steps.length) {
  mode = kind;
  let last = performance.now();
  const way = Math.sign(target - position), tick = (time = performance.now()) => {
    position += way * Math.max(0, time - last) / pace;
    last = Math.max(last, time);
    const arrived = way * (target - position) <= 0;
    if (arrived) { halt(); position = target; mode = ""; }
    show();
    if (!arrived) next(tick);
  };
  next(tick);
}

function stop() { halt(); mode = ""; }

export function toggle() {
  if (mode === "play") { stop(); return show(); }
  if (mode === "intro" || position >= steps.length) position = 0;
  $("#graph").scrollIntoView({ block: "nearest", behavior: "smooth" });
  if (still.matches) { position = Math.min(steps.length, Math.floor(position) + 1); return show(); }  // без движения: по одному шагу за нажатие
  run("play", Math.max(450, Math.min(1400, 15000 / steps.length)));
}

export function finish() { stop(); position = steps.length; show(); }  // например, перед печатью

export function listen() {
  const bar = $("#progress");
  bar.addEventListener("input", () => { stop(); position = Number(bar.value); show(); });
  bar.addEventListener("keydown", event => {
    const next = { ArrowRight: Math.floor(position + 1.001), ArrowUp: Math.floor(position + 1.001), ArrowLeft: Math.ceil(position - 1.001), ArrowDown: Math.ceil(position - 1.001), Home: 0, End: steps.length }[event.key];
    if (next === undefined) return;
    event.preventDefault();
    run("play", 500, Math.max(0, Math.min(steps.length, next)));
  });
  addEventListener("beforeprint", finish);
}
