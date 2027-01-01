// One or two runs in 3D, with one time bar for all of them.
import * as THREE from "three";
import { OrbitControls } from "./vendor/OrbitControls.js";
import { icon } from "./icons.js";
import { menu } from "./menu.js";
import { colour, dark } from "./look.js";
import { dress, ease } from "./oak.js";
import { catalog, download, el, GONE, saved } from "./ui.js";

const shapes = {}, LINEAR = Float32Array.from({ length: 256 }, (_, i) => new THREE.Color().setRGB(i / 255, 0, 0, THREE.SRGBColorSpace).r);
function loadMeshes(body) {
  return shapes[body] ??= (async () => {
    const get = async (kind) => { const r = await fetch(`/api/mesh/${body}.${kind}`).catch(() => null); if (!r?.ok) throw new Error(catalog.bodies[body] ? "The robot's shapes didn't load. Try again in a moment." : GONE); return r; };
    const [index, raw] = await Promise.all([get("json").then((r) => r.json()), get("bin").then((r) => r.arrayBuffer())]);
    return Object.fromEntries(index.map((m) => {
      const g = new THREE.BufferGeometry(), p = new Int16Array(raw, m.pos, m.count * 3), v = new Float32Array(p.length);
      for (let i = 0; i < p.length; i++) v[i] = p[i] / 32767 * m.scale;
      g.setAttribute("position", new THREE.BufferAttribute(v, 3));
      g.setAttribute("normal", new THREE.BufferAttribute(new Int8Array(raw, m.normal, m.count * 3), 3, true));
      if (m.colour != null) {      // a scanned thing brings a colour for every corner, from its own picture
        const c = new Uint8Array(raw, m.colour, m.count * 3), lit = new Float32Array(c.length);
        for (let i = 0; i < c.length; i++) lit[i] = LINEAR[c[i]];
        g.setAttribute("color", new THREE.BufferAttribute(lit, 3));
      }
      return [m.name, g];
    }));
  })().catch((e) => { delete shapes[body]; throw e; });
}
function shape(g) {
  const [a, b, c] = g.size;
  if (g.kind === "box") return new THREE.BoxGeometry(2 * a, 2 * b, 2 * c);
  if (g.kind === "sphere") return new THREE.SphereGeometry(a, 32, 20);
  if (g.kind === "ellipsoid") return new THREE.SphereGeometry(1, 32, 20).scale(a, b, c);
  if (g.kind === "capsule") return new THREE.CapsuleGeometry(a, 2 * b, 12, 24).rotateX(Math.PI / 2);
  return new THREE.CylinderGeometry(a, a, 2 * b, 40).rotateX(Math.PI / 2);
}
// The place a job names to look from first, if all these runs have the same one: two pictures side by side are always seen from one side.
const startOf = (runs) => { const all = runs.map((r) => catalog.tasks?.[r.config.task]?.start); return all.every((s) => JSON.stringify(s) === JSON.stringify(all[0])) ? all[0] : undefined; };
const qa = new THREE.Quaternion(), qb = new THREE.Quaternion();

class Stage {
  constructor(changed) {
    this.canvas = el("canvas", { className: "view" });
    this.step = el("div", { className: "step" });
    this.root = el("div", { className: "stage wait" }, this.canvas, this.step);
    this.scene = new THREE.Scene();
    this.camera = new THREE.PerspectiveCamera(38, 1, 0.01, 20);
    this.camera.up.set(0, 0, 1);
    this.renderer = new THREE.WebGLRenderer({ canvas: this.canvas, antialias: true });
    this.renderer.setPixelRatio(Math.min(devicePixelRatio, 2));
    this.renderer.shadowMap.enabled = true;
    this.renderer.shadowMap.type = THREE.PCFSoftShadowMap;
    // The wheel scrolls the page, as everywhere else. Pinching, or the wheel with Ctrl or Cmd, brings the picture closer.
    this.canvas.addEventListener("wheel", (e) => { if (!e.ctrlKey && !e.metaKey) e.stopImmediatePropagation(); }, { passive: true });
    this.orbit = new OrbitControls(this.camera, this.canvas);
    const near = (name, words, by) => { const b = el("button", { type: "button", title: words, ariaLabel: words, onclick: () => this.closer(by) }); b.append(icon(name)); return b; };
    this.root.append(el("div", { className: "zoom" }, near("plus", "Closer", 0.8), near("minus", "Further away", 1.25)));
    this.orbit.maxPolarAngle = 1.55; this.orbit.minDistance = 0.3; this.orbit.maxDistance = 4;
    this.look(1);
    if (matchMedia("(pointer:coarse)").matches) this.canvas.style.touchAction = "pan-y";      // sideways turns the robot, up and down scrolls the page
    this.orbit.addEventListener("change", () => changed(this));
    const sky = new THREE.HemisphereLight(0xffffff, 0xb9c0c8), sun = new THREE.DirectionalLight(0xffffff);
    // At night the same bench with less light, on the page's own colour. A report is always by day.
    this.light = (night) => { sky.intensity = night ? 0.75 : 1.9; sun.intensity = night ? 1.5 : 2.2; this.scene.background = new THREE.Color(night === undefined ? "#e6ebeb" : colour("stage")); };
    this.light();
    sun.position.set(0.9, -0.9, 2.2); sun.target.position.set(0.35, 0, 0); sun.castShadow = true;
    sun.shadow.mapSize.set(2048, 2048); sun.shadow.radius = 4; sun.shadow.bias = -0.0004;
    Object.assign(sun.shadow.camera, { left: -1, right: 1, top: 1, bottom: -1, near: 0.5, far: 5 });
    this.scene.add(sky, sun, sun.target);
    this.robot = new THREE.Group(); this.scene.add(this.robot);
    new ResizeObserver(() => {
      const { clientWidth: w, clientHeight: h } = this.root;
      if (!w || !h) return;
      this.renderer.setSize(w, h, false); this.camera.aspect = w / h; this.camera.updateProjectionMatrix(); changed();
    }).observe(this.root);
  }
  async load(r) {
    this.next = r;
    const scans = [...new Set(r.geoms.filter((g) => g.kind === "mesh" && /^(scan|prop)_/.test(g.mesh)).map((g) => g.mesh))];      // scanned things and real products in this run
    const meshes = Object.assign({}, ...await Promise.all([r.config.body, ...scans].map((k) => loadMeshes(k)))), group = new THREE.Group();
    if (this.next !== r) return;      // something else was picked while these shapes loaded
    this.poses = new Float32Array(Uint8Array.from(atob(r.poses), (c) => c.charCodeAt(0)).buffer);
    this.count = this.poses.length / 7 / r.frames;
    this.bodies = Array.from({ length: this.count }, () => { const g = new THREE.Group(); group.add(g); return g; });
    for (const g of r.geoms) {
      const [cr, cg, cb, alpha] = g.rgba;
      const form = g.kind === "mesh" ? meshes[g.mesh] : shape(g), own = !!form?.attributes.color;
      if (!form) console.error(`No shape for ${g.mesh}`);      // the first real button was on the page for a night and nobody could see it
      const mesh = new THREE.Mesh(form, new THREE.MeshStandardMaterial({
        color: own ? 0xffffff : new THREE.Color().setRGB(cr, cg, cb, THREE.SRGBColorSpace), vertexColors: own, roughness: 0.6, metalness: 0.05, transparent: alpha < 1, opacity: alpha }));
      mesh.position.fromArray(g.pos); mesh.quaternion.set(g.quat[1], g.quat[2], g.quat[3], g.quat[0]);
      mesh.castShadow = g.body > 0; mesh.receiveShadow = true;
      this.bodies[g.body].add(mesh);
    }
    if (this.fine) { await dress(this, r, group); if (this.next !== r) return; }      // a report keeps the plain look: it is printed
    this.scene.remove(this.robot);
    const shared = new Set(Object.values(meshes));      // the robot's own shapes stay loaded for the next run
    this.robot.traverse((m) => { if (m.isMesh) { m.material.dispose(); if (!shared.has(m.geometry) && !m.geometry.userData.kept) m.geometry.dispose(); } });
    for (const g of shared) g.userData.kept = true;
    this.robot = group; this.scene.add(group); this.run = r; this.root.classList.remove("wait");
  }
  // The usual place to look from, or the same some way further back and up.
  // start: a job's own place, for things that are small beside the robot (startOf).
  look(far, start) {
    if (start) {
      const turn = start.azimuth * Math.PI / 180, tip = start.elevation * Math.PI / 180;
      this.orbit.target.fromArray(start.lookat);
      this.camera.position.copy(this.orbit.target).addScaledVector(new THREE.Vector3(Math.cos(tip) * Math.cos(turn), Math.cos(tip) * Math.sin(turn), Math.sin(tip)), -start.distance);
    } else {
      this.orbit.target.set(0.33, 0, 0.22 + (far - 1) * 0.6);
      this.camera.position.copy(this.orbit.target).addScaledVector(new THREE.Vector3(1.12, -1.15, 0.73), far);
    }
    this.orbit.update(); this.seen = [this.camera.position.clone(), this.orbit.target.clone()];
  }
  closer(by) {
    const at = this.orbit.target, away = this.camera.position.clone().sub(at), far = Math.min(this.orbit.maxDistance, Math.max(this.orbit.minDistance, away.length() * by));
    this.camera.position.copy(at).add(away.setLength(far)); this.orbit.update();
  }
  // Has somebody turned or moved the picture since then?
  get turned() { return this.camera.position.distanceTo(this.seen[0]) > 1e-3 || this.orbit.target.distanceTo(this.seen[1]) > 1e-3; }
  // How far back to stand so that a tall robot keeps its head.
  tall() {
    this.pose(0); this.robot.updateMatrixWorld(true);
    const high = [], eye = this.camera.clone(), p = new THREE.Vector3();
    this.robot.traverse((m) => {
      if (!m.isMesh) return;
      if (!m.geometry.boundingBox) m.geometry.computeBoundingBox();
      const { min, max } = m.geometry.boundingBox;
      for (let i = 0; i < 8; i++) { const c = new THREE.Vector3(i & 1 ? max.x : min.x, i & 2 ? max.y : min.y, i & 4 ? max.z : min.z).applyMatrix4(m.matrixWorld); if (c.z > 0.5) high.push(c); }
    });
    for (let far = 1; far < 2.5; far += 0.05) {
      const at = new THREE.Vector3(0.33, 0, 0.22 + (far - 1) * 0.6);
      eye.position.copy(at).addScaledVector(new THREE.Vector3(1.12, -1.15, 0.73), far); eye.lookAt(at); eye.updateMatrixWorld(true);
      if (high.every((c) => p.copy(c).project(eye).y < 0.96)) return far;
    }
    return 2.5;
  }
  draw(now) {
    this.pose(now);
    this.renderer.render(this.scene, this.camera);
  }
  pose(now) {
    const r = this.run;
    if (r) {
      const f = Math.min(now * r.fps, r.frames - 1), a = Math.floor(f), b = Math.min(a + 1, r.frames - 1), k = f - a, n = this.count, v = this.poses;
      for (let i = 0; i < n; i++) {
        // Each frame is one row per body: 3 numbers for position, then 4 for rotation.
        const p = 7 * (a * n + i), q = 7 * (b * n + i), body = this.bodies[i];
        body.position.set(v[p] + k * (v[q] - v[p]), v[p + 1] + k * (v[q + 1] - v[p + 1]), v[p + 2] + k * (v[q + 2] - v[p + 2]));
        qa.set(v[p + 4], v[p + 5], v[p + 6], v[p + 3]); qb.set(v[q + 4], v[q + 5], v[q + 6], v[q + 3]);
        body.quaternion.slerpQuaternions(qa, qb, k);
      }
      this.step.textContent = r.steps.filter(([t]) => t <= now + 1e-6).at(-1)?.[1] ?? "";
    }
  }
}

export class Player {
  constructor(host, count = 1) {
    this.now = 0; this.end = 0; this.playing = false; this.stale = true; this.ontime = () => {};
    this.stages = Array.from({ length: count }, () => new Stage((from) => {
      if (from && count > 1) for (const s of this.stages) if (s !== from) {      // both cameras look from the same side
        s.camera.position.copy(from.camera.position); s.orbit.target.copy(from.orbit.target); s.camera.lookAt(s.orbit.target);
      }
      this.stale = true;
    }));
    for (const s of this.stages) s.fine = true; const tick = ease(this.stages);
    this.play = el("button", { type: "button", className: "play", textContent: "Play", title: "Space", onclick: () => this.toggle() });
    this.slider = el("input", { type: "range", min: 0, max: 1, step: 1, value: 0, ariaLabel: "Time", oninput: () => this.seek(this.slider.value / 25) });
    this.marks = el("div", { className: "marks" });
    this.clock = el("span", { className: "clock", textContent: "0.0 s" });
    this.rate = el("select", { ariaLabel: "Playback speed" }, ...[[0.25, "¼×"], [0.5, "½×"], [1, "1×"], [2, "2×"]].map(([v, t]) => el("option", { value: v, textContent: t, selected: v === 1 })));
    this.busy = el("div", { className: "busy", hidden: true }); this.note = el("div", { className: "last" });
    this.root = el("div", { className: "player" }, el("div", { className: "stages" }, ...this.stages.map((s) => s.root), this.busy, this.note),
      el("div", { className: "bar" }, this.play, el("div", { className: "track" }, this.slider, this.marks), this.clock, this.rate));
    if (count > 1) this.stages.forEach((s, i) => s.root.append(el("span", { className: "tag", textContent: "AB"[i] })));
    host.replaceChildren(this.root); menu(this.rate);
    const lit = () => { for (const s of this.stages) s.light(dark()); this.stale = true; }; lit(); addEventListener("look", lit);
    let before = performance.now();
    const frame = (t) => {
      if (this.over) return;
      requestAnimationFrame(frame);
      const dt = Math.max(0, Math.min((t - before) / 1000, 0.1)); before = t;      // never backwards: on a busy computer the first frame is stamped before this player was made
      if (!this.root.offsetParent) return;      // another page is showing
      if (this.playing) { tick(); this.now += dt * this.rate.value; if (this.now >= this.end) { this.now = this.end; this.playing = false; } this.stale = true; }
      if (this.stale && !this.playing) for (const s of this.stages) s.renderer.shadowMap.needsUpdate = true;      // standing still, the shadow belongs to this very picture, on a slow device too
      if (this.stale) this.draw();
    };
    requestAnimationFrame(frame);
  }
  async load(...runs) {
    await Promise.all(runs.map((r, i) => this.stages[i].load(r)));
    if (runs.some((r, i) => this.stages[i].run !== r)) return;
    if (!this.stages.some((s) => s.turned)) { const far = Math.max(...this.stages.map((s) => s.tall())); for (const s of this.stages) s.look(far, startOf(runs)); }
    this.end = Math.max(...runs.map((r) => r.seconds)); this.now = 0; this.playing = this.end > 0; this.stale = true;
    this.root.firstChild.classList.toggle("still", !this.end);
    this.slider.max = Math.ceil(this.end * 25);
    this.marks.replaceChildren(...(runs.length > 1 ? [] : runs[0].steps.map(([t, name]) => { const i = el("i", { title: `${t} s ${name}` }); i.style.left = `${100 * t / this.end}%`; return i; })));
  }
  clear() {
    this.now = this.end = 0; this.playing = false; this.stale = true; this.marks.replaceChildren();
    for (const s of this.stages) { s.scene.remove(s.robot); s.run = null; s.step.textContent = ""; }
  }
  draw() {
    this.stale = false;
    for (const s of this.stages) s.draw(this.now);
    this.slider.value = Math.round(this.now * 25);
    this.clock.textContent = `${this.now.toFixed(1)} / ${this.end.toFixed(1)} s`;
    this.play.textContent = this.playing ? "Pause" : this.end && this.now >= this.end ? "Replay" : "Play";
    this.ontime(this.now, this.end);
  }
  // For a page that makes a new player each time: a browser allows only a few 3D pictures at once.
  close() { this.over = true; this.playing = false; for (const s of this.stages) { s.renderer.dispose(); s.renderer.forceContextLoss(); } }
  toggle() { if (!this.end) return; if (!this.playing && this.now >= this.end) this.now = 0; this.playing = !this.playing; this.stale = true; }
  seek(t) { this.playing = false; this.now = Math.min(Math.max(0, t), this.end); this.stale = true; }
}
// "Film": the run as an MP4, seen from where the page shows it now. Nothing where the browser can't make one.
export function filmButton(player, runs, title, sides = []) {
  if (typeof VideoEncoder !== "function") return null;
  const b = download("Film", async () => {
    if (b.disabled) return; const word = b.lastChild; b.disabled = true; player.playing = false;
    try {
      const { movie } = await import("./movie.js"), views = player.stages.map((s) => [s.camera.position.clone(), s.orbit.target.clone(), s.camera.zoom]);
      const film = await movie(runs, title, { views, sides, onprogress: (part) => { word.textContent = `Film, ${Math.round(100 * part)} %`; } });
      const a = el("a", { href: URL.createObjectURL(film), download: `${title.replace(/[^\p{L}\p{N}]+/gu, "-").replace(/^-|-$/g, "").toLowerCase()}.mp4` }); a.click(); setTimeout(() => URL.revokeObjectURL(a.href), 60000); saved(`Saved: ${a.download}`);
    } catch { word.textContent = "No film here"; setTimeout(() => { word.textContent = "Film"; }, 3000); return; } finally { b.disabled = false; }
    word.textContent = "Film";
  }, "An MP4 of this run, as you see it now");
  return b;
}
// A stage off the page, for a film to keep. view: [camera position, what it looks at, zoom] from the one on the page.
export async function offstage(run, w, h, view) {
  const s = new Stage(() => {}); s.fine = true; s.renderer.setPixelRatio(1); s.renderer.setSize(w, h, false); s.camera.aspect = w / h; s.camera.updateProjectionMatrix();
  await s.load(run); s.light(dark());
  if (view) { s.camera.position.copy(view[0]); s.orbit.target.copy(view[1]); s.camera.zoom = view[2]; s.camera.updateProjectionMatrix(); s.camera.lookAt(s.orbit.target); s.orbit.update(); } else s.look(s.tall(), startOf([run]));
  return s;
}
// One still picture of a scene, drawn off the page, for a report.
export async function still(scene, now = 0, w = 1200, h = 640) {
  const s = new Stage(() => {});
  try {
    s.renderer.setPixelRatio(1); s.renderer.setSize(w, h, false); s.camera.aspect = w / h; s.camera.updateProjectionMatrix();
    await s.load(scene); s.look(s.tall(), startOf([scene])); s.draw(now);
    return s.canvas.toDataURL("image/jpeg", 0.85);      // read in the same go as it was drawn, before the browser clears it
  } finally { s.renderer.dispose(); s.renderer.forceContextLoss(); }
}
