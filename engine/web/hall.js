// The hall: Jig's homepage. One bay for each of the newest jobs, all bays the same size, whatever stands in them, in four areas
// by kind of work, on one plain floor that goes on in every direction. Nothing else stands there: the robots are the picture.
// show(main) fills <main id="hall">. What stands in it, its pictures from four sides and the camera they were drawn with come
// from /api/hall. Lengths of the room are in metres, lengths on the screen in pixels before zooming (110 to a metre,
// so that zoom 1 is about what a phone shows: a browser that draws the room first and scales it afterwards needs memory for its size).

import { icon } from "./icons.js";
import { dark } from "./look.js";
import { catalog } from "./ui.js";
import { menu } from "./menu.js";

const BAY = { x0: -1.2, x1: 0.9, y0: -1.11, y1: 0.99 }, SIDE = 2.1;     // a bay about its bench, a square: what the widest robot needs
// The grid lies as one looks at it: u to the right along the floor, w towards us. It is the same from all four sides, so when one walks
// round, every robot turns on its spot. The way in front of a bay is wide: its name lies there, and no robot of the next row reaches it.
const CU = 2.36, APART = { u: 1.4, w: 1.75 }, deep = () => rendered() ? 4 : 4.35;      // from one bay to the next, across and towards us; what is added between two areas
const FINE = 110, MOST = 160;                                         // pixels to a metre at zoom 1; bays shown at once, older jobs are in the list of runs
const NEAR = 1.6, CLOSEST = 4.4;                                      // from this zoom on the runs play by themselves; the closest one can get
const PHONE = 700, KEY = "jig-hall";
const AREAS = {
  kitchen: { name: "Kitchen", tasks: "drawer door cups pour mug table lid jar loosejar wipe rack scoop cap" },
  workshop: { name: "Workshop", tasks: "peg plug bolt nut key" },
  assembly: { name: "Assembly", tasks: "" },      // and every task no other area claims
  controls: { name: "Controls", tasks: "button sequence switch lever knob crank" },
  next: { tasks: "" },             // no area: the one place for the next job
};
// While the hall is nearly empty, a few jobs stand ready beside the place for the next one: the same pictures as in the hall, drawn once (first/).
// They were drawn with this camera (VIEW in engine/hall.py: size, scale, middle, zero). With another one they would stand crooked, so they stay away.
const FIRST = { view: [462, 594, 220, 231, 299.94, 149.88, 284.91], floor: -0.76, body: "panda", tasks: ["tray", "drawer", "sort"], until: 4 };
const starters = () => rendered() || String([S.view.size, S.view.scale, S.view.middle, S.view.zero]) !== String(FIRST.view) || S.benches.length >= FIRST.until || !catalog.bodies[FIRST.body] ? [] : FIRST.tasks.filter((t) => catalog.tasks[t] && !S.benches.some((b) => b.task === t));
const STATES = [["passed", "Passed"], ["failed", "Failed"], ["mixed", "Mixed"], ["running", "Running"]];

const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter((k) => k != null)); return e; };
const esc = (s) => String(s).replace(/[&<>"]/g, (c) => `&#${c.charCodeAt(0)};`);
const kept = () => { try { return JSON.parse(localStorage.getItem(KEY)) || {}; } catch { return {}; } };
const keep = (more) => { try { localStorage.setItem(KEY, JSON.stringify({ ...kept(), ...more })); } catch {} };

let S = null;      // everything about the hall while it is on the screen

// ---- from the room to the screen, for the side one looks from ----
const at = (x, y, z = 0, v = S.v) => [x * v.x[0] + y * v.y[0], x * v.x[1] + y * v.y[1] + z * v.z[1]];
const back = (sx, sy, v = S.v) => { const det = v.x[0] * v.y[1] - v.y[0] * v.x[1]; return [(sx * v.y[1] - sy * v.y[0]) / det, (sy * v.x[0] - sx * v.x[1]) / det]; };
const poly = (cls, list) => `<polygon class="${cls}" points="${list.map((p) => p[0].toFixed(1) + "," + p[1].toFixed(1)).join(" ")}"/>`;
const svg = (inside) => `<svg class="hall-pod" width="1" height="1" aria-hidden="true">${inside}</svg>`;
const corners = (r) => [[r.x0, r.y0], [r.x1, r.y0], [r.x1, r.y1], [r.x0, r.y1]];
const size = () => [S.stage.clientWidth, S.stage.clientHeight];
const inset = () => innerWidth >= PHONE && !S.main.classList.contains("hall-folded") ? S.side.offsetWidth + 14 : 0;      // the list covers this much of the left

// A side is a number of degrees: 0, 90, 180 and 270 look at the rows at an angle, 14 less looks straight along them.
const LEAN = 14, straight = () => S.dir % 90 !== 0, quarter = () => (S.dir + (straight() ? LEAN : 0)) / 90 % 4;
const RIGHT = [[1, 0], [0, 1], [-1, 0], [0, -1]], OURS = [[0, -1], [1, 0], [0, 1], [-1, 0]];      // u and w in the room, for each quarter turn
const room = (u, w) => { const r = RIGHT[quarter()], d = OURS[quarter()]; return [u * r[0] + w * d[0], u * r[1] + w * d[1]]; };
const flat = (u, w) => at(...room(u, w));                              // the same on the screen
const sheet = (b) => [[b.u0, b.w0], [b.u1, b.w0], [b.u1, b.w1], [b.u0, b.w1]].map((q) => flat(...q));

const tone = () => dark() ? "dark" : "light";
const rendered = () => !!S.room?.looks?.includes(tone());               // are there rendered tiles for this light?
const areaOf = (b) => Object.keys(AREAS).find((k) => AREAS[k].tasks.split(" ").includes(b.task)) || "assembly";

// Where the areas lie: one or two rows of them, each as wide as its jobs need. Of all ways to do that, the one in which the
// benches look biggest in this window and none lies under the map in the corner. The place for the next job is the last in front.
function plan(counts) {
  const [w, h] = size(), keys = Object.keys(AREAS).filter((k) => counts[k]), most = Math.max(...keys.map((k) => counts[k]));
  let best = null;
  for (let up = 0; up < 1 << keys.length; up++) {
    const top = keys.filter((_, i) => up >> i & 1), low = keys.filter((_, i) => !(up >> i & 1));
    if (low.at(-1) !== "next") continue;
    for (let a = top.length ? 1 : 0; a <= (top.length ? Math.min(12, most) : 0); a++) for (let b = 1; b <= Math.min(16, most); b++) {
      const made = arrange(counts, top, low, a, b), f = frame(made.box);
      if (best && f.z <= best.z) continue;
      const list = Object.values(made.areas), bays = list.reduce((n, a) => n + a.cols * a.rows, 0), used = keys.reduce((n, k) => n + counts[k], 0);
      const under = w >= PHONE && list.some((a) => { const [x, y] = flat(a.box.u1 + 0.35, a.box.w1 + 1.45), [x1, y1] = flat(a.box.u1 + 0.35, a.box.w1); return [[x, y], [x1, y1]].some(([x, y]) => (x - f.x) * f.z + w / 2 > w - 290 && (y - f.y) * f.z + h / 2 > h - 190); });
      const z = f.z * (1 - 0.2 * (bays - used) / bays) * (under ? 0.5 : 1);
      if (!best || z > best.z) best = { z, made };
    }
  }
  return best.made;
}
// Two rows of areas: the ones in top with a rows of bays each, the ones in low with b. u, w: the middle of an area's first bay.
function arrange(counts, top, low, a, b) {
  const areas = {}, lay = (row, r, w) => { let u = 0; for (const k of row) { const cols = Math.ceil(counts[k] / r), rows = Math.ceil(counts[k] / cols); areas[k] = { u, w, cols, rows, key: k }; u += cols * CU + APART.u; } return u - APART.u - CU; };
  const far = Math.max(lay(top, a, 0), lay(low, b, a ? a * deep() + APART.w : 0)), end = Math.max(...Object.values(areas).map((k) => k.w + (k.rows - 1) * deep()));
  for (const k of Object.values(areas)) k.box = { u0: k.u - SIDE / 2, u1: k.u + (k.cols - 1) * CU + SIDE / 2, w0: k.w - SIDE / 2, w1: k.w + (k.rows - 1) * deep() + SIDE / 2 };
  return { areas, box: { u0: -SIDE / 2, u1: far + SIDE / 2, w0: -SIDE / 2, w1: end + SIDE / 2 } };
}
const spot = (area, n) => [area.u + (n % area.cols) * CU, area.w + Math.floor(n / area.cols) * deep()];
const cell = (area, n) => { const [x, y] = room(...spot(area, n)); return { x: x - (BAY.x0 + BAY.x1) / 2, y: y - (BAY.y0 + BAY.y1) / 2 }; };

// ---- how it went, told by shape as well as colour: a dot, a diamond, a batch with its failed share, a ring that breathes ----
const state = (b) => b.going ? "running" : b.batch ? (b.passes === b.runs ? "passed" : b.passes ? "mixed" : "failed") : b.passed ? "passed" : "failed";
function sign(b, how = state(b)) {
  const box = (inside) => `<svg class="hall-sign hall-${how}" viewBox="-12 -12 24 24" aria-hidden="true">${inside}</svg>`;
  if (how === "running") return box(`<circle class="hall-ring" r="6"/>`);
  if (how === "failed") return box(`<rect class="hall-no" x="-6.6" y="-6.6" width="13.2" height="13.2" rx="1.5" transform="rotate(45)"/>`);
  if (how === "passed") return box(`<circle class="hall-ok" r="7.4"/>`);
  const t = Math.max(1 - b.passes / b.runs, 0.12) * 2 * Math.PI, R = 8;      // even one in twenty is seen
  return box(`<circle class="hall-ok" r="8"/><path class="hall-no" d="M0 0L0 ${-R}A${R} ${R} 0 ${t > Math.PI ? 1 : 0} 1 ${(R * Math.sin(t)).toFixed(2)} ${(-R * Math.cos(t)).toFixed(2)}Z"/>`);
}
const went = (b) => b.going ? (b.done ? `Running, ${b.done} of ${b.runs} done` : "Running") : b.batch ? `${b.passes} of ${b.runs} passed` : b.passed ? "Passed" : "Failed";
function ago(at, short) {
  const s = Date.now() / 1000 - at, tail = short ? "" : " ago";
  if (!at || s < 0) return "";
  if (s < 90) return "just now";
  return s < 3600 ? Math.round(s / 60) + " min" + tail : s < 86400 ? Math.round(s / 3600) + " h" + tail : s < 14 * 86400 ? Math.round(s / 86400) + " d" + tail : new Date(at * 1000).toLocaleDateString();
}

const desk = () => poly("hall-wait", [[-0.28, -0.36], [0.34, -0.36], [0.34, 0.36], [-0.28, 0.36]].map((q) => at(...q, 0.76)));      // where the table will be, until the picture is there

// ---- one bay: a mat, the bench as it stood when the run ended, and in front of it on the floor how it went and its name ----
function draw(p) {
  const b = p.bench, v = S.v, c = corners(BAY), ground = [poly("hall-mat", c.map((q) => at(...q)))];
  // The side of the bay that faces us: its name lies along it, on the floor in front.
  const edge = [0, 1, 2, 3].map((i) => [c[i], c[(i + 1) % 4]]).reduce((p, q) => at(...q[0])[1] + at(...q[1])[1] > at(...p[0])[1] + at(...p[1])[1] ? q : p);
  [p.sx, p.sy] = at(p.x, p.y);
  Object.assign(p.bay.style, { left: p.sx + "px", top: p.sy + "px", zIndex: 1000 + Math.round(p.sy + S.deep) });
  const hit = poly("hall-hit", c.map((q) => at(...q))), [l, r] = edge.map((q) => at(...q)).sort((a, b) => a[0] - b[0]), long = Math.hypot(r[0] - l[0], r[1] - l[1]);
  // The names lie on the floor, under everything that stands there: no letter is ever on a robot.
  p.name.innerHTML = `${b ? sign(b) : `<span class="hall-plus">${icon("plus", 12).innerHTML}</span>`}<i>${b ? esc(b.title).replace(/^([^,]+), (.+)$/, `<b>$1,</b> <b>$2</b>`) : p.first ? esc(catalog.tasks[p.first].name) : "New job"}</i>`;
  const [ox, oy] = rendered() && b ? flat(0, -0.42) : [0, 0];      // no mat ends there, so the name moves up to the desk
  p.name.style.cssText = `left:${(p.sx + l[0] + ox).toFixed(1)}px;top:${(p.sy + l[1] + oy).toFixed(1)}px;--along:${Math.atan2(r[1] - l[1], r[0] - l[0]).toFixed(4)}rad;--long:${(1.07 * long).toFixed(0)}`;      // up to where the next name begins
  // Something new in the hall moves the others at most. What a bay shows already stays as it is, or everything would fade out and in.
  const same = JSON.stringify([b && [b.id, b.shows, b.picture, b.floor, b.tile?.includes(tone()), rendered() && twin(b)?.shows], S.dir, rendered() && tone()]);
  if (p.bay.dataset.shows === same && (!b || p.bay.classList.contains("hall-here"))) { p.img = b ? p.bay.querySelector("img") : null; p.plays = false; if (p.img?.src.includes(".loop.") || p.img?.src.includes(".film.")) p.img.src = file(b); return; }
  p.bay.dataset.shows = same;
  p.img = null;
  if (!b) {
    // Four corners on the floor, and in them, see-through, who could work there.
    const x = [BAY.x0 + 0.12, BAY.x1 - 0.12], y = [BAY.y0 + 0.12, BAY.y1 - 0.12], L = 0.38, dot = (...q) => at(...q).map((n) => n.toFixed(1)).join(",");
    const corner = x.flatMap((u, i) => y.map((v, k) => `<polyline class="hall-corner" points="${dot(u + (i ? -L : L), v)} ${dot(u, v)} ${dot(u, v + (k ? -L : L))}"/>`)).join("");
    if (p.first) {
      const k = FINE / S.view.scale, m = S.view.middle;
      p.bay.innerHTML = svg(hit + corner) + `<img alt="" draggable="false" src="first/${p.first}.${S.dir}.webp" width="${S.view.size[0] * k}" height="${S.view.size[1] * k}" style="left:${-m[0] * k}px;top:${-FIRST.floor * v.z[1] - m[1] * k}px">`;
      const from = p.bay.querySelector("img"); from.onload = () => p.bay.classList.add("hall-here");
      return;
    }
    p.bay.innerHTML = svg(hit + corner) + `<span class="hall-ghosts"></span>`;
    ghost(p);
    return;
  }
  p.bay.classList.toggle("hall-standin", rendered() && twin(b) !== b);
  if (rendered() && !twin(b)) { p.bay.innerHTML = svg(hit + desk()); p.plays = false; p.bay.classList.remove("hall-here"); return; }      // the first table of this robot: the desk's place, until it is painted
  if (rendered()) {
    // A bay lies about its bench, 0.38 m in front of the robot's base, which the renderer counts from.
    const [wide, tall, above] = S.room.tile, [mx, my] = at(S.room.middle[0] - 0.38, S.room.middle[1]), px = (n) => (n * FINE).toFixed(1) + "px";
    p.bay.innerHTML = svg(hit + desk()) + `<img alt="" draggable="false" style="left:${mx - wide / 2 * FINE}px;top:${my - (tall / 2 + above) * FINE}px;width:${px(wide)};height:${px(tall)}">`;
    p.img = p.bay.querySelector("img"); p.plays = false; p.bay.classList.remove("hall-here");
    p.img.onload = () => p.bay.classList.add("hall-here");
    p.img.src = file(b);
    return;
  }
  const k = FINE / S.view.scale, m = S.view.middle, up = -(b.floor ?? -S.view.height) * v.z[1], left = -m[0] * k, top = up - m[1] * k;
  p.bay.innerHTML = svg(ground.join("") + hit + desk()) +
    `<img alt="" draggable="false" width="${S.view.size[0] * k}" height="${S.view.size[1] * k}" style="left:${left}px;top:${top}px">`;
  p.img = p.bay.querySelector("img"); p.plays = false;
  p.bay.classList.remove("hall-here");
  const from = p.img, src = file(b);
  let tries = 0;
  from.onload = () => p.bay.classList.add("hall-here");
  from.onerror = () => { if (S && p.img === from && !p.plays && tries++ < 12) setTimeout(() => { if (S && p.img === from) from.src = `${src}&again=${tries}`; }, 1500); };      // still being drawn
  if (b.picture) from.src = src;
}
// Who could stand there next: the robots of the other desks, one after the other, as a see-through picture in the page's green.
function ghost(p) {
  clearTimeout(S.ghost);
  const box = p.bay.querySelector(".hall-ghosts"), seen = new Set(), who = S.benches.filter((b) => b.shows && b.tile?.includes(tone()) && !seen.has(b.robot) && seen.add(b.robot));
  if (!rendered() || !who.length || !box) return;
  const [wide, tall, above] = S.room.tile, [mx, my] = at(S.room.middle[0] - 0.38, S.room.middle[1]);
  const next = () => {
    if (!S || !box.isConnected) return;
    const b = who[S.turn = ((S.turn ?? -1) + 1) % who.length], e = el("img", { className: "hall-ghost", alt: "", draggable: false });
    e.style.cssText = `left:${mx - wide / 2 * FINE}px;top:${my - (tall / 2 + above) * FINE}px;width:${wide * FINE}px;height:${tall * FINE}px`;
    e.onload = () => { for (const old of box.querySelectorAll(".hall-on")) { old.classList.remove("hall-on"); setTimeout(() => old.remove(), 900); } box.append(e); setTimeout(() => e.classList.add("hall-on"), 40); };
    e.src = file(b);
    if (!matchMedia("(prefers-reduced-motion: reduce)").matches) S.ghost = setTimeout(next, document.hidden ? 8000 : 2600);
  };
  next();
}
// Until a run's own table is painted, the same robot stands there from another table in the same light, best from the same job, and paler.
// The drawings from before the hall was rendered never stand among the rendered ones: on 30 December the two newest runs did, in orange.
const twin = (b) => b.tile?.includes(tone()) ? b : [(o) => o.robot === b.robot && o.task === b.task, (o) => o.robot === b.robot].map((fits) => S.benches.find((o) => o.shows && o.tile?.includes(tone()) && fits(o))).find(Boolean);
const tile = (b, film, dir, t = twin(b)) => t ? `/api/hall/${t.shows}.${dir}.${tone()}${film && t === b ? ".film" : S.cam.z * FINE * devicePixelRatio < 150 ? ".small" : ""}.webp?v=${S.room.versions[tone()]}` : "";
const file = (b, film = false, dir = S.dir) => rendered() ? tile(b, film, dir) : `/api/hall/${b.shows}${dir ? "." + dir : ""}${film ? ".loop" : ""}.webp?v=${S.view.version}`;

// ---- the floor: plain, without end; the name of each area behind its first row ----
function floor() {
  S.main.classList.toggle("hall-rendered", rendered());
  S.main.classList.toggle("hall-night", dark());
  S.main.style.setProperty("--hall-tile", rendered() ? S.room.floor[tone()] : "");
  // The rendered robots stand on slabs of the renderer's own floor, one for each area, with a green edge.
  if (rendered()) S.shell.innerHTML = svg(Object.values(S.plan.areas).map((a) => a.key === "next" ? "" : poly("hall-slab", sheet({ u0: a.box.u0 - 0.35, u1: a.box.u1 + 0.35, w0: a.box.w0 - 0.55, w1: a.box.w1 + 1.45 }))).join(""));
  else S.shell.replaceChildren();
  border();
  S.shell.append(...Object.values(S.plan.areas).filter((a) => a.key !== "next").map((a) => {
    const back = a.box.w0 - (rendered() ? 1.12 : 1.05), [x, y] = flat(a.box.u0, back), [x1, y1] = flat(a.box.u1, back), e = el("span", { className: "hall-area-name", textContent: AREAS[a.key].name });
    e.style.cssText = `left:${x.toFixed(1)}px;top:${y.toFixed(1)}px;--along:${Math.atan2(y1 - y, x1 - x).toFixed(4)}rad`;
    return e;
  }));
  chart();
}

// Planters on all four sides, in single pieces: as many as the robots need, and further out when the grid grows.
const edged = () => rendered() && !!S.room.edge.there[tone()]?.includes(S.dir);
const PLANT = 1.55, FRONT = 3.8, BEHIND = 2.6, STEP = 6.5;             // how far they stand from the bays at the sides, in front and behind, and one from the next
function border() {
  for (const e of S.world.querySelectorAll(".hall-edge")) e.remove();
  if (!edged()) return;
  const { box } = S.plan, { tile: [wide, tall, above] } = S.room.edge, out = [];
  const put = (name, u, w) => {
    const [x, y] = flat(u, w), e = el("img", { className: "hall-edge", alt: "", draggable: false, src: `/api/hall/edge.${name}.${S.dir}.${tone()}.webp?v=${S.room.versions[tone()]}` });
    e.style.cssText = `left:${(x - wide / 2 * FINE).toFixed(1)}px;top:${(y - (tall / 2 + above) * FINE).toFixed(1)}px;width:${wide * FINE}px;height:${tall * FINE}px;z-index:${1000 + Math.round(y + S.deep)}`;
    out.push(e);
  };
  const row = (from, to) => { const n = Math.max(1, Math.round((to - from) / STEP)), step = (to - from) / n; return Array.from({ length: n }, (_, i) => from + (i + 0.5) * step); };
  row(box.w0 - 0.6, box.w1 + 1.5).forEach((w, i) => { put("along" + i % 3, box.u0 - PLANT, w); put("along" + (i + 1) % 3, box.u1 + PLANT, w); });
  row(box.u0 - 0.6, box.u1 + 0.6).forEach((u, i) => { put("across" + (i + 2) % 3, u, box.w1 + FRONT); put("across" + i % 3, u, box.w0 - BEHIND); });
  S.world.append(...out);
}

// Newest first in every area. The place for the next job stands by itself, last in the front row.
function lay() {
  const some = S.benches.slice(0, MOST), was = new Map(S.places.map((p) => [p.key, p.bay])), ready = starters(), counts = { next: 1 + ready.length };
  for (const b of some) counts[areaOf(b)] = (counts[areaOf(b)] || 0) + 1;
  // While one stands close, a new job that still fits where the areas are doesn't move anything.
  if (S.all || !S.plan || Object.keys(counts).some((k) => !S.plan.areas[k] || counts[k] > S.plan.areas[k].cols * S.plan.areas[k].rows)) S.plan = plan(counts);
  S.main.classList.toggle("hall-first", !!ready.length);      // all of it is in sight then, so no map
  S.taken = {};
  S.places = [...ready, null, ...some].map((what, n) => {
    const first = typeof what === "string" ? what : null, bench = first ? null : what, key = first ? "first-" + first : bench ? bench.id : "new", bay = was.get(key) || el("a", { draggable: false }), area = bench ? areaOf(bench) : "next", nth = S.taken[area] = (S.taken[area] || 0) + 1;
    was.delete(key);
    bay.href = bench ? bench.link : first ? `#/new?body=${FIRST.body}&task=${first}&brain=watch` : "#/new";
    bay.className = "hall-bay" + (bay.classList.contains("hall-here") ? " hall-here" : "") + (bench ? "" : " hall-free");
    bay.setAttribute("aria-label", bench ? `${bench.title}. ${bench.robot}, ${bench.thinks}: ${bench.does}. ${went(bench)}` : first ? `Set up this job: ${catalog.tasks[first].name}` : "Start a new job");
    bay.dataset.n = n;
    return { ...cell(S.plan.areas[area], nth - 1), bench, first, bay, key, n, name: el("span", { className: "hall-name" + (bench ? "" : " hall-free") }) };
  });
  for (const bay of was.values()) bay.remove();
  S.deep = 200 * FINE;
  S.world.append(...S.places.map((p) => p.bay)); S.names.replaceChildren(...S.places.map((p) => p.name));
  for (const p of S.places) draw(p);
  floor(); list_();
}

// ---- the map in the corner: the same room small, the same way round. The bright part is what the window shows; drag it ----
function chart() {
  const { box, areas } = S.plan, edge = sheet({ u0: box.u0 - 0.9, u1: box.u1 + 0.9, w0: box.w0 - 0.9, w1: box.w1 + 1.4 }), xs = edge.map((p) => p[0]), ys = edge.map((p) => p[1]);
  const x = Math.min(...xs), y = Math.min(...ys), w = Math.max(...xs) - x, h = Math.max(...ys) - y, far = 4 * (w + h);
  S.map.setAttribute("viewBox", [x, y, w, h].map((n) => n.toFixed(1)).join(" "));
  S.map.innerHTML = Object.values(areas).map((a) => poly("hall-area hall-" + a.key, sheet({ u0: a.box.u0 - 0.3, u1: a.box.u1 + 0.3, w0: a.box.w0 - 0.4, w1: a.box.w1 + 0.4 }))).join("") +
    S.places.map((p) => poly("hall-spot hall-" + (p.bench ? state(p.bench) : "free") + (p.bench && !shown(p.bench) ? " hall-out" : ""), corners({ x0: BAY.x0 - 0.05, x1: BAY.x1 + 0.05, y0: BAY.y0 - 0.05, y1: BAY.y1 + 0.05 }).map(([i, j]) => at(p.x + i, p.y + j)))).join("") +
    `<path class="hall-veil" fill-rule="evenodd"/><rect class="hall-view" rx="4" vector-effect="non-scaling-stroke"/>`;
  S.edge = `M${x - far} ${y - far}h${2 * far + w}v${2 * far + h}h${-2 * far - w}Z`;
  view();
}
function view() {
  const [w, h] = size(), { cam } = S, r = S.map.lastChild;
  if (!r || !cam.z) return;
  // What the window shows, as far as it lies on the map.
  const b = S.map.viewBox.baseVal, rim = b.width / 90, x = Math.max(b.x + rim, cam.x + (inset() - w / 2) / cam.z), y = Math.max(b.y + rim, cam.y - h / 2 / cam.z);
  const wide = Math.max(0, Math.min(b.x + b.width - rim, cam.x + w / 2 / cam.z) - x), tall = Math.max(0, Math.min(b.y + b.height - rim, cam.y + h / 2 / cam.z) - y);
  for (const [k, v] of Object.entries({ x, y, width: wide, height: tall })) r.setAttribute(k, v.toFixed(1));
  r.previousSibling.setAttribute("d", `${S.edge}M${x} ${y}h${wide}v${tall}h${-wide}Z`);
}
function mapped(signal) {
  const { map } = S, there = (e) => { const p = new DOMPoint(e.clientX, e.clientY).matrixTransform(map.getScreenCTM().inverse()); return [p.x, p.y]; };
  let held = null;
  const middle = () => S.cam.x + inset() / 2 / S.cam.z;
  const follow = (e) => { const [x, y] = there(e); S.hold = null; S.all = false; S.cam.x = S.goal.x = x - held[0] - inset() / 2 / S.cam.z; S.cam.y = S.goal.y = y - held[1]; S.goal.z = S.cam.z; sleep(); paint(); };
  map.addEventListener("pointerdown", (e) => {
    if (e.button) return;
    e.preventDefault(); map.setPointerCapture(e.pointerId);
    // Taken inside the frame, it moves with the hand. Beside it, it comes there first.
    const [x, y] = there(e), dx = x - middle(), dy = y - S.cam.y, [w, h] = size(), inside = Math.abs(dx) < (w - inset()) / 2 / S.cam.z && Math.abs(dy) < h / 2 / S.cam.z;
    held = inside && !S.all ? [dx, dy] : [0, 0]; follow(e);
  }, { signal });
  map.addEventListener("pointermove", (e) => { if (held) follow(e); }, { signal });
  for (const end of ["pointerup", "pointercancel"]) map.addEventListener(end, () => { if (held) { held = null; films(); } }, { signal });
  map.addEventListener("wheel", (e) => { e.preventDefault(); zoom(S.goal.z * Math.exp(-(e.deltaMode ? e.deltaY * 30 : e.deltaY) * 0.0018)); }, { passive: false, signal });
}

// ---- looking at it: the point of the floor in the middle of the window, and how close ----
function paint() {
  const [w, h] = size(), { cam } = S;
  if (S.plan) {      // one can wander off, but not out of sight of the areas
    const q = back(cam.x, cam.y), r = RIGHT[quarter()], d = OURS[quarter()], { box } = S.plan, u = q[0] * r[0] + q[1] * r[1], w = q[0] * d[0] + q[1] * d[1];
    const nu = Math.min(box.u1 + 6, Math.max(box.u0 - 6, u)), nw = Math.min(box.w1 + 6, Math.max(box.w0 - 6, w));
    if (nu !== u || nw !== w) { [cam.x, cam.y] = flat(nu, nw); S.goal.x = cam.x; S.goal.y = cam.y; S.hold = null; }
  }
  S.world.style.transform = `translate(${(w / 2 - cam.x * cam.z).toFixed(2)}px,${(h / 2 - cam.y * cam.z).toFixed(2)}px) scale(${cam.z.toFixed(4)})`;
  S.world.style.setProperty("--inv", (1 / cam.z).toFixed(4));
  S.world.style.setProperty("--type", (11 * Math.max(1, cam.z / 0.64) ** 0.35).toFixed(1) + "px");      // names grow a little as one comes closer
  S.main.classList.toggle("hall-tight", cam.z < 0.3);      // two lines of a name at most, the third would reach the robot behind
  S.main.classList.toggle("hall-far", cam.z < 0.25);      // too far away for names: only how each one went
  view();
}
function step() {
  if (!S) return;
  const { cam, goal } = S, [w, h] = size(), k = 0.2, follow = () => { cam.x = S.hold.wx - (S.hold.cx - w / 2) / cam.z; cam.y = S.hold.wy - (S.hold.cy - h / 2) / cam.z; };
  cam.z += (goal.z - cam.z) * k;
  if (S.hold) follow(); else { cam.x += (goal.x - cam.x) * k; cam.y += (goal.y - cam.y) * k; }
  const done = Math.abs(goal.z - cam.z) < 0.0004 * cam.z && (S.hold || Math.hypot(goal.x - cam.x, goal.y - cam.y) * cam.z < 0.4);
  if (done) { cam.z = goal.z; if (S.hold) { follow(); Object.assign(goal, cam); S.hold = null; } else Object.assign(cam, goal); }
  paint();
  if (!done) return requestAnimationFrame(step);
  S.moving = false; films();
  const then = S.arrived; S.arrived = null; then?.();
}
const go = () => { if (matchMedia("(prefers-reduced-motion: reduce)").matches && !S.hold) { Object.assign(S.cam, S.goal); } if (!S.moving) { S.moving = true; requestAnimationFrame(step); } };
const within = (z) => Math.min(CLOSEST, Math.max(S.least, z));
function zoom(z, cx, cy) {
  const [w, h] = size(), { cam } = S;
  cx ??= (w + inset()) / 2; cy ??= h / 2;
  S.hold = { cx, cy, wx: cam.x + (cx - w / 2) / cam.z, wy: cam.y + (cy - h / 2) / cam.z };
  S.goal.z = within(z); S.all = false; sleep(); go();
}
function fly(x, y, z) { S.all = false; S.arrived = null; S.hold = null; Object.assign(S.goal, { x, y }, z ? { z: within(z) } : {}); sleep(); go(); }
// Where one has to stand to see this part of the floor: with the names in front of the first row and the areas' names behind the last.
function frame(r) {
  const more = edged() ? 2.1 : 0.3, c = sheet({ u0: r.u0 - more, u1: r.u1 + more, w0: r.w0 - (edged() ? 4.3 : 1.5), w1: r.w1 + (edged() ? 4.2 : 1.6) }), xs = c.map((p) => p[0]), ys = c.map((p) => p[1]), b = [Math.min(...xs), Math.max(...xs), Math.min(...ys), Math.max(...ys)];
  const [w, h] = size(), left = inset(), z = Math.max(0.05, Math.min((w - left - 20) / (b[1] - b[0]), (h - 20) / (b[3] - b[2]), 2));
  return { x: (b[0] + b[1]) / 2 - left / 2 / z, y: (b[2] + b[3]) / 2, z };
}
function whole(now) {
  const to = frame(S.plan.box);
  S.least = Math.min(to.z * 0.7, 0.48);
  if (now) { Object.assign(S.cam, to); Object.assign(S.goal, to); S.hold = null; paint(); films(); } else fly(to.x, to.y, to.z);
  S.all = true;
}
// Where it opens: every bench in view. A phone is too small for that and opens on the newest ones.
function open() {
  whole(true);
  if (innerWidth >= PHONE) return;
  const [w, h] = size(), z = (w - 16) / (2 * CU * S.v.x[0]), newest = S.places.find((p) => p.bench)?.bench, { u, w: v } = S.plan.areas[newest ? areaOf(newest) : "next"], [x] = flat(u - SIDE / 2, v + SIDE / 2), [, y] = flat(u - SIDE / 2, v - SIDE / 2);
  if (S.cam.z > 0.6 * z) { S.opened = { ...S.cam }; return; }      // with a handful of jobs all of it fits, and nothing hangs over the edge
  Object.assign(S.cam, { x: x + (w / 2 - 8) / z, y: y + (h / 2 - 34) / z, z }); Object.assign(S.goal, S.cam); S.all = false; S.opened = { ...S.cam }; paint(); films();
}
// Nobody has moved the view since it opened. If the areas are laid out anew then, it opens anew as well, or it would look at the place where something stood before.
const untouched = () => !!S.opened && ["x", "y", "z"].every((k) => S.cam[k] === S.opened[k]);
function anew() { const all = S.all, as = untouched(); S.plan = null; lay(); if (all) whole(true); else if (as) open(); else { paint(); films(); } }
function turn(by, again = false) {      // again: the areas are laid out anew, because another view has another shape
  const q = back(S.cam.x, S.cam.y), r = RIGHT[quarter()], d = OURS[quarter()], u = q[0] * r[0] + q[1] * r[1], w = q[0] * d[0] + q[1] * d[1], here = again && nearest();
  sleep(); S.world.classList.add("hall-turning");
  setTimeout(() => {
    if (!S) return;
    S.dir = (S.dir + by + 360) % 360; S.v = S.sides[S.dir];
    const all = S.all;
    if (again) S.plan = null; else S.all = false;
    lay();
    if (all) whole(true); else { const p = again && S.places.find((p) => p.key === here); [S.cam.x, S.cam.y] = p ? [p.sx, p.sy] : flat(u, w); Object.assign(S.goal, S.cam); S.hold = null; S.all = false; paint(); films(); }
    S.world.classList.remove("hall-turning");
  }, 170);
}
const nearest = () => S.places.reduce((a, b) => Math.hypot(b.sx - S.cam.x, b.sy - S.cam.y) < Math.hypot(a.sx - S.cam.x, a.sy - S.cam.y) ? b : a).key;
// Straight along the rows, or at an angle again. The page remembers which.
function lean() {
  const on = !straight();
  keep({ straight: on }); turn(on ? -LEAN : LEAN, true); level(on);
}
function level(on) { const b = S.main.querySelector("[data-act=lean]"); b.setAttribute("aria-pressed", on); b.title = b.ariaLabel = on ? "Look at an angle (A)" : "Straighten the rows (A)"; }

// Runs play where one stands close and they are in the window, and under the mouse. Elsewhere they stand still.
function films() {
  const [w, h] = size(), { cam } = S;
  if (rendered()) for (const p of S.places) if (p.img && p.bench && !p.plays) { const src = file(p.bench); if (src && !p.img.src.endsWith(src)) p.img.src = src; }
  const  close = cam.z >= NEAR && !matchMedia("(prefers-reduced-motion: reduce)").matches;
  for (const p of S.places) {
    if (!p.img || !p.bench.film || !p.bench.picture) continue;
    const x = (p.sx - cam.x) * cam.z + w / 2, y = (p.sy - cam.y) * cam.z + h / 2;
    const want = S.awake === p || close && x > -100 && x < w + 100 && y > -100 && y < h + 200;
    if (want === p.plays) continue;
    p.plays = want;
    if (want) play(p, p.img, 0); else p.img.src = file(p.bench);
  }
}
function play(p, img, tries) {
  const src = file(p.bench, true), still = () => S && p.img === img && p.plays;
  fetch(src, { method: "HEAD" }).then((r) => {
    if (r.status !== 200) throw 0;
    const film = new Image(); film.onload = () => { if (still()) img.src = src; }; film.src = src;
  }).catch(() => { if (still() && tries < 12) setTimeout(() => { if (still()) play(p, img, tries + 1); }, 1500); });      // still being drawn
}

// ---- the card beside a bay: facts only ----
function card(b) {
  const how = state(b);
  const rows = [["Robot", b.robot], ["Task", b.does], ["Brain", b.thinks], ...b.changed.map(([what, value, unit]) => [what, `${value}${unit ? " " + unit : ""}`]), ["Simulator", b.runs_in],
    ...(b.batch ? [["Batch", (b.batch === "compare" ? "Robots and brains compared" : "Variations of one job") + (b.older ? `, the newest of ${b.older + 1}` : "")]] : b.runs > 1 ? [["Runs", `${b.passes} of ${b.runs} passed`]] : []), ["When", ago(b.at)]];
  const own = String(b.brain).match(/^trained-(\d{8}-\d{6}-[0-9a-f]{4})/)?.[1];      // trained here: its name leads to its page
  return `<b>${esc(b.title)}</b><span class="hall-went hall-${how}">${sign(b)}${went(b)}</span>${b.why && how === "failed" ? `<span class="hall-why">${esc(b.why)}.</span>` : ""}<dl>${rows.map(([k, v]) => `<dt>${esc(k)}</dt><dd>${k === "Brain" && own ? `<a href="#/training/${own}">${esc(v)}</a>` : esc(v)}</dd>`).join("")}</dl><a class="hall-open" href="${esc(b.link)}">Open</a>`;
}
function wake(p) {
  if (!p.bench || S.awake === p) return;
  sleep();
  S.awake = p; p.bay.classList.add("hall-awake");
  const c = S.card, hall = S.main.getBoundingClientRect(), box = p.bay.querySelector(".hall-hit").getBoundingClientRect();
  c.innerHTML = card(p.bench); c.hidden = false;
  // Beside the bay where there is room, right first. Never under the list.
  const w = c.offsetWidth, h = c.offsetHeight, x = box.left - hall.left;
  let left = x + box.width + 10, top = box.top - hall.top;
  if (left + w > hall.width - 8) left = x - w - 10;
  if (left < inset() + 8) { left = hall.width - w - 14; top = 14; }
  if (innerWidth < PHONE) { left = 8; top = 8; }
  c.style.left = left + "px"; c.style.top = Math.max(8, Math.min(hall.height - h - 8, top)) + "px";
  films();
}
function sleep() {
  if (!S?.awake) return;
  S.awake.bay.classList.remove("hall-awake"); S.awake = null; S.card.hidden = true;
  films();
}

// ---- the list beside it ----
const pick = { passed: true, failed: true, mixed: true, running: true, body: "", task: "" };
const fits = (b) => ["body", "task"].every((k) => !pick[k] || b[k] === pick[k]), shown = (b) => pick[state(b)] && fits(b);
// What a robot can't do with the job picked, or the other way round, in two or three words. Such entries can't be chosen.
function cannot(body, task) {
  const b = catalog.bodies[body], t = catalog.tasks[task]; if (!b || !t) return "";
  return (b.hands ?? 1) < (t.hands ?? 1) ? "Needs two arms" : b.lacks?.includes(task) ? "Can't do this yet" : "";
}
function filter() {
  for (const [key, other] of [["task", (v) => cannot(pick.body, v)], ["body", (v) => cannot(v, pick.task)]]) for (const o of S.picks[key].options) { const why = o.value ? other(o.value) : ""; if (o.dataset.why !== why) { o.dataset.why = why; o.disabled = !!why; } }
  const known = (key, all) => all[pick[key]] ? [[key, pick[key]]] : [], start = new URLSearchParams([...known("body", catalog.bodies), ...known("task", catalog.tasks)]);
  S.go.href = "#/new" + (start.size ? "?" + start : ""); 
  for (const p of S.places) if (p.bench) for (const e of [p.bay, p.name]) e.classList.toggle("hall-out", !shown(p.bench));
  const all = S.benches, some = all.filter(shown);
  chart();
  S.states.hidden = !all.length;      // four times nought says nothing
  S.count.textContent = !all.length ? "No jobs yet" : some.length === all.length ? `${all.length} job${all.length === 1 ? "" : "s"}` : `${some.length} of ${all.length} jobs`;
  for (const b of S.states.children) { b.setAttribute("aria-pressed", pick[b.dataset.state]); b.lastChild.textContent = all.filter((x) => fits(x) && state(x) === b.dataset.state).length; }
  const older = S.left + Math.max(0, S.benches.length - MOST), q = new URLSearchParams(Object.entries({ task: pick.task, body: pick.body }).filter(([, v]) => v)), asked = q.size ? "?" + q : "";      // the list of runs opens with the same robot and task
  if (!some.length && all.length) {
    S.list.replaceChildren(el("li", { className: "hall-none" }, pick.body && pick.task && catalog.bodies[pick.body] ? `${catalog.bodies[pick.body].name} hasn't done this job here lately. ` : "No job's newest run is like that. ", el("a", { href: "#/runs" + asked, textContent: "Look under Runs" }), " ", el("button", { type: "button", textContent: "Show all", onclick() { Object.assign(pick, { passed: true, failed: true, mixed: true, running: true, body: "", task: "" }); list_(); } })));
    return;
  }
  S.list.replaceChildren(...S.places.filter((p) => p.bench && shown(p.bench)).map((p) => {
    const b = p.bench, row = el("button", { type: "button", innerHTML: `${sign(b)}<span class="hall-title">${esc(b.title)}</span><span class="hall-when">${b.batch ? `${b.passes} of ${b.going ? b.done || 0 : b.runs}` : ago(b.at, true)}</span>` });
    row.onclick = () => {
      const now = S.places[p.n], z = Math.max(S.cam.z, 2), m = at(-0.1, 0.1, 0.5);
      if (innerWidth < PHONE) fold(true);
      fly(now.sx + m[0] - inset() / 2 / z, now.sy + m[1], z); S.arrived = () => wake(now);
    };
    return el("li", {}, row);
  }), ...(older ? [el("li", {}, el("a", { href: "#/runs" + asked, textContent: asked ? "Older ones like these are under Runs" : `${older} older ones are under Runs` }))] : []));
}
function list_() {
  for (const [key, word] of [["body", "robot"], ["task", "does"]]) {
    const seen = new Map(S.benches.map((b) => [b[key], b[word]])), select = S.picks[key];
    if (pick[key] && !seen.has(pick[key])) pick[key] = "";
    select.replaceChildren(el("option", { value: "", textContent: "All" }), ...[...seen].sort((a, b) => String(a[1]).localeCompare(b[1])).map(([value, textContent]) => el("option", { value, textContent })));
    select.value = pick[key];
    select.closest(".hall-pick").hidden = seen.size < 2;
  }
  filter();
}
function side() {
  const picks = {}, choice = (key, label) => { const s = picks[key] = el("select", { ariaLabel: label }); s.onchange = () => { pick[key] = s.value; filter(); }; return el("div", { className: "hall-pick" }, el("span", { textContent: label }), s); };
  const states = el("div", { className: "hall-states", role: "group", ariaLabel: "Show" }, ...STATES.map(([how, word]) => {
    const b = el("button", { type: "button", innerHTML: `${sign({ passes: 2, runs: 3 }, how)}<span>${word}</span><span class="hall-number"></span>` });
    b.dataset.state = how; // One click shows only these, another one everything again. With some of them chosen already, a click adds or takes away.
    b.onclick = () => {
      const on = STATES.filter(([k]) => pick[k]).length, alone = on === 1 && pick[how];
      if (on === STATES.length || alone) for (const [k] of STATES) pick[k] = alone || k === how; else pick[how] = !pick[how];
      filter();
    };
    return b;
  }));
  const count = el("b"), folder = el("button", { type: "button", className: "hall-fold" }, icon("more", 16)), list = el("ol", { className: "hall-list" });
  folder.onclick = () => { fold(); if (S.all) whole(true); };
  const go = el("a", { className: "hall-go", href: "#/new", textContent: "New job" });
  return { picks, states, count, folder, list, go, side: el("aside", { className: "hall-side", ariaLabel: "Jobs" }, el("header", { onclick: (e) => { if (innerWidth < PHONE && !e.target.closest("button")) folder.click(); } }, count, folder),
    el("div", { className: "hall-inside" }, states, choice("body", "Robot"), choice("task", "Task"), list, el("p", { className: "hall-how", textContent: "Pick a robot, a brain and a job, and see whether it works." }), go)) };
}
function fold(to) {
  const f = S.main.classList.toggle("hall-folded", to);
  S.folder.setAttribute("aria-expanded", !f); S.folder.ariaLabel = S.folder.title = f ? "Show the list" : "Fold the list away";
  if (innerWidth >= PHONE) keep({ folded: f });
}

// ---- hands: mouse, wheel, fingers, keys ----
function hands(signal) {
  const { stage, world } = S, down = new Map(), on = (e, what, f, more) => e.addEventListener(what, f, { signal, ...more });
  let drag = null, pinch = null, dragged = false, wheel = false, last = 0, touch = false, before = null, later;
  const bay = (e) => { const b = e.target.closest?.(".hall-bay"); return b && S.places[+b.dataset.n]; };
  on(stage, "pointerdown", (e) => {
    if (e.target.closest(".hall-card")) return;      // the link in the card
    if (e.button) return;
    touch = e.pointerType !== "mouse"; before = S.awake;
    down.set(e.pointerId, [e.clientX, e.clientY]);
    S.hold = null; Object.assign(S.goal, S.cam);
    if (down.size === 1) { drag = { x: e.clientX, y: e.clientY, cx: S.cam.x, cy: S.cam.y }; dragged = false; }
    else if (down.size === 2) { const [a, b] = [...down.values()]; pinch = { d: Math.hypot(a[0] - b[0], a[1] - b[1]), z: S.cam.z }; drag = null; dragged = true; }
  });
  on(window, "pointermove", (e) => {
    if (!down.has(e.pointerId)) return;
    down.set(e.pointerId, [e.clientX, e.clientY]);
    const { cam, goal } = S;
    if (pinch && down.size === 2) {
      const [a, b] = [...down.values()], box = stage.getBoundingClientRect(), mx = (a[0] + b[0]) / 2 - box.left, my = (a[1] + b[1]) / 2 - box.top, [w, h] = size();
      const wx = cam.x + (mx - w / 2) / cam.z, wy = cam.y + (my - h / 2) / cam.z;
      cam.z = within(pinch.z * Math.hypot(a[0] - b[0], a[1] - b[1]) / pinch.d);
      cam.x = wx - (mx - w / 2) / cam.z; cam.y = wy - (my - h / 2) / cam.z; Object.assign(goal, cam); S.all = false;
      paint();
    } else if (drag) {
      const dx = e.clientX - drag.x, dy = e.clientY - drag.y;
      if (!dragged && Math.hypot(dx, dy) < 5) return;
      if (!dragged) { dragged = true; S.all = false; sleep(); S.main.classList.add("hall-dragging"); }
      cam.x = goal.x = drag.cx - dx / cam.z; cam.y = goal.y = drag.cy - dy / cam.z;
      paint();
    }
  });
  const up = (e) => { if (!down.delete(e.pointerId)) return; if (down.size < 2) pinch = null; if (!down.size) { drag = null; S.main.classList.remove("hall-dragging"); films(); } };
  on(window, "pointerup", up); on(window, "pointercancel", up);
  on(stage, "dragstart", (e) => e.preventDefault());
  // A drag that ends on a bay is no click on it. A finger has no hover: the first tap wakes the bay, the second opens it.
  on(stage, "click", (e) => {
    if (e.target.closest(".hall-card")) return;      // the link in the card
    const p = bay(e);
    if (dragged) { dragged = false; return e.preventDefault(); }
    if (!p) return sleep();
    if (touch && p.bench && before !== p) { e.preventDefault(); wake(p); }
  }, { capture: true });
  on(world, "pointerover", (e) => { if (e.pointerType !== "mouse" || dragged && drag) return; const p = bay(e); if (p?.bench) wake(p); else sleep(); });
  on(stage, "pointerleave", (e) => { if (e.pointerType === "mouse") sleep(); });
  on(world, "focusin", (e) => { const p = bay(e); if (p?.bench && e.target.matches(":focus-visible")) wake(p); });
  on(world, "focusout", (e) => { if (!S.card.contains(e.relatedTarget)) sleep(); });      // a finger on a link in the card: closing it first would swallow the tap
  on(stage, "wheel", (e) => {
    e.preventDefault();
    // A wheel that clicks brings the hall closer. Two fingers on a trackpad move it; pinching brings it closer. One gesture stays what it began as.
    if (e.timeStamp - last > 220) wheel = e.deltaMode !== 0 || (e.deltaX === 0 && e.wheelDeltaY !== undefined && Math.abs(e.wheelDeltaY) >= 120 && e.wheelDeltaY % 120 === 0);
    last = e.timeStamp;
    const box = stage.getBoundingClientRect(), { cam, goal } = S;
    if (e.ctrlKey || e.metaKey || wheel) zoom(goal.z * Math.exp(-(e.deltaMode ? e.deltaY * 30 : e.deltaY) * (e.ctrlKey ? 0.012 : 0.0018)), e.clientX - box.left, e.clientY - box.top);
    else { S.hold = null; S.all = false; cam.x = goal.x = cam.x + e.deltaX / cam.z; cam.y = goal.y = cam.y + e.deltaY / cam.z; sleep(); paint(); clearTimeout(later); later = setTimeout(() => S && films(), 150); }
  }, { passive: false });
  on(window, "keydown", (e) => {
    if (S.main.hidden || e.ctrlKey || e.metaKey || e.altKey || e.target.closest?.("select, input, textarea, [contenteditable], [role=combobox]")) return;
    const way = { ArrowLeft: [-1, 0], ArrowRight: [1, 0], ArrowUp: [0, -1], ArrowDown: [0, 1] }[e.key], act = { "+": "in", "=": "in", "-": "out", _: "out", a: "lean", A: "lean", q: "left", Q: "left", e: "right", E: "right", 0: "all" }[e.key];
    if (way) fly(S.goal.x + way[0] * 220 / S.cam.z, S.goal.y + way[1] * 220 / S.cam.z);
    else if (act) ACT[act]();
    else if (e.key === "Escape") sleep();
    else return;
    e.preventDefault();
  });
  let was = innerWidth;
  const look = new ResizeObserver(() => { if (!S || !stage.clientWidth) return; if (innerWidth !== was || S.all || untouched()) { was = innerWidth; if (S.all || untouched()) anew(); else { paint(); films(); } } });
  look.observe(stage); signal.addEventListener("abort", () => look.disconnect());
}
const ACT = { lean, left: () => turn(-90), right: () => turn(90), in: () => zoom(S.goal.z * 1.4), out: () => zoom(S.goal.z / 1.4), all: () => whole() };
const TURN = 'M3.5 8a4.5 4.5 0 1 0 1.6-3.4M3 2.5v2.6h2.6', ALL = "M2.5 6V2.5H6M10 2.5h3.5V6M13.5 10v3.5H10M6 13.5H2.5V10";
function tools() {
  const draw = (d, flip) => `<svg width="16" height="16" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${d}"${flip ? ' transform="matrix(-1 0 0 1 16 0)"' : ""}/></svg>`;
  return el("div", { className: "hall-tools", role: "group", ariaLabel: "View" }, ...[["lean", "Straighten the rows (A)", draw("M2 12.5h12M2 12.5 5 3.5h9l-3 9M7.4 12.5l3-9M3.5 8h9")], ["left", "Turn left (Q)", draw(TURN)], ["right", "Turn right (E)", draw(TURN, true)], ["in", "Closer (+)", draw("M8 2.8v10.4M2.8 8h10.4")], ["out", "Further away (-)", draw("M2.8 8h10.4")], ["all", "All of it (0)", draw(ALL)]]
    .map(([what, title, innerHTML]) => el("button", { type: "button", title, ariaLabel: title.split(" (")[0], innerHTML, onclick: () => S?.plan && ACT[what]() })).map((b, i) => { if (!i) b.dataset.act = "lean"; return b; }));
}

// ---- start and end ----
export async function show(main) {
  if (!document.querySelector('link[href$="hall.css"]')) document.head.append(el("link", { rel: "stylesheet", href: "hall.css" }));
  const dress = document.querySelector('link[href$="hall.css"]'), dressed = dress.sheet ? null : new Promise((r) => { dress.onload = dress.onerror = r; });
  leave();
  const stop = new AbortController(), shell = el("div"), names = el("div", { className: "hall-names", ariaHidden: "true" }), world = el("div", { className: "hall-world" }, shell, names), stage = el("div", { className: "hall-stage" }, world), box = el("div", { className: "hall-card", role: "tooltip", hidden: true }), parts = side();
  const map = document.createElementNS("http://www.w3.org/2000/svg", "svg"); map.setAttribute("class", "hall-map"); map.setAttribute("aria-hidden", "true");
  const me = S = { main, stage, map, world, shell, names, card: box, ...parts, stop, places: [], benches: [], cam: {}, goal: {}, dir: 0, all: true, least: 0.05 };
  main.style.height = `calc(100dvh - ${main.getBoundingClientRect().top + scrollY}px)`;      // the header is taller on a phone
  main.replaceChildren(stage, parts.side, tools(), map, box);
  fold(innerWidth < PHONE || !!kept().folded);
  for (const s of Object.values(parts.picks)) menu(s, { row: (o) => ({ note: o.dataset.why || "" }) });
  // What stood here last time stands here at once, however busy the computer is. What has changed since then comes a moment later.
  let data = last.get();
  const early = !!data;
  if (!early) for (;;) { try { data = await (await fetch("/api/hall")).json(); last.set(data); break; } catch { await new Promise((r) => setTimeout(r, 1500)); } if (S !== me) return; }
  // Without its stylesheet the hall has no height. Laid out then, everything stands in one long row, and a phone looks past it.
  if (dressed) { await Promise.race([dressed, new Promise((r) => setTimeout(r, 8000))]); fold(innerWidth < PHONE || !!kept().folded); }
  if (S !== me) return;         // somebody left the hall meanwhile
  const k = FINE / data.view.scale;
  me.view = data.view;
  me.sides = Object.fromEntries(Object.entries(data.view.sides).map(([side, v]) => [side, { x: v.x.map((n) => n * k), y: v.y.map((n) => n * k), z: v.z.map((n) => n * k) }]));
  me.dir = kept().straight ? 360 - LEAN : 0; me.v = me.sides[me.dir]; me.room = data.room; me.benches = data.benches; me.left = data.older || 0;
  lay(); open(); level(straight()); hands(stop.signal); mapped(stop.signal);
  addEventListener("look", () => { if (S !== me) return; if (me.room) anew(); }, { signal: stop.signal });
  main.classList.add("hall-ready");
  // The other three sides are fetched quietly, six at a time, so that turning shows them at once.
  setTimeout(() => {
    if (S !== me) return;
    const ahead = [90, 270, 180, straight() ? LEAN : -LEAN].map((d) => (me.dir + d + 360) % 360).flatMap((d) => me.benches.slice(0, MOST).filter((b) => b.picture).map((b) => file(b, false, d)).filter(Boolean));
    const next = () => { const src = S === me && ahead.shift(); if (src) { const i = new Image(); i.onload = i.onerror = next; i.src = src; } };
    for (let i = 0; i < 6; i++) next();
  }, 2500);
  me.later = setTimeout(refresh, early ? 0 : pause());
}
const last = {
  get() { try { const d = JSON.parse(localStorage.getItem(KEY + "-last")); return d?.view && d.benches?.length ? d : null; } catch { return null; } },
  set(d) { try { localStorage.setItem(KEY + "-last", JSON.stringify(d)); } catch {} },
  drop() { try { localStorage.removeItem(KEY + "-last"); } catch {} },
};

// The hall keeps asking what stands in it, so a job started elsewhere turns up by itself: often while something is running or
// still being drawn, seldom otherwise.
const pause = () => S.benches.some((b) => b.going || !b.picture) ? 2000 : 6000;
async function refresh() {
  const me = S;
  if (!me) return;
  if (document.hidden || me.awake || me.main.classList.contains("hall-dragging")) { me.later = setTimeout(refresh, 2000); return; }      // nobody looks, or a bay is being looked at
  let data;
  try { data = await (await fetch("/api/hall")).json(); } catch { data = null; }
  if (S !== me) return;
  if (data?.view) last.set(data);
  if (data?.view && data.view.version !== me.view.version) return show(me.main);      // the pictures are from another angle now: start again
  if (data?.view && !me.awake) {
    const mark = (list) => JSON.stringify(list.map((b) => [b.id, b.shows, b.picture, b.tile, b.done, b.going, b.runs, b.passes])), same = mark(data.benches) === mark(me.benches);
    const built = JSON.stringify(data.room) !== JSON.stringify(me.room);      // another hall has been rendered meanwhile
    me.benches = data.benches; me.left = data.older || 0; me.room = data.room;
    if (built) anew(); else if (!same) { const all = me.all; lay(); if (all) whole(true); else { paint(); films(); } }
  }
  me.later = setTimeout(refresh, pause());
}

// The page calls this when somebody goes elsewhere: nothing keeps playing or asking behind their back.
export function leave() {
  if (!S) return;
  clearTimeout(S.later); S.stop.abort();
  S.main.classList.remove("hall-ready", "hall-dragging");
  S = null;
}
