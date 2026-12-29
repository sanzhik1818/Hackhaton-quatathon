// Центр экрана: что произошло. Выбирает рисунок для открытого объекта и показывает его по шагам.
import { $, LEVEL, api, day, esc, find, link, money, percent, plural, state } from "./common.js";
import { drawCities, drawCompare, drawFlow, drawRing } from "./flow.js";
import { isSimple } from "./simple.js";
import { collect, load, startOf } from "./player.js";

const MAX_GROUP = 60;
let draw = () => "", turn = 0, width = 0;

// Каждый рисунок состоит из двух частей: draw(ширина) и шаги, по которым его показывает проигрыватель
export async function showGraph() {
  const { kind, id } = state.current, object = find(kind, id), mine = ++turn;
  const theCase = kind === "case" ? object : kind === "tx" ? state.cases[object.cases[0]] : null;
  $("#options").hidden = $("#graph-more").hidden = kind !== "account";
  let picture;
  if (kind === "account") {
    const path = `api/files/${state.data.id}/graph?hops=${state.hops}&all=${Number(state.everyone)}&account=${encodeURIComponent(id)}`;
    const answer = await api(path);
    if (mine !== turn) return;  // пока сервер отвечал, открыли другой объект
    const model = accountModel(answer);
    picture = { draw: W => drawFlow(model, W), steps: model.steps };
    $("#everyone").hidden = !state.everyone && answer.nodes.every(n => n.id);
    $("#everyone").setAttribute("aria-pressed", state.everyone);
    $("#everyone").textContent = state.everyone ? "Собрать обычные счета вместе" : "Показать все счета";
    explainPicture(object, model, answer.hidden);
  } else if (kind === "group") picture = groupPicture(object);
  else picture = theCase ? casePicture(theCase, kind === "tx" ? id : null) : pairPicture(object);
  draw = picture.draw; width = 0;
  render();
  load(picture.steps);
}

export function render() {
  const box = $("#graph");
  if (!state.current || !box.clientWidth || box.clientWidth === width) return;
  width = box.clientWidth;
  box.innerHTML = draw(width);
  collect();
}

// Одна фраза над рисунком: что на нём видно и как это понимать
function explainPicture(account, { nodes }, hidden) {
  const hot = state.data.transactions.filter(t => (t.from === account.id || t.to === account.id) && t.score >= 40).length, words = [];
  words.push(hot ? `${isSimple() ? "Тёмные" : "Белые"} переводы подозрительны, их ${hot} из ${account.count}.` : "Всё спокойно: подозрительных переводов нет.");
  if (nodes.some(n => n.quiet && n.level !== "low")) words.push(hot ? "В рамке соседи со своим риском." : "В рамке соседи, у которых риск из-за других переводов.");
  if (hidden) words.push(`Дальше скрыто обычных счетов: ${hidden}.`);
  const color = !hot ? "low" : account.level === "high" ? "high" : "medium", box = $("#graph-more");
  box.className = `signal ${color}`;
  box.querySelector("i").textContent = color === "low" ? "✓" : "!";
  box.querySelector("span").textContent = words.join(" ");
}

// ---- Модель рисунка: счета и полосы между ними ----
const byTime = (a, b) => a.time.localeCompare(b.time) || a.id.localeCompare(b.id);
const inOrder = ids => ids.map(i => state.tx[i]).sort(byTime);
const clock = t => t.time.slice(11, 16), moment = t => `${day(t.time)}, ${clock(t)}`;
const node = (id, more) => ({ key: id, id, score: state.data.accounts[id].score, level: state.data.accounts[id].level, victim: Boolean(state.data.accounts[id].victim), ...more });
const band = (t, step, more) => ({ from: t.from, to: t.to, amount: t.amount, tx: [t.id], step, hot: t.score >= 40, when: clock(t), title: `${t.id}, ${t.from} → ${t.to}`, ...more });
const transfer = t => ({ rows: [t.id], text: `${moment(t)}: ${t.from} отправил ${money(t.amount)} на ${t.to}.` });

function casePicture(c, focus) {
  const rows = inOrder(c.tx), links = rows.map((t, i) => band(t, i, { hot: true, dim: focus && t.id !== focus })), steps = rows.map(transfer);
  if (c.rule === "two_cities") {
    const [first, second] = inOrder([...c.related, ...c.tx]), pay = t => ({ rows: [t.id], text: `${moment(t)}: картой заплатили ${money(t.amount)} в городе ${t.city}.` });
    const [far, soon] = c.note.split(" за ");
    return { draw: W => drawCities(first, second, c.tx[0], c.note, W), steps: [pay(first), { rows: [], text: `Прошло ${soon}, а до следующего города ${far}.` }, pay(second)] };
  }
  if (c.rule === "amount") return comparePicture(rows[0]);
  const role = id => c.roles[id]?.name || "";
  if (c.rule === "round_trip") {
    const nodes = c.path.slice(0, -1).map(id => node(id, { role: role(id) })), back = percent(rows.at(-1).amount / rows[0].amount);
    return { draw: W => drawRing({ nodes, links, back }, W), steps };
  }
  // Колонка счёта: сколько шагов деньги прошли до него
  const names = [...new Set(rows.flatMap(t => [t.from, t.to]))], column = Object.fromEntries(names.map(a => [a, 0]));
  for (let i = 0; i < names.length; i++) for (const t of rows)
    if (t.from !== t.to) column[t.to] = Math.min(names.length, Math.max(column[t.to], column[t.from] + 1));
  const total = (id, side) => rows.reduce((s, t) => s + (t[side] === id ? t.amount : 0), 0);
  const nodes = names.map(id => {
    const kept = 1 - total(id, "from") / total(id, "to");  // какую часть счёт оставил себе
    return node(id, { column: column[id], role: role(id), kept: kept > 0.005 && kept < 1 ? `оставил ${percent(kept)}` : "" });
  });
  return { draw: W => drawFlow({ nodes, links }, W), steps };
}

function comparePicture(main) {
  const all = state.data.transactions.filter(t => t.from === main.from).sort(byTime), at = all.indexOf(main), start = Math.max(0, Math.min(at - 5, all.length - 10));
  const rows = all.slice(start, start + 10);
  return { draw: W => drawCompare(rows, main, W), steps: rows.map(t => ({ rows: [t.id], text: `${day(t.time)}: ${money(t.amount)}, ${t === main ? "намного больше остальных" : "обычная трата"}.` })) };
}

function pairPicture(t) {
  const quiet = t.score < 40, nodes = [node(t.from, { column: 0, role: "отправитель", quiet }), node(t.to, { column: 1, role: state.data.accounts[t.to].shop ? "магазин" : "получатель", quiet })];
  return { draw: W => drawFlow({ nodes, links: [band(t, 0)] }, W), steps: [transfer(t)] };
}

function accountModel(answer) {
  const roles = {};
  for (const c of state.data.accounts[answer.center].cases.map(id => state.cases[id])) for (const [a, r] of Object.entries(c.roles)) roles[a] ??= r.name;
  const nodes = answer.nodes.map(n => n.id ? node(n.id, { ...n, role: roles[n.id] || (state.data.accounts[n.id].shop ? "магазин" : "") }) : { ...n });
  const name = Object.fromEntries(nodes.map(n => [n.key, n.id || (n.kind === "shop" ? plural(n.count, "магазин", "магазина", "магазинов") : plural(n.count, "обычный счёт", "обычных счёта", "обычных счетов"))]));
  // Полосы появляются в том порядке, в каком были первые переводы
  const first = l => l.tx.map(i => state.tx[i]).sort(byTime)[0];
  const links = answer.links.map(l => ({ ...l, start: first(l), title: `${name[l.from]} → ${name[l.to]}` })).sort((a, b) => byTime(a.start, b.start));
  const steps = links.map((l, i) => {
    l.step = i;
    const count = l.tx.length > 1 ? `, ${plural(l.tx.length, "перевод", "перевода", "переводов")} с ${day(l.start.time)}` : `, ${moment(l.start)}`;
    return { rows: l.tx, text: `${name[l.from]} → ${name[l.to]}: ${money(l.amount)}${count}. ${l.hot ? "Это подозрительно." : "Это обычные деньги."}` };
  });
  for (const n of nodes) if (!n.column) n.role ||= LEVEL[n.level];
  // Спокойный сосед: с этим счётом у него только обычные переводы, поэтому яркий цвет ему не нужен
  else n.quiet = !links.some(l => l.hot && (l.from === n.key || l.to === n.key));
  // Рядом с соседом пишем, сколько денег прошло между ним и счётом, который стоит ближе к центру
  for (const n of nodes) if (n.column) n.sum = money(links.reduce((s, l) => s + (l[n.column < 0 ? "from" : "to"] === n.key ? l.amount : 0), 0));
  return { nodes, links, steps, compact: true };
}

// ---- Группа: как случаи связаны общими счетами ----
function groupPicture(g) {
  const cases = g.cases.map(id => state.cases[id]).sort((a, b) => a.start.localeCompare(b.start));
  return { draw: W => network(g, cases, W), steps: cases.map(c => ({ rows: [c.id], text: `${day(c.start)}: ${c.title}.` })) };
}

function network(g, cases, W) {
  const H = Math.max(320, Math.min(430, W * 0.62)), step = i => cases.findIndex(c => c.tx.includes(i));  // в каком случае был перевод
  const accounts = state.data.accounts, shared = new Set(g.links);
  const names = [...g.accounts].sort((a, b) => shared.has(b) - shared.has(a) || accounts[b].score - accounts[a].score).slice(0, MAX_GROUP);
  const pairs = new Map();
  for (const t of g.tx.map(i => state.tx[i]).sort(byTime)) if (names.includes(t.from) && names.includes(t.to) && t.from !== t.to && !pairs.has(t.from + "\n" + t.to)) pairs.set(t.from + "\n" + t.to, t);
  const edges = [...pairs.values()], place = spread(names, edges, W / H, shared.size);
  const xs = names.map(a => place[a][0]), ys = names.map(a => place[a][1]);
  const side = W < 540 ? 84 : 60, x = Math.min(...xs) - side, y = Math.min(...ys) - 40, w = Math.max(...xs) - x + side, h = Math.max(...ys) - y + 56;
  const small = Math.max(1, w / W), size = a => (shared.has(a) ? 21 : 9) * Math.min(1.5, small);  // на узком экране делаем счета крупнее
  const lines = edges.map(t => {
    const [ax, ay] = place[t.from], [bx, by] = place[t.to], d = Math.hypot(bx - ax, by - ay) || 1, ux = (bx - ax) / d, uy = (by - ay) / d, end = size(t.to) + 9;
    return `<g class="link" role="button" tabindex="0" data-tx="${esc(JSON.stringify([t.id]))}" data-step="${step(t.id)}"><title>${esc(t.from)} → ${esc(t.to)}: ${money(t.amount)}. Нажмите, чтобы открыть</title><path class="grab" d="M${ax} ${ay}L${bx} ${by}"/><path class="line" pathLength="1" d="M${ax} ${ay}L${bx - ux * end} ${by - uy * end}"/>
      <path class="head" transform="translate(${bx - ux * end} ${by - uy * end}) rotate(${Math.atan2(uy, ux) * 180 / Math.PI}) scale(.7)" d="M-3 -7L9 0L-3 7Z"/></g>`;
  });
  const boxes = names.map(a => {
    const r = size(a), info = accounts[a], appear = Math.min(...edges.filter(t => t.from === a || t.to === a).map(t => step(t.id)), cases.length - 1);
    return `<a class="node ${info.level}" href="${esc(link("account", a))}" data-appear="${startOf(appear)}" transform="translate(${place[a].join(" ")})" aria-label="Счёт ${esc(a)}, риск ${info.score}"><title>${esc(a)}: риск ${info.score} из 100. ${esc(info.reasons[0])}</title>
      <rect x="${-r}" y="${-r}" width="${2 * r}" height="${2 * r}" rx="${r * 0.42}"/>${shared.has(a) ? `<text class="in" y="${r * 0.28}" style="font-size:${r * 0.8}px">${info.score}</text><text class="id" y="${r + 16 * small}" style="font-size:${12.5 * small}px">${esc(a)}</text>` : ""}</a>`;
  });
  return `<svg viewBox="${x} ${y} ${w} ${h}" role="group" aria-label="Счета группы и переводы между ними">${lines.join("")}${boxes.join("")}</svg>`;
}

// Счета отталкиваются, а переводы притягивают: группа сама раскладывается по экрану
function spread(names, edges, shape, big) {  // big: сколько первых счетов рисуем крупно, им нужно больше места
  const place = names.map((_, i) => [Math.cos(2.4 * i) * 40 * Math.sqrt(i + 1), Math.sin(2.4 * i) * 40 * Math.sqrt(i + 1)]);
  const at = new Map(names.map((a, i) => [a, i])), rest = 92;
  for (let step = 0, heat = 70; step < 300; step++, heat *= 0.984) {
    const move = names.map((_, i) => [-place[i][0] * 0.5, -place[i][1] * 0.5 * shape]);
    const pull = (i, j, force) => {
      const dx = place[j][0] - place[i][0] || 0.01, dy = place[j][1] - place[i][1] || 0.01, d = Math.hypot(dx, dy), f = force(d) / d;
      move[i][0] += dx * f; move[i][1] += dy * f; move[j][0] -= dx * f; move[j][1] -= dy * f;
    };
    for (let i = 0; i < names.length; i++) for (let j = i + 1; j < names.length; j++) pull(i, j, d => -rest * rest / d * (j < big ? 2.4 : 1));
    for (const e of edges) pull(at.get(e.from), at.get(e.to), d => d * d / rest);
    place.forEach((p, i) => { const d = Math.hypot(...move[i]) || 1, k = Math.min(d, heat) / d; p[0] += move[i][0] * k; p[1] += move[i][1] * k; });
  }
  return Object.fromEntries(names.map((a, i) => [a, place[i]]));
}
