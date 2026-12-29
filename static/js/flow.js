// Рисунки, понятные без подготовки. Чем толще полоса, тем больше сумма.
// Идею потока денег предложил Санжар.
// Ширину рисунок получает от страницы, а высоту выбирает сам, поэтому подписи всегда крупные.
import { LEVEL, VICTIM, day, esc, link, money, number, plural, state } from "./common.js";
import { startOf } from "./player.js";

const BOX = 46, GAP = 3;  // сторона квадрата счёта и просвет между полосами
const pen = document.createElement("canvas").getContext("2d");
const textWidth = text => { pen.font = '600 13px "Segoe UI", system-ui, sans-serif'; return pen.measureText(text).width; };
const sum = list => list.reduce((total, l) => total + l.amount, 0);
const picture = (W, H, label, body) => `<svg viewBox="0 0 ${W} ${H}" role="group" aria-label="${label}">${body}</svg>`;
const text = (kind, x, y, value) => `<text class="${kind}" x="${x}" y="${y}">${esc(value)}</text>`;

// ---- Общие части ----
// Счёт виден с начала своего первого перевода или с момента, когда до него дошли деньги
function setAppear(nodes, links) {
  for (const n of nodes) n.appear = Math.min(...links.map(l => l.from === n.key ? startOf(l.step) - 0.35 : l.to === n.key ? startOf(l.step) + 0.6 : Infinity));
}

function drawNode(n, labels) {
  const shape = `<rect x="${n.x - BOX / 2}" y="${n.y - n.h / 2}" width="${BOX}" height="${n.h}" rx="10"/>${text("in", n.x, n.y + 6, n.id ? n.score : "+" + n.count)}`;
  if (!n.id) return `<g class="node pack" role="button" tabindex="0" data-appear="${n.appear}"><title>Показать эти счета по отдельности</title>${shape}${labels}</g>`;
  return `<a class="node ${n.level} ${n.quiet ? "quiet" : ""}" href="${esc(link("account", n.id))}" data-appear="${n.appear}" aria-label="Счёт ${esc(n.id)}, ${LEVEL[n.level]}, ${n.score} из 100${n.victim ? `, ${VICTIM}` : ""}">
    <title>${esc(n.id)}: ${LEVEL[n.level]}, ${n.score} из 100${n.victim ? `, ${VICTIM}` : ""}. ${esc(state.data.accounts[n.id].reasons[0])}</title>${shape}${labels}</a>`;
}

function drawBand(l, path, width, tip, labels) {
  return `<g class="band ${l.hot ? "hot" : ""} ${l.dim ? "dim" : ""}" role="button" tabindex="0" data-tx="${esc(JSON.stringify(l.tx))}" data-step="${l.step}" style="--i:${l.step}">
    <title>${esc(l.title)}: ${money(l.amount)}${l.tx.length > 1 ? `, ${plural(l.tx.length, "перевод", "перевода", "переводов")}` : ""}. Нажмите, чтобы открыть</title>
    <path class="line" pathLength="1" d="${path}" stroke-width="${width}"/>${tip}${labels}</g>`;
}

// Направление денег: галочка внутри толстой полосы или наконечник у тонкой
const arrow = (x, y, width, angle = 0) => width >= 14
  ? `<path class="tip" transform="translate(${x} ${y}) rotate(${angle})" d="M-4 ${-width * 0.24}L3 0L-4 ${width * 0.24}"/>`
  : `<path class="head" transform="translate(${x} ${y}) rotate(${angle})" d="M-3 -7L9 0L-3 7Z"/>`;

const packName = n => n.kind === "shop" ? plural(n.count, "магазин", "магазина", "магазинов") : `ещё ${plural(n.count, "счёт", "счёта", "счетов")}`;
const packRole = n => n.kind === "shop" ? "покупки" : n.risky ? "есть рискованные" : "обычные переводы";
const nodeName = n => n.id ? (n.id.length > 14 ? n.id.slice(0, 13) + "…" : n.id) : packName(n);
const HEADS = { "-2": "ещё раньше", "-1": "кто прислал", 0: "этот счёт", 1: "кому отправил", 2: "куда дальше" };

// ---- Деньги идут слева направо ----
// compact: картинка связей счёта, где подпись занимает одну строку, а сумма стоит рядом с номером
export function drawFlow({ nodes, links, compact }, W) {
  setAppear(nodes, links);
  const by = Object.fromEntries(nodes.map(n => [n.key, n])), narrow = W < 540;
  const layers = [...new Set(nodes.map(n => n.column))].sort((a, b) => a - b).map(c => nodes.filter(n => n.column === c)), last = layers.length - 1;
  const victim = n => !n.victim ? [] : compact && !narrow ? [VICTIM] : VICTIM.split(" ");  // рядом с соседями подпись в две строки
  const into = n => links.filter(l => l.to === n.key), from = n => links.filter(l => l.from === n.key);
  // Самый большой поток получает фиксированную толщину, остальные рисуем в той же пропорции
  const row = layers.every(l => l.length === 1) && links.length < nodes.length;
  const scale = (row ? 76 : compact ? 96 : 120) / Math.max(...nodes.map(n => Math.max(sum(into(n)), sum(from(n)))));
  const thick = l => Math.max(3, l.amount * scale), stack = list => list.reduce((h, l) => h + thick(l), GAP * (list.length - 1));
  if (narrow && row && last > 2) return drawDown(nodes, links, l => thick(l) / 2, W);

  // Подпись: сбоку от длинной крайней колонки, в одну строку под счётом или в две-три строки под счётом
  const crowd = layers.map(l => l.length > 4), aside = layers.map((_, i) => crowd[i] && W >= 430 && last < 3 && (i === 0 || i === last)), long = layers.map((l, i) => aside[i] && !narrow && l.length > 6);
  const short = n => !aside[n.layer] && (crowd[n.layer] || (compact && n.sum));
  const details = n => { if (n.sum) return n.sum; const own = into(n).concat(from(n)); return money(sum(own)) + (own.length === 1 && own[0].when ? `, ${own[0].when}` : ""); };
  layers.forEach((layer, i) => layer.forEach(n => { n.layer = i; n.h = Math.max(long[i] ? 24 : crowd[i] ? 32 : compact ? 38 : BOX, stack(into(n)), stack(from(n))); }));
  const space = i => long[i] ? 6 : aside[i] ? 9 : crowd[i] || compact ? 27 : 56, height = i => layers[i].reduce((h, n) => h + n.h, space(i) * (layers[i].length - 1));
  // Все колонки стоят по одной линии, сверху и снизу оставляем место для подписей
  const above = Math.max(...layers.map((_, i) => height(i) / 2 + (aside[i] ? 6 : 26))) + (compact ? 28 : 0);
  const below = Math.max(...layers.map((l, i) => height(i) / 2 + (aside[i] ? 6 : crowd[i] || (compact && l[0].sum) ? 26 : l.some(n => victim(n).length > 1) ? 92 : 62)));
  const spare = Math.max(0, 200 - above - below) / 2, middle = above + spare, H = above + below + 2 * spare;
  const labelWidth = n => long[n.layer] || short(n) ? textWidth(`${nodeName(n)}  ${details(n)}`) : Math.max(textWidth(nodeName(n)), textWidth(aside[n.layer] ? details(n) : n.role || ""), ...(aside[n.layer] ? [] : victim(n).map(textWidth)));
  const margin = i => (aside[i] ? BOX / 2 + 22 : 0) + Math.max(44, ...layers[i].map(n => labelWidth(n) / (aside[i] ? 1 : 2) + 6));
  const left = margin(0), right = margin(last);
  W = Math.max(W, left + right + last * (compact ? 104 : 92));  // если не хватает ширины, рисунок уменьшается целиком
  const step = Math.min(270, (W - left - right) / (last || 1)), start = (W - left - right - step * last) / 2 + left;
  layers.forEach((layer, i) => {
    let y = middle - height(i) / 2;
    for (const n of layer) { n.x = start + i * step; n.y = y + n.h / 2; y += n.h + space(i); }
  });

  // Полосы у счёта ложатся друг на друга в том же порядке, в каком стоят счета на другом конце
  const ends = new Map(links.map(l => [l, {}]));
  for (const n of nodes) for (const [side, list, other] of [["b", into(n), "from"], ["a", from(n), "to"]]) {
    let y = n.y - stack(list) / 2;
    for (const l of [...list].sort((p, q) => by[p[other]].y - by[q[other]].y)) { ends.get(l)[side] = y + thick(l) / 2; y += thick(l) + GAP; }
  }

  const isTwin = l => links.filter(o => o.from === l.from && o.to === l.to).length > 1;
  // На изогнутой полосе текст не поместится, поэтому сумму пишем у счёта
  const isBent = l => !isTwin(l) && (from(by[l.from]).length > 1 || into(by[l.to]).length > 1 || Math.abs(ends.get(l).a - ends.get(l).b) > 6);
  const bands = [...links].sort((a, b) => a.hot - b.hot).map(l => {
    const a = by[l.from], b = by[l.to], x0 = a.x + BOX / 2, x1 = b.x - BOX / 2, { a: y0, b: y1 } = ends.get(l), w = thick(l), bend = (x1 - x0) / 2;
    const x = (x0 + x1) / 2, y = (y0 + y1) / 2, twins = isTwin(l), room = x1 - x0 - 32;
    const calm = !compact && !crowd[a.layer] && !crowd[b.layer] && !isBent(l), full = money(l.amount) + (twins && l.when ? `, ${l.when}` : "");
    const amount = textWidth(full) <= room ? full : money(l.amount), inside = calm && w >= 20 && room >= textWidth(amount);
    let labels = "";
    if (inside) labels += text("sum inside", x - 5, y + 5, amount);
    else if (calm && !twins) labels += text("sum", x, y - w / 2 - 8, amount);
    if (calm && !twins && l.when) labels += text("soft", x, y + w / 2 + 16, l.when);
    // Полоса заходит под квадраты счетов, поэтому поток выглядит непрерывным
    return drawBand(l, `M${a.x} ${y0}H${x0}C${x0 + bend} ${y0} ${x1 - bend} ${y1} ${x1} ${y1}H${b.x}`, w, arrow(x1 - 12, y1, w), labels);
  });

  const boxes = nodes.map(n => {
    const i = n.layer, ins = into(n), outs = from(n), side = i === last ? "start" : "end", x = n.x + (i === last ? 1 : -1) * (BOX / 2 + 9), under = n.y + n.h / 2;
    const line = (kind, px, py) => `<text class="id ${kind}" x="${px}" y="${py}">${esc(nodeName(n))} <tspan class="soft">${esc(details(n))}</tspan></text>`;
    if (long[i]) return drawNode(n, line(side, x, n.y + 5));
    if (aside[i]) return drawNode(n, text(`id ${side}`, x, n.y - 1, nodeName(n)) + text(`soft ${side}`, x, n.y + 14, details(n)));
    if (short(n)) return drawNode(n, line("small", n.x, under + 16));
    const bent = !compact && ins.concat(outs).some(isBent) && ins.length < 2 && outs.length < 2;
    const lines = [n.id ? n.role : packRole(n), ...victim(n), bent && !(narrow && n.kept) ? (ins.length && outs.length ? `${number(ins[0].amount)} → ${money(outs[0].amount)}` : details(n)) : n.kept].filter(Boolean);
    return drawNode(n, text("id", n.x, under + 18, nodeName(n)) + lines.map((words, k) => text("soft", n.x, under + 34 + 15 * k, words)).join(""));
  });
  const heads = compact ? layers.map(l => text("column", l[0].x, 14, HEADS[l[0].column])).join("") : "";
  return picture(W, H, "Путь денег слева направо", bands.join("") + boxes.join("") + heads);
}

// Длинная цепочка на узком экране идёт сверху вниз
function drawDown(nodes, links, thick, W) {
  const x = 32, step = 96, y = i => 32 + i * step;
  nodes = [...nodes].sort((a, b) => a.column - b.column);
  nodes.forEach((n, i) => { n.x = x; n.y = y(i); n.h = BOX; });
  const bands = links.map((l, i) => drawBand(l, `M${x} ${y(i)}V${y(i + 1)}`, thick(l), arrow(x, y(i) + step / 2, thick(l), 90),
    text("sum start", x + 34, y(i) + step / 2 + 5, money(l.amount)) + text("soft start", x + 46 + textWidth(money(l.amount)), y(i) + step / 2 + 5, l.when)));
  const boxes = nodes.map(n => drawNode(n, text("id start", x + 34, n.y - 2, nodeName(n)) + text("soft start", x + 34, n.y + 15, [n.role, n.victim && VICTIM, n.kept].filter(Boolean).join(", "))));
  return picture(W, y(nodes.length - 1) + 32, "Путь денег сверху вниз", bands.join("") + boxes.join(""));
}

// ---- Деньги вернулись по кругу ----
export function drawRing({ nodes, links, back }, W) {
  setAppear(nodes, links);
  nodes[0].appear = -0.35;
  const narrow = W < 540, H = 326;
  W = Math.max(W, 500);
  const cx = W / 2, cy = H / 2, rx = Math.min(W / 2 - 105, 280), ry = 130, most = Math.max(...links.map(l => l.amount));
  const angle = i => -Math.PI / 2 + 2 * Math.PI * i / nodes.length, spot = (t, far = 0) => [cx + (rx + far) * Math.cos(t), cy + (ry + far) * Math.sin(t)];
  nodes.forEach((n, i) => { [n.x, n.y] = spot(angle(i)); n.h = BOX; });
  const bands = links.map((l, i) => {
    const [ax, ay] = spot(angle(i)), [bx, by] = spot(angle(i + 1)), middle = angle(i + 0.5), w = Math.max(14, 30 * l.amount / most);
    const [mx, my] = spot(middle), [tx, ty] = spot(middle, w / 2 + 12), side = Math.cos(middle) > 0.2 ? "start" : Math.cos(middle) < -0.2 ? "end" : "";
    const turn = Math.atan2(ry * Math.cos(middle), -rx * Math.sin(middle)) * 180 / Math.PI;
    return drawBand(l, `M${ax} ${ay}A${rx} ${ry} 0 0 1 ${bx} ${by}`, w, arrow(mx, my, w, turn), text(`sum ${side}`, tx, ty, money(l.amount)) + text(`soft ${side}`, tx, ty + 16, l.when));
  });
  const boxes = nodes.map(n => {
    const dx = cx - n.x, side = Math.abs(dx) > 40 ? (dx > 0 ? "start" : "end") : "", x = n.x + (side ? Math.sign(dx) * (BOX / 2 + 11) : 0);
    const y = side ? n.y : n.y < cy ? n.y + BOX / 2 + 19 : n.y - BOX / 2 - 25;
    return drawNode(n, text(`id ${side}`, x, narrow && side ? y + 5 : y, n.id) + (narrow && side ? "" : text(`soft ${side}`, x, y + 16, n.role)));
  });
  return picture(W, H, "Деньги прошли по кругу", bands.join("") + boxes.join("")
    + `<g data-appear="${startOf(links.length - 1) + 0.65}">${text("huge", cx, cy + 4, back)}${text("soft", cx, cy + 22, "вернулось")}</g>`);
}

// ---- Одна сумма среди обычных операций счёта ----
export function drawCompare(rows, main, W) {
  const step = 36, H = step * rows.length + 20, most = Math.max(...rows.map(t => t.amount)), room = W - 210;
  return picture(W, H, "Операции счёта для сравнения", rows.map((t, i) => {
    const y = 10 + step * (i + 0.5), length = Math.max(4, room * t.amount / most), own = t.id === main.id;
    return `<a class="bar ${own ? t.level : ""}" href="${esc(link("tx", t.id))}" data-step="${i}"><title>${esc(t.id)}, ${money(t.amount)}</title>
      <rect class="fill" x="96" y="${y - 12}" width="${length}" height="24" rx="6"/>${text("soft end", 84, y + 4, day(t.time))}
      ${text(own ? "sum start" : "soft start", 105 + length, y + 5, money(t.amount))}</a>`;
  }).join(""));
}

// ---- Две покупки одной картой ----
export function drawCities(first, second, bad, note, W) {
  const H = 190;
  W = Math.max(W, 500);
  const wide = Math.min(210, W * 0.3), y = H / 2 - 62, [far, soon] = note.split(" за ");
  const shop = (t, x, appear) => `<a class="city ${t.id === bad ? "high" : ""}" href="${esc(link("tx", t.id))}" data-appear="${appear}"><title>${esc(t.id)}</title>
    <rect x="${x}" y="${y}" width="${wide}" height="124" rx="14"/><text class="place" x="${x + wide / 2}" y="${y + 38}" style="font-size:${Math.min(20, 13 * (wide - 16) / textWidth(t.city))}px">${esc(t.city)}</text>
    ${text("sum", x + wide / 2, y + 64, money(t.amount))}${text("soft", x + wide / 2, y + 84, `${day(t.time)}, ${t.time.slice(11, 16)}`)}
    ${text("soft", x + wide / 2, y + 104, t.id === bad ? "подозрительная оплата" : "обычная оплата")}</a>`;
  const x0 = (W - Math.min(W, 760)) / 2 + 10, x1 = W - x0 - wide;
  return picture(W, H, "Две оплаты одной картой", `<g class="band hot" data-step="1"><path class="line" pathLength="1" stroke-width="5" d="M${x0 + wide + 10} ${H / 2}H${x1 - 18}"/>
    <path class="head" transform="translate(${x1 - 18} ${H / 2})" d="M-3 -8L11 0L-3 8Z"/>${text("place", W / 2, H / 2 - 16, far)}${text("soft", W / 2, H / 2 + 24, `за ${soon}`)}</g>
    ${shop(first, x0, 0)}${shop(second, x1, startOf(2))}`);
}
