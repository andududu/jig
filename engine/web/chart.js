// One measurement over time, for one run or for two on top of each other.
import { api, el, older, trouble, word, yesNo } from "./ui.js";
import { icon } from "./icons.js";
import { Player } from "./player.js";
import { picture } from "./menu.js";
import { bones } from "./skeleton.js";

// Shared by the run table, batch cards and the open batch. Keep the space for missing art.
export function portraits(config, still) {
  const portrait = (kind, folder) => {
    const img = picture(folder + "/" + encodeURIComponent(config[kind]) + ".png", 58);
    return el("span", { className: "portrait" }, img);
  };
  return el("span", { className: "portraits" }, portrait("body", "bodies"), portrait("task", "tasks"));
}

// Shared by an open batch, a comparison and a link from the exported CSV.
export function loadingBatch(host, shape = "strip") {
  const title = el("div", { className: "batch-title" }, bones("faces", 2), bones("lines", 2));
  host.replaceChildren(el("div", { className: "box open-batch batch-wait", ariaBusy: "true" },
    el("div", { className: "top" }, title, bones("files", 2)),
    el("div", { className: "score-line" }, bones("lines", 1)),
    el("div", { className: "batch-layout" }, bones(shape === "field" ? "field-wait" : "rows", shape === "pair" ? 2 : shape === "grid" ? 6 : 1), bones("lines", 3))));
}

const COLORS = ["var(--a)", "var(--b)"], NS = "http://www.w3.org/2000/svg";
const short = (n) => n === null ? "ended" : Math.abs(n) >= 100 ? n.toFixed(0) : n.toFixed(1);

// The measurements the runs have in common that make a line worth drawing.
export function lines(runs) {
  const seen = new Set();
  return runs[0].checks.filter((c) => c.unit !== "contacts" && c.key !== "drops" && !seen.has(c.key) && seen.add(c.key)
    && runs.every((r) => r.columns.includes(c.key) && r.checks.some((k) => k.key === c.key && k.label === c.label && k.unit === c.unit)));
}
// Returns a figure. Call its at(seconds) to move the line that marks the time.
export function chart(check, runs, seek) {
  const end = Math.max(...runs.map((r) => r.seconds));
  const series = runs.map((r) => { const at = r.columns.indexOf(check.key); return { t: r.rows.map((x) => x[0]), v: r.rows.map((x) => x[at]) }; });
  const limits = runs.map((r) => r.checks.find((c) => c.key === check.key).limit), same = limits.every((l) => l === limits[0]);
  const top = Math.max(...limits.map((l) => l ?? 0), ...series.map((s) => s.v.reduce((a, b) => Math.max(a, b), 0))) * 1.08 || 1, y = (n) => 100 - 96 * Math.max(0, n) / top;
  const svg = document.createElementNS(NS, "svg");
  svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", `${check.label} over ${end.toFixed(1)} seconds`);
  const add = (tag, a) => { const e = document.createElementNS(NS, tag); for (const k in a) if (k === "stroke") e.style.stroke = a[k]; else e.setAttribute(k, a[k]); e.setAttribute("vector-effect", "non-scaling-stroke"); svg.append(e); return e; };
  add("line", { x1: 0, x2: 100, y1: 100, y2: 100, stroke: "var(--line)" });
  for (const l of new Set(limits)) if (l != null) add("line", { x1: 0, x2: 100, y1: y(l), y2: y(l), stroke: "var(--bad)", "stroke-dasharray": "4 4" });
  series.forEach((s, i) => add("polyline", { points: s.v.map((n, j) => `${100 * s.t[j] / end},${y(n)}`).join(" "), fill: "none", stroke: COLORS[i], "stroke-width": 2, "stroke-linejoin": "round" }));
  const cursor = add("line", { x1: 0, x2: 0, y1: 0, y2: 100, stroke: "var(--ink)" });

  const time = el("span", { className: "dim" }), values = runs.map(() => el("b"));
  const read = el("div", { className: "read" }, time, ...values.map((v, i) => el("span", {}, runs.length > 1 ? el("i", { style: `background:${COLORS[i]}` }) : null, runs.length > 1 ? `${"AB"[i]} ` : null, v)));
  const asks = yesNo({ ...check, got: 1 }), says = (n) => asks && n !== null ? n ? "yes" : "no" : short(n);
  const value = (s, now) => {      // readings come at even steps, so the place in the list follows from the time
    if (now > s.t.at(-1) + 0.05) return null;
    return s.v[Math.min(s.v.length - 1, Math.round(now / s.t.at(-1) * (s.v.length - 1)))];
  };
  let playing = 0, over = null;
  const draw = () => {
    const now = over ?? playing, x = 100 * now / end;
    cursor.setAttribute("x1", x); cursor.setAttribute("x2", x);
    time.textContent = `${now.toFixed(1)} s`;
    series.forEach((s, i) => { values[i].textContent = says(value(s, now)); });
  };
  const place = (e) => { const b = svg.getBoundingClientRect(); return end * Math.min(1, Math.max(0, (e.clientX - b.left) / b.width)); };
  svg.onpointermove = (e) => { if (e.pointerType === "mouse") { over = place(e); draw(); } };
  svg.onpointerleave = () => { over = null; draw(); };
  svg.onclick = (e) => { over = null; seek(place(e)); };
  const limit = limits[0] == null ? "" : same ? `limit ${limits[0]}` : `limit ${limits[0]} in A, ${limits[1]} in B`;
  const figure = el("figure", {}, el("div", { className: "cap" }, el("figcaption", {}, asks ? `${check.label}. Dashed: yes.` : `${check.label}, ${check.unit}.${limit && ` Dashed: ${limit}.`}`), read), svg);
  figure.at = (now) => { playing = now; draw(); };
  draw();
  return figure;
}

// A batch stores verdicts but no frames. Reuse the recording if available, otherwise
// make one from the original settings and rules. Never replace the batch's verdict.
let player, saved, refresh, selected, request;
const screen = el("div"), status = el("div", { role: "status" });
export const replayPanel = el("div", { className: "inline-run", hidden: true }, screen, status);
const recordings = new Map();
export function setupReplay(find, reload) { saved = find; refresh = reload; }
export function closeReplay(leaving = true) {
  dismiss(); request = selected = null;
  replayPanel.hidden = true;
  player?.clear();
  if (leaving) recordings.clear();
  else mark();
}
function mark() {
  for (const dot of document.querySelectorAll("#batch [data-run]")) {
    dot.setAttribute("aria-pressed", String(dot.dataset.run === selected));
  }
}
function runKey(batch, r) { return batch.id + "/" + batch.runs.indexOf(r); }
// One source for hover, keyboard focus and the accessible name. The plot and
// the comparison table use the batch's measurements, even during a new recording.
const tip = el("div", { className: "tip dot-facts", role: "tooltip" });
const dismiss = () => tip.remove();
addEventListener("scroll", dismiss, true);
addEventListener("resize", dismiss);
addEventListener("keydown", (e) => { if (e.key === "Escape") dismiss(); });
export function identify(dot, batch, run, settings, context = "") {
  const result = "passed" in run ? run.passed ? "Passed" : "Failed"
    : run.unanswered ? "No answer" : run.error ? "Simulation stopped" : "Not run yet";
  const reason = run.passed ? trouble(run) : run.why;
  dot.dataset.run = runKey(batch, run);
  dot.setAttribute("aria-pressed", String(dot.dataset.run === selected));
  dot.setAttribute("aria-label", [context, settings, result, reason].filter(Boolean).join(". "));
  hoverFacts(dot, () => [el("b", { textContent: settings }), el("div", {},
    el("strong", { className: "passed" in run ? run.passed ? "good" : "bad" : "", textContent: result }), reason ? " · " + reason : "")]);
}
export function hoverFacts(target, content) {
  const show = () => {
    const bounds = target.getBoundingClientRect();
    tip.replaceChildren(...content());
    target.closest(".open-batch, .cards").append(tip);
    const x = Math.max(8, Math.min(innerWidth - tip.offsetWidth - 8, bounds.left + (bounds.width - tip.offsetWidth) / 2));
    const y = bounds.top - tip.offsetHeight - 8;
    tip.style.left = x + "px";
    tip.style.top = (y >= 8 ? y : bounds.bottom + 8) + "px";
  };
  target.addEventListener("pointerenter", (e) => { if (e.pointerType === "mouse") show(); });
  target.addEventListener("focus", () => { if (target.matches(":focus-visible")) show(); });
  for (const event of ["pointerleave", "blur", "pointerdown"]) target.addEventListener(event, dismiss);
}
async function recording(batch, r, id) {
  if (id) {
    try { return { run: await api("/api/runs/" + id), fresh: false }; }
    catch (e) { if (e.status !== 404) throw e; }
  }
  const run = await api("/api/run", { ...r.config, own: batch.config.own });
  refresh?.().catch(() => {});
  return { run, fresh: true };
}
export async function playDot(batch, r, label) {
  dismiss();
  const key = runKey(batch, r);
  if (selected === key && request) return;
  const mine = request = {};
  selected = key; mark();
  replayPanel.hidden = false; screen.hidden = true;
  player?.clear();
  const close = el("button", { className: "link", type: "button", ariaLabel: "Close replay", onclick: () => closeReplay(false) }, icon("close"));
  const id = recordings.get(key) ?? saved?.(r);
  const top = el("div", { className: "run-label" }, el("b", { textContent: label }), close);
  status.replaceChildren(bones("replay", 1), top, el("span", { textContent: id ? "Loading recording…" : "Running again to record…" }));
  replayPanel.scrollIntoView({ block: "nearest" });
  try {
    const { run, fresh } = await recording(batch, r, id);
    if (mine !== request) return;
    recordings.set(key, run.id);
    player ??= new Player(screen);
    await player.load(run);
    if (mine !== request) return;
    screen.hidden = false;
    const differs = run.passed !== r.passed || run.seconds !== r.seconds || older(run) !== older(r);
    status.replaceChildren(top,
      el("div", { className: "run-under" }, word(run), el("span", { textContent: run.why || trouble(run) }),
        el("a", { href: "#" + run.id, textContent: "Open run" })),
      ...differs ? [el("div", { className: "silent", textContent: `This recording differs from the batch. The original run ${r.passed ? "passed" : "failed"} in ${r.seconds} s.` })] :
        fresh ? [el("div", { className: "dim", textContent: "Recorded by running these settings again." })] : []);
    replayPanel.scrollIntoView({ block: "nearest" });
  } catch (e) {
    const why = e.message === "unknown brain" ? "This brain isn’t available here to record the run again." : e.message;
    if (mine === request) status.replaceChildren(top, el("div", { className: "bad", textContent: why }));
  } finally { if (mine === request) request = null; }
}
