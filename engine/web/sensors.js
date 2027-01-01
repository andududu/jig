// Sensors on the hand, chosen from products labs buy (engine/sensors): one force sensor at the wrist and one camera.
//   setup(host, changed)       the line in the form. Gives { read(), put(keys), sync(body, sim) }
//   show(host, run, seek)      what they measured, beside a run. Gives at(seconds), or null without sensors
import { amount, catalog, el, download, keep, versions } from "./ui.js";
import { menu } from "./menu.js";
import { wristPeak, wristTable } from "./wrist.js";
import { info } from "./info.js";

const all = () => catalog.sensors?.products ?? {}, KINDS = [["force", "Force sensor"], ["camera", "Camera on the hand"]];
export const sensorName = (key) => all()[key]?.name.replace(/^(ATI) Industrial Automation /, "$1 ").replace(/^Universal Robots UR5e$/, "The UR5e's own, in its flange").replace(/^Intel /, "") ?? key;
const most = (list) => Math.max(...list), few = (v) => +v.toPrecision(2);
// The two or three numbers somebody chooses by. The simulation steps 2000 times a second, so no sensor gives more here (engine/sensors). The engine's own line has them all; it stands behind the i.
function about({ name, sort, jig: j }) {
  const size = `${j.columns} by ${j.rows}`;
  if (sort === "camera") return `${name.includes(size) ? "Sees" : `At ${size} it sees`} from ${j.nearest_mm} mm on, off by about ${j.rms_pct} % at ${j.tested_m} m`;      // the nearest distance belongs to the size of the picture: a smaller one comes closer. Some have it in their name
  return [`Up to ${most(j.range.slice(0, 3))} N${j.range[2] > j.range[0] ? " along its axis" : ""}`, `${j.rate_hz.toLocaleString("en")} readings a second${j.rate_hz > 2000 ? " (2,000 in the simulation)" : ""}`, j.noise ? `noise ${few(most(j.noise.slice(0, 3)))} N` : j.resolution ? `in steps of ${few(most(j.resolution.slice(0, 3)))} N` : ""].filter(Boolean).join(", ");
}
const SAY = { height_mm: "Height", diameter_mm: "Diameter", weight_g: "Weight", rate_hz: "Readings a second", range: "Range", noise: "Noise", resolution: "Steps", nearest_mm: "Nearest distance at this picture size", fov_v_colour: "Height of view, colour", fov_v_depth: "Height of view, depth", rms_pct: "Depth error", columns: "Picture", fps: "Pictures a second" };
function proof(key) {      // each number in the maker's own words, with the page it stands on
  const { sources = {}, jig, about: said } = all()[key], rows = Object.entries(SAY).filter(([k]) => sources[k]?.quote);
  return [said ? el("p", { textContent: said }) : null, el("dl", {}, ...rows.flatMap(([k, say]) => [el("dt", { textContent: say }), el("dd", {}, `“${sources[k].quote}” `, sources[k].source ? el("a", { href: sources[k].source, target: "_blank", rel: "noreferrer", textContent: "Maker's page" }) : null)])), jig.noise_rule ? el("p", { textContent: jig.noise_rule }) : null].filter(Boolean);
}

export function setup(host, changed) {
  if (!Object.keys(all()).length) { host.hidden = true; return { read: () => [], put() {}, sync() {}, need() {} }; }
  const now = el("span", { className: "dim" }), picks = Object.fromEntries(KINDS.map(([sort, label]) => [sort, el("select", { ariaLabel: label }, el("option", { value: "", textContent: "None" }), ...Object.entries(all()).filter(([, p]) => p.sort === sort).map(([k]) => el("option", { value: k, textContent: sensorName(k) })))]));
  const why = el("p", { className: "dim", hidden: true }), rows = KINDS.map(([sort]) => { const s = picks[sort], i = info("this sensor", () => proof(s.value)), row = el("div", { className: "field" }, s, i); row.sync = () => { i.hidden = !s.value; }; return row; });
  host.replaceChildren(el("details", { className: "fold" }, el("summary", {}, el("span", { className: "what", textContent: "Sensors" }), now), ...rows, why));
  let free = true;
  const read = () => free ? KINDS.map(([sort]) => picks[sort]).filter((s) => s.value && !s.selectedOptions[0].disabled).map((s) => s.value).sort() : [];      // the engine sorts them too, so the same job reads the same
  const tell = () => { const on = read(); now.textContent = on.map(sensorName).join(", ") || "none"; now.className = on.length ? "" : "dim"; rows.forEach((r) => r.sync()); };
  for (const [sort, label] of KINDS) { const s = picks[sort]; menu(s, { label, over: label, width: 380, row: (o) => ({ name: o.textContent, note: !o.value ? "" : o.dataset.why || about(all()[o.value]) }) }); s.oninput = (e) => e.stopPropagation(); s.onchange = () => { tell(); changed(); }; }
  tell();
  return {
    read,
    put(keys = []) { for (const [sort] of KINDS) picks[sort].value = keys.find((k) => all()[k]?.sort === sort) ?? ""; if (keys.length) host.firstChild.open = true; tell(); },
    // A brain that looks through a camera on the hand can't do without one: it gets the first that fits, and the line opens so that it is seen.
    need(brain, body) {
      if (!catalog.brains[brain]?.cameras?.includes("carried") || picks.camera.value) return;
      const first = [...picks.camera.options].find((o) => o.value && (catalog.sensors.fits?.[body] ?? []).includes(o.value)); if (first) { picks.camera.value = first.value; host.firstChild.open = true; tell(); }
    },
    // Not every robot has room for every sensor, and only MuJoCo gives the load in a joint.
    sync(body, sim) {
      const fits = catalog.sensors.fits?.[body] ?? []; free = (sim || "mujoco") === "mujoco"; why.hidden = free; why.textContent = free ? "" : "Sensors are simulated in MuJoCo only.";
      for (const s of Object.values(picks)) for (const o of s.options) if (o.value) { const no = !fits.includes(o.value); o.disabled = no || !free; o.dataset.why = no ? "Doesn't fit this robot" : free ? "" : "In MuJoCo only"; }
      for (const s of Object.values(picks)) if (s.value && !fits.includes(s.value)) s.value = "";
      tell();
    },
  };
}

// ---- beside a run ----
const NS = "http://www.w3.org/2000/svg", LINES = [["x", "var(--a)"], ["y", "var(--b)"], ["z", "var(--third)"]];
// Three signed curves on one axis with the zero line in it. The picture is thinned, keeping the highest and lowest of each stretch, so no peak is lost.
function curve(w, first, title, unit, seek, end) {
  const rows = w.rows, T = rows.at(-1)[0], cols = [first, first + 1, first + 2], top = rows.reduce((m, r) => Math.max(m, ...cols.map((c) => Math.abs(r[c]))), 1e-9), ten = 10 ** Math.floor(Math.log10(top)), big = [1, 2, 3, 5, 10].map((k) => +(k * ten).toPrecision(1)).find((k) => k >= top * 1.02) ?? 20 * ten, y = (v) => 50 - 48 * v / big, x = (t) => 100 * t / end;
  const svg = document.createElementNS(NS, "svg"), add = (tag, a) => { const e = document.createElementNS(NS, tag); for (const k in a) k === "stroke" ? e.style.stroke = a[k] : e.setAttribute(k, a[k]); e.setAttribute("vector-effect", "non-scaling-stroke"); svg.append(e); return e; };
  svg.setAttribute("viewBox", "0 0 100 100"); svg.setAttribute("preserveAspectRatio", "none"); svg.setAttribute("role", "img"); svg.setAttribute("aria-label", `${title} over ${T.toFixed(1)} seconds`);
  add("line", { x1: 0, x2: 100, y1: 50, y2: 50, stroke: "var(--line-strong)" });
  const step = Math.max(1, Math.ceil(rows.length / 400));
  cols.forEach((c, i) => { const p = []; for (let k = 0; k < rows.length; k += step) { const part = rows.slice(k, k + step), hi = part.reduce((a, b) => b[c] > a[c] ? b : a), lo = part.reduce((a, b) => b[c] < a[c] ? b : a); for (const r of hi[0] < lo[0] ? [hi, lo] : hi === lo ? [hi] : [lo, hi]) p.push(`${x(r[0]).toFixed(2)},${y(r[c]).toFixed(2)}`); } add("polyline", { points: p.join(" "), fill: "none", stroke: LINES[i][1], "stroke-width": 1.6, "stroke-linejoin": "round" }); });
  const cursor = add("line", { x1: 0, x2: 0, y1: 0, y2: 100, stroke: "var(--ink)" }), time = el("span", { className: "dim" }), values = LINES.map(() => el("b"));
  const f = el("figure", {}, el("div", { className: "cap" }, el("figcaption", { textContent: `${title}, ${unit}. From −${big} at the bottom to +${big} at the top.` }), el("div", { className: "read" }, time, ...LINES.map(([n, c], i) => el("span", {}, el("i", { style: `background:${c}` }), `${n} `, values[i])))), svg);
  svg.onclick = (e) => { const b = svg.getBoundingClientRect(); seek(end * Math.min(1, Math.max(0, (e.clientX - b.left) / b.width))); };
  f.at = (t) => { const r = rows[Math.min(rows.length - 1, Math.max(0, Math.round(t * w.hz) - 1))]; cursor.setAttribute("x1", x(t)); cursor.setAttribute("x2", x(t)); time.textContent = `${t.toFixed(1)} s`; values.forEach((v, i) => { v.textContent = r[cols[i]].toFixed(unit === "N" ? 1 : 2); }); };
  f.at(0); return f;
}
const near = (p) => { const j = all()[p.sensor]?.jig; return j ? `. At ${j.columns} by ${j.rows} this camera has none nearer than ${j.nearest_mm} mm` : ""; };
export function show(host, r, seek) {
  const w = r.wrench?.rows?.length ? r.wrench : null, p = r.pictures?.frames?.length ? r.pictures : null; host.hidden = !w && !p; host.replaceChildren(); if (host.hidden) return null;
  const parts = [];
  if (p) {
    const [colour, depth] = ["colour", "depth"].map((k) => el("img", { alt: k === "colour" ? "What the camera on the hand sees" : "How far away things are", width: p.columns / 2, height: p.rows / 2 })), when = el("span", { className: "dim" }); let shown = -1;
    host.append(el("div", { className: "sense-head" }, el("h2", { textContent: `${sensorName(p.sensor)}, on the hand` }), when), el("div", { className: "sense-eyes" }, el("figure", {}, colour, el("figcaption", { textContent: "What it sees" })), el("figure", {}, depth, el("figcaption", { textContent: `How far away things are: light is near, dark is far, red is no answer${near(p)}` }))));
    parts.push((t) => { let i = p.frames.findLastIndex((f) => f.t <= t + 1e-6); if (i < 0) i = 0; if (i === shown) return; shown = i; const f = p.frames[i]; colour.src = f.colour; depth.src = f.depth; when.textContent = `at ${f.t.toFixed(1)} s, a picture every half second`; });
  }
  if (w) {
    const peak = wristPeak(w);
    const save = download("CSV", () => keep(`${r.id ?? "run"}-${w.sensor}.csv`, wristTable(w, r, versions(r)).map((x) => x.join(",")).join("\n") + "\n", "text/csv"), "Every reading of this sensor");
    host.append(el("div", { className: "sense-head" }, el("h2", { textContent: `${sensorName(w.sensor)}, at the wrist` }), el("span", { className: "dim", textContent: `Most: ${amount(peak.force, "N")} and ${amount(peak.torque, "N m")}. ${w.hz} readings a second${w.zeroed ? ", set to 0 at the start" : ""}.` }), save), w.beyond_range ? el("p", { className: "silent", textContent: "At times the load was beyond what this sensor can measure; there it stands at its limit." }) : "");
    for (const f of [curve(w, 1, "Force", "N", seek, r.seconds), curve(w, 4, "Torque", "N m", seek, r.seconds)]) { host.append(f); parts.push(f.at); }
  }
  const at = (t) => { for (const f of parts) f(t); }; at(0); return at;
}
