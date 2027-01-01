// One finished run, or two side by side, for somebody who was sent the link: the picture fills the window, the form is behind one
// button. It opens shortly before the moment that counts. Where a brain holds an idea of where a thing is (r.thinks, one entry for
// each frame: { body, name, pos }), that place is drawn as a dashed outline over the picture.
//   show(host, a, b)   a, b: ids of runs, b may be missing. Gives the player, for the keys
//   leave()            stops it
import * as THREE from "three";
import { api, catalog, changed, el, fields, GONE, gone, happened, knows, named, robotBeside, trouble } from "./ui.js";
import { Player } from "./player.js";
import { table } from "./pair.js";

document.head.append(el("link", { rel: "stylesheet", href: "film.css" }));
const NS = "http://www.w3.org/2000/svg", still = matchMedia("(prefers-reduced-motion:reduce)");
const APART = 0.008;      // metres: closer than this, the place it believes and the real one are the same to the eye
const WENT = { "It lost its grip": "Lost its grip", "The gripper closed on nothing": "Closed on nothing" };
const LARGE = 0.2;       // metres: a line round a whole cupboard says nothing about where the hand is going
// The scene's own names, as a person would say them. Four blocks are block1 to block4 there.
const FIXED = /^(handle|drawer|door|cupboard|button|lever|switch|knob|crank|key|rack|holder|socket)/;      // built in: part of it is inside something, so a line round it looks wrong where nothing is wrong
const SAY = { base: "lower block", orange: "orange tray", blue: "blue tray", mark: "spot" }, called = (name) => SAY[name] ?? name.replace(/\d+$/, "").replaceAll("_", " ");
let open = "", player, from = 0, till = 0, rest;

const verdict = (r) => el("span", { className: "film-went " + (r.passed ? "good" : "bad"), textContent: r.passed ? "Passed" : "Failed" });
const at = (s, frame, body) => { const v = s.poses, p = 7 * (Math.min(frame, s.run.frames - 1) * s.count + body); return new THREE.Vector3(v[p], v[p + 1], v[p + 2]); };
// How big a thing is, across, from its own shapes.
function wide(s, body) { const b = new THREE.Box3(); for (const m of s.bodies[body].children) { m.updateMatrix(); m.geometry.computeBoundingBox(); b.union(m.geometry.boundingBox.clone().applyMatrix4(m.matrix)); } return b.isEmpty() ? 0 : b.getSize(new THREE.Vector3()).length(); }
// The thing the job is about: what the brain's first idea is about, or else whatever isn't part of the robot and moves furthest.
function subject(s) {
  const first = s.run.thinks?.find(Boolean); if (first) return first.body;
  const own = new Set(s.run.geoms.filter((g) => g.kind === "mesh" && !/^(scan|prop)_/.test(g.mesh ?? g.name ?? "")).map((g) => g.body)), loose = [...new Set(s.run.geoms.map((g) => g.body))].filter((b) => b && !own.has(b));
  const far = (b) => { const a = at(s, 0, b); let most = 0; for (let f = 0; f < s.run.frames; f += 5) most = Math.max(most, at(s, f, b).distanceTo(a)); return most; };
  return loose.sort((a, b) => far(b) - far(a))[0];
}
const slips = (r) => r.events.filter(([, what]) => WENT[what]);
// From shortly before the first thing that happens to it, to shortly after the last thing that went wrong. A pass runs to its end.
function span(r) {
  const wrong = slips(r), known = [r.knocked, wrong[0]?.[0]].filter((t) => typeof t === "number"), first = known.length ? Math.min(...known) : r.passed ? 0 : r.seconds - 2;
  return [Math.max(0, first - 0.6), r.passed || !wrong.length ? r.seconds : Math.min(r.seconds, wrong.at(-1)[0] + 1.2)];
}
// Look where it happens: the thing's way in that time, and where it was believed to be. The side one looks from stays the usual one.
function aim(stages) {
  if (stages.every((s) => s.run.seconds < 1.5)) { const far = Math.max(...stages.map((s) => s.tall())); for (const s of stages) s.look(far); return; }      // refused before the first step: nothing to look at closely, so the whole robot
  const box = new THREE.Box3(); let size = 0;
  for (const s of stages) {
    const b = subject(s), r = s.run; if (b == null) return; size = Math.max(size, wide(s, b));
    for (let f = Math.floor(from * r.fps); f <= Math.min(r.frames - 1, till * r.fps); f += 3) { box.expandByPoint(at(s, f, b)); const t = r.thinks?.[f]; if (t?.body === b) box.expandByPoint(new THREE.Vector3(...t.pos)); }
  }
  const ball = box.getBoundingSphere(new THREE.Sphere());
  for (const s of stages) {
    s.look(1); const away = s.camera.position.clone().sub(s.orbit.target); s.orbit.target.copy(ball.center); s.orbit.target.z += 0.03; s.camera.position.copy(s.orbit.target).add(away);
    const half = away.length() * Math.tan(THREE.MathUtils.degToRad(s.camera.fov / 2)) * Math.min(1, s.camera.aspect); s.camera.zoom = Math.min(4.6, Math.max(1, half / (ball.radius + size / 2 + 0.085))); s.camera.updateProjectionMatrix(); s.orbit.update();
    s.seen = [s.camera.position.clone(), s.orbit.target.clone()];
  }
}

// The outline, drawn flat over the picture: thick dashes, which the 3D library can't do.
function hull(points) {
  const p = [...points].sort((a, b) => a.x - b.x || a.y - b.y), turn = (o, a, b) => (a.x - o.x) * (b.y - o.y) - (a.y - o.y) * (b.x - o.x);
  const side = (list) => { const h = []; for (const q of list) { while (h.length > 1 && turn(h.at(-2), h.at(-1), q) <= 0) h.pop(); h.push(q); } h.pop(); return h; };
  return p.length < 3 ? p : [...side(p), ...side(p.reverse())];
}
const path = (list, shut) => list.length ? "M" + list.map((p) => `${p.x.toFixed(1)} ${p.y.toFixed(1)}`).join("L") + (shut ? "Z" : "") : "";
function overlay(s) {
  const svg = document.createElementNS(NS, "svg"), fill = document.createElementNS(NS, "path"), line = document.createElementNS(NS, "path"), believed = el("div", { className: "film-say believed" }), real = el("div", { className: "film-say real" });
  svg.setAttribute("class", "film-lines"); svg.append(fill, line); s.root.append(svg, el("div", { className: "film-says" }, believed, real));
  const spot = new THREE.Vector3(), flat = (v) => { v.project(s.camera); return { x: (v.x + 1) / 2 * s.root.clientWidth, y: (1 - v.y) / 2 * s.root.clientHeight }; };
  // The thing upright at a place, as points on the screen: its outer line, and the edges of a box that face us.
  function drawn(body, pos) {
    const all = [], edges = [], q = 7 * body + 3, v = s.poses, moved = new THREE.Matrix4().makeRotationFromQuaternion(new THREE.Quaternion(v[q + 1], v[q + 2], v[q + 3], v[q])).setPosition(...pos);      // turned as it stood at the start: no brain holds an idea of the turn
    for (const m of s.bodies[body].children) {
      m.updateMatrix(); const g = m.geometry, p = g.attributes.position, turn = moved.clone().multiply(m.matrix), step = Math.max(1, Math.floor(p.count / 400));
      for (let i = 0; i < p.count; i += step) all.push(flat(spot.fromBufferAttribute(p, i).multiplyScalar(1).applyMatrix4(turn).clone()));
      if (g.type === "BoxGeometry" && s.bodies[body].children.length === 1) {
        const { width: w, height: h, depth: d } = g.parameters, corner = (x, y, z) => new THREE.Vector3(x * w / 2, y * h / 2, z * d / 2).applyMatrix4(turn);
        const near = [-1, 1].flatMap((x) => [-1, 1].flatMap((y) => [-1, 1].map((z) => [x, y, z]))).sort((a, b) => corner(...a).distanceTo(s.camera.position) - corner(...b).distanceTo(s.camera.position))[0];
        for (const i of [0, 1, 2]) edges.push([flat(corner(...near)), flat(corner(...near.map((v, k) => k === i ? -v : v)))]);
      }
    }
    return { outer: hull(all), edges };
  }
  // Only what the hand takes or moves, one after the other when there are several. What it stands on or goes to is drawn when it is somewhere else than believed.
  const r0 = s.run, bodies = [...new Set(r0.thinks.filter(Boolean).map((t) => t.body))], names = new Map(r0.thinks.filter(Boolean).map((t) => [t.body, t.name])), takes = new Set(bodies.filter((b) => { const a = at(s, 0, b); if (!FIXED.test(names.get(b))) for (let f = 0; f < r0.frames; f += 4) if (at(s, f, b).distanceTo(a) > 0.02) return true; return false; })), big = new Set(bodies.filter((b) => wide(s, b) > LARGE));
  return (now) => {
    const r = s.run, f = Math.min(r.frames - 1, Math.round(now * r.fps)), t = r.thinks?.[f], here = t && at(s, f, t.body), off = t ? Math.hypot(here.x - t.pos[0], here.y - t.pos[1]) : 0, seen = t && !big.has(t.body) && (takes.has(t.body) || off > APART);
    svg.classList.toggle("off", !seen); svg.classList.toggle("right", off <= APART); believed.classList.toggle("right", off <= APART); believed.hidden = !seen; real.hidden = !seen || off <= APART; if (!seen) return;
    const { outer, edges } = drawn(t.body, t.pos); fill.setAttribute("d", path(outer, true)); line.setAttribute("d", path(outer, true) + edges.map((e) => path(e)).join(""));
    believed.textContent = `Where it thinks the ${called(t.name)} is`; real.textContent = `Where the ${called(t.name)} is, ${Math.round(off * 1000)} mm away`;
    const xs = outer.map((p) => p.x), ys = outer.map((p) => p.y), low = Math.max(...ys), left = Math.min(...xs), own = drawn(t.body, here.toArray()).outer, right = Math.max(...own.map((p) => p.x), ...xs), h = believed.offsetHeight;
    const keep = (x, y, e) => { e.style.left = `${Math.min(s.root.clientWidth - e.offsetWidth - 16, Math.max(16, x))}px`; e.style.top = `${Math.min(s.root.clientHeight - h - 16, Math.max(80, y))}px`; };
    if (s.root.clientWidth < 700) { const x = (left + right) / 2; keep(x - believed.offsetWidth / 2, low + 14, believed); keep(x - real.offsetWidth / 2, low + 22 + h, real); return; }      // no room beside it: below it
    keep(left - believed.offsetWidth - 20, low - h, believed); keep(right + 20, Math.max(...own.map((p) => p.y)) - h, real);
  };
}

// What sets the two apart, in words for each: first the brain, then the simulator, the robot, the settings.
function apart(r, other) {
  const c = r.config, d = other.config, brain = catalog.brains[c.brain];
  if (c.brain !== d.brain) return [knows(c.brain, c.task) || brain.about.split(/(?<=\.) /)[0].replace(/\.$/, ""), brain.name];
  if ((c.sim ?? "mujoco") !== (d.sim ?? "mujoco")) return [named({ sim: c.sim ?? "mujoco" }, "sim"), "Simulator"];
  if (c.body !== d.body) return [robotBeside(c, d), "Robot"];
  const mine = changed(c), theirs = changed(d), own = mine.filter((t) => !theirs.includes(t));
  return [own.join(", ") || "The usual settings", ""];
}
function marks(runs, end) {
  const list = runs.length > 1 ? [...typeof runs[0].knocked === "number" && runs[0].knocked === runs[1].knocked ? [[runs[0].knocked, "Both knocked"]] : []] : [...typeof runs[0].knocked === "number" ? [[runs[0].knocked, "Knocked"]] : [], ...slips(runs[0]).map(([t, what]) => [t, WENT[what]])];
  const room = innerWidth < 700 ? 0.62 : 0.16; let last = -1;      // on a phone there is room for one word or two that stand far apart
  return list.map(([t, words]) => { const where = t / end, fits = where - last > room, i = el("i", {}, fits ? el("span", { textContent: words }) : null); if (fits) last = where; i.style.left = `${100 * where}%`; return i; });
}

export async function show(host, a, b) {
  const ids = [a, b].filter(Boolean), key = ids.join("/"); if (open === key && player) { player.root.scrollIntoView(); player.playing = !still.matches; return player; }
  leave(); open = key; host.replaceChildren(el("p", { className: "film-wait", textContent: "Loading" }));
  try {
    const runs = await Promise.all(ids.map((id) => api("/api/runs/" + id))); if (open !== key) return null;
    if (runs.some(gone)) throw new Error(GONE);
    const two = runs.length > 1, box = el("div"), title = two && runs[0].title !== runs[1].title ? named(runs[0].config, "task") : runs[0].title ?? named(runs[0].config, "task");
    const onward = () => el("a", { className: "btn main", href: two ? `#/compare/${key}` : "#" + a, textContent: two ? "Open the comparison" : "Change something and run it", onclick: (e) => { if (two && player) e.currentTarget.href = `#/compare/${key}?t=${player.now.toFixed(2)}`; } });      // on a phone it stands below the picture
    const why = (r) => r.passed ? trouble(r) : r.why;
    host.replaceChildren(el("div", { className: `film${two ? " two" : ""}` },
      el("div", { className: "film-top" }, el("a", { href: "#", className: "home", ariaLabel: "Jig", innerHTML: '<svg class="mark" aria-hidden="true"><use href="logo/word.svg#word"/></svg>' }), el("h1", { textContent: title }), two ? null : verdict(runs[0]), !two && why(runs[0]) && (runs[0].seconds < 1.5 || !runs[0].passed) ? el("p", { className: "film-why", textContent: runs[0].seconds < 1.5 ? why(runs[0]) : happened(runs[0]).say }) : null,
        onward()),
      two ? el("div", { className: "film-heads" }, ...runs.map((r, i) => { const [big, small] = apart(r, runs[1 - i]); return el("div", {}, el("strong", { textContent: big }), small ? el("small", { textContent: small }) : null); })) : null, box),
      el("div", { className: "film-more" }, onward(), two ? el("div", { className: "box" }, table(runs)) : why(runs[0]) ? el("p", { textContent: why(runs[0]) }) : null));
    const p = new Player(box, runs.length); player = p; document.title = `${title} · Jig`;
    await p.load(...runs); if (open !== key) return null;
    p.stages.forEach((s, i) => { s.root.querySelector(".tag")?.remove(); if (two) s.root.append(el("div", { className: "film-foot" }, verdict(runs[i]), el("strong", { textContent: apart(runs[i], runs[1 - i])[0] }))); });      // the words again: on a phone the pictures stand below each other
    const spans = runs.map(span); from = Math.min(...spans.map((x) => x[0])); till = Math.max(...spans.map((x) => x[1]));
    aim(p.stages); const lines = two ? [] : p.stages.filter((s) => s.run.thinks).map(overlay);
    p.marks.replaceChildren(...marks(runs, p.end)); p.now = from; p.playing = !still.matches; p.stale = true;
    p.ontime = (now) => {
      for (const l of lines) l(now);
      if (p.playing && now >= till) p.playing = false;
      if (!p.playing && now >= till && now < till + 0.2 && !still.matches && !rest) rest = setTimeout(() => { rest = 0; if (open === key && !p.playing && p.now >= till) { p.now = from; p.playing = true; p.stale = true; } }, 1600);      // and once more from just before it
    };
    new ResizeObserver(() => { if (!p.stages.some((s) => s.turned)) aim(p.stages); p.stale = true; }).observe(p.root);
    return p;
  } catch (e) { if (open === key) { open = ""; host.replaceChildren(el("p", { className: "film-wait", textContent: e.status === 404 ? "That run is gone." : e.message }), el("p", { className: "film-wait" }, el("a", { href: "#/runs", textContent: "All runs" }))); } return null; }
}
export function leave() { clearTimeout(rest); rest = 0; open = ""; if (player) { player.close(); player = null; } }
