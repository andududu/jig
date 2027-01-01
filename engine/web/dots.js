// Runs drawn as dots, placed by what was varied, so the place where it tips over can be seen.
import { amount, clean, el, gone } from "./ui.js";

document.head.append(el("link", { rel: "stylesheet", href: "batch.css" }));      // the looks of dots, cards and small pictures
const NS = "http://www.w3.org/2000/svg";
const svg = (tag, a = {}, ...kids) => { const e = document.createElementNS(NS, tag); for (const k in a) if (a[k] != null) e.setAttribute(k, a[k]); e.append(...kids.filter((k) => k != null)); return e; };
// preview: a card gets only the outcome, not the whole run.
// How one run came out: good, rough (passed, but not cleanly), bad, silent (the model didn't answer), broke, or not run yet.
export const outcome = (r) => r.preview ? r.preview : "passed" in r ? (r.passed ? (clean(r) ? "good" : "rough") : "bad") : r.unanswered ? "silent" : r.error ? "broke" : "none";
const short = (v) => Math.abs(v) >= 100 || Number.isInteger(v) ? String(Math.round(v * 10) / 10) : String(+v.toPrecision(3));
export const signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);
export const say = (v, axis) => axis.sign ? `${signed(v)}${axis.unit ? " " + axis.unit : ""}` : amount(short(v), axis.unit);

// One dot. With a pick it can be clicked and reached with the keyboard.
function dot(r, x, y, size, { pick, tell, n }) {
  const kind = outcome(r), away = "passed" in r && gone(r), can = pick && "passed" in r && !away;
  // A failed run is a diamond, as in the hall, so nobody has to tell red from green. cx and cy stay on it for whoever looks for its middle.
  const d = size * 1.2, form = kind === "bad" ? ["path", { d: `M${x} ${y - d}L${x + d} ${y}L${x} ${y + d}L${x - d} ${y}Z` }] : ["circle", { r: size }];
  const c = svg(form[0], { ...form[1], cx: x, cy: y, class: `dot ${kind}${can ? " can" : ""}`, "data-n": n }, tell ? svg("title", {}, tell(r)) : null);
  if (can) {
    c.setAttribute("tabindex", "0"); c.setAttribute("role", "button"); c.setAttribute("aria-label", tell ? tell(r) : kind);
    c.onclick = () => pick(r);
    c.onkeydown = (e) => { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); pick(r); } };
  }
  return c;
}
const place = (v, axis, from, to) => axis.high === axis.low ? (from + to) / 2 : from + (to - from) * (v - axis.low) / (axis.high - axis.low);
export function span(runs, key, more = {}) {      // the range one setting covers in these runs
  const values = runs.map((r) => r.config.settings[key]).filter((v) => typeof v === "number");
  return { key, low: Math.min(...values), high: Math.max(...values), ...more };
}

// A strip: runs along one setting. Runs that would lie on top of each other are stacked.
export function strip(runs, axis, { width = 300, size = 5, pick, tell } = {}) {
  const gap = size * 2 + 1.5, pad = size + 2, lanes = [];
  const spots = runs.map((r, n) => ({ r, n, x: place(r.config.settings[axis.key], axis, pad, width - pad) })).sort((a, b) => a.x - b.x || a.n - b.n);
  for (const s of spots) { let k = lanes.findIndex((last) => s.x - last >= gap - 0.01); if (k < 0) k = lanes.length; lanes[k] = s.x; s.lane = k; }
  const height = lanes.length * gap + 3, base = height - pad;
  return svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "dots", role: pick ? "group" : "img", "aria-label": `${runs.length} runs along ${axis.label.toLowerCase()}` },
    svg("line", { x1: pad, x2: width - pad, y1: base, y2: base, class: "rail" }), ...spots.map((s) => dot(s.r, s.x, base - s.lane * gap, size, { pick, tell, n: s.n })));
}
// A field: runs over two settings at once.
export function field(runs, across, up, { width = 300, height = 150, size = 5, pick, tell } = {}) {
  const pad = size + 3;
  return svg("svg", { viewBox: `0 0 ${width} ${height}`, class: "dots", role: pick ? "group" : "img", "aria-label": `${runs.length} runs over ${across.label.toLowerCase()} and ${up.label.toLowerCase()}` },
    svg("rect", { x: 0.5, y: 0.5, width: width - 1, height: height - 1, class: "frame" }),
    ...runs.map((r, n) => dot(r, place(r.config.settings[across.key], across, pad, width - pad), place(r.config.settings[up.key], up, height - pad, pad), size, { pick, tell, n })));
}
// The low and the high end under a strip, and what the strip runs along.
export const ends = (axis) => el("div", { className: "ends" }, el("span", { textContent: say(axis.low, axis) }), el("b", { textContent: axis.label }), el("span", { textContent: say(axis.high, axis) }));
// What a batch varied: the ranges it drew from, or else where the object lay.
export function varied(b, fields) {
  if (b.told?.ranges?.length) return b.told.ranges.map((x) => ({ key: x.key, label: x.label, unit: x.unit, low: x.low, high: x.high }));
  const move = fields.find((f) => f.key === "shift");
  return [span(b.runs, "shift", { label: move?.label ?? "Moved", unit: move?.unit ?? "mm", sign: true })];
}
// The picture of a whole batch of one robot and one brain: a strip for one setting, a field for two, a strip each for more.
export function picture(b, axes, { big = false, pick, tell } = {}) {
  const size = big ? 7 : 5, width = big ? 640 : 300;
  if (axes.length === 2) {
    const [across, up] = axes;
    return el("div", { className: "plot two" }, el("div", { className: "up" }, el("span", { textContent: say(up.high, up) }), el("b", { textContent: up.label }), el("span", { textContent: say(up.low, up) })),
      el("div", {}, field(b.runs, across, up, { width, height: big ? 300 : 130, size, pick, tell }), ends(across)));
  }
  return el("div", { className: "plot" }, ...axes.slice(0, big ? 6 : 3).flatMap((a) => [strip(b.runs, a, { width, size, pick, tell }), ends(a)]));
}
