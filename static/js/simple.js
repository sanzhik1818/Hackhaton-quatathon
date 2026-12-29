// Два вида сайта. «Просто»: светлый рабочий стол в три шага. «Подробно»: тёмный, с «Обзором» и графиками.
// Данные, оценки и решения общие, меняется только файл оформления и набор разделов.
import { $$ } from "./common.js";

const KEY = "trace-lite-mode", root = document.documentElement;

export const isSimple = () => root.dataset.mode === "simple";
export function setMode(mode) {
  root.dataset.mode = mode === "simple" ? "simple" : "full";
  $$("link[data-look]").forEach(l => { l.media = l.dataset.look === root.dataset.mode ? "all" : "not all"; });
  $$("button[data-mode]").forEach(b => b.setAttribute("aria-pressed", b.dataset.mode === root.dataset.mode));
  try { localStorage.setItem(KEY, root.dataset.mode); } catch { /* вид живёт до закрытия страницы */ }
}
export function restoreMode() {
  let saved = "";
  try { saved = localStorage.getItem(KEY); } catch { /* простой вид по умолчанию */ }
  setMode(saved || "simple");
}
