// The look of every run in 3D: an oak table, a low sun from behind, soft light from above, and something for the robot to mirror.
// Lamps and wood after the rendered bench (oak.jpg is drawn by a script of ours, no third-party picture).
import * as THREE from "three";
import { dark } from "./look.js";

// Where from, seen from the table (z is up), colour and strength, by day and by night.
const LAMPS = [
  { from: [-0.5747, 0.2873, 0.7663], day: [[1, 0.95, 0.88], 2.0], night: [[0.69, 0.86, 1], 1.2] },      // the only one that throws a shadow
  { from: [0, -0.1197, 0.9928], day: [[1, 0.985, 0.97], 0.7], night: [[1, 0.865, 0.68], 1.0] },
];
const SKY = { day: 0.85, night: 0.35 }, AIR = { day: "#dfe3e1", night: "#1b2623" }, TILE = 0.7;      // metres one tile of wood covers
let wood;
const oak = () => wood ??= new THREE.TextureLoader().loadAsync("oak.jpg").then((t) => { t.colorSpace = THREE.SRGBColorSpace; t.wrapS = t.wrapT = THREE.RepeatWrapping; t.anisotropy = 4; return t; }).catch(() => { wood = null; return null; });

// A small room with bright panels, drawn once, for reflections on the robot's shell.
function room(renderer) {
  const scene = new THREE.Scene(), box = new THREE.Mesh(new THREE.BoxGeometry(8, 8, 5), new THREE.MeshBasicMaterial({ color: "#8d9693", side: THREE.BackSide })); scene.add(box);
  const panel = (x, y, z, w, h, strong) => { const m = new THREE.Mesh(new THREE.PlaneGeometry(w, h), new THREE.MeshBasicMaterial({ color: new THREE.Color(strong, strong, strong), side: THREE.DoubleSide })); m.position.set(x, y, z); m.lookAt(0, 0, 0); scene.add(m); };
  panel(0, -0.4, 2.4, 3.2, 2.2, 5); panel(-3, 1.8, 1.6, 1.6, 2.6, 4); panel(0.5, -3.8, 0.8, 3.6, 1.6, 2.5);
  const maker = new THREE.PMREMGenerator(renderer), made = maker.fromScene(scene, 0.03).texture; maker.dispose(); scene.traverse((m) => { m.geometry?.dispose(); m.material?.dispose(); }); return made;
}
// Wood on every side in its own size, the grain along the longer side.
function board(g) {
  const { width: w, height: h, depth: d } = g.parameters, uv = g.attributes.uv, n = g.attributes.normal, p = g.attributes.position;
  for (let i = 0; i < uv.count; i++) { const x = p.getX(i), y = p.getY(i), z = p.getZ(i), up = Math.abs(n.getZ(i)) > 0.5, side = Math.abs(n.getX(i)) > 0.5; uv.setXY(i, (up ? (h > w ? y : x) : side ? y : x) / TILE, (up ? (h > w ? x : y) : z) / TILE); }
  uv.needsUpdate = true;
}
// A soft dark patch where the robot is bolted down.
let patch;
function foot(x, y) {
  if (!patch) { const c = document.createElement("canvas"); c.width = c.height = 128; const d = c.getContext("2d"), g = d.createRadialGradient(64, 64, 20, 64, 64, 64); g.addColorStop(0, "rgba(30,20,10,.55)"); g.addColorStop(1, "rgba(30,20,10,0)"); d.fillStyle = g; d.fillRect(0, 0, 128, 128); patch = new THREE.CanvasTexture(c); }
  const m = new THREE.Mesh(new THREE.PlaneGeometry(0.34, 0.34), new THREE.MeshBasicMaterial({ map: patch, transparent: true, depthWrite: false })); m.position.set(x, y, 0.0012); return m;
}

// The lamps and the reflections, once for each picture.
function lamps(s) {
  for (const l of s.scene.children.filter((x) => x.isLight)) { s.scene.remove(l, ...l.target ? [l.target] : []); l.dispose?.(); }
  s.renderer.toneMapping = THREE.NeutralToneMapping; s.renderer.shadowMap.type = THREE.VSMShadowMap; s.scene.environment = room(s.renderer);
  const middle = new THREE.Vector3(0.4, 0, 0), sky = new THREE.HemisphereLight(0xffffff, 0xc4bdb4), all = LAMPS.map(({ from }, i) => { const l = new THREE.DirectionalLight(); l.position.copy(middle).addScaledVector(new THREE.Vector3(...from), 2.4); l.target.position.copy(middle); l.castShadow = !i; s.scene.add(l, l.target); return l; });
  s.scene.add(sky); const { shadow } = all[0]; shadow.mapSize.setScalar(512); shadow.radius = 2.5; shadow.blurSamples = 8; shadow.bias = -0.0003; shadow.normalBias = 0.004;      // small and blurred: soft, and a sixteenth of the work of a sharp one
  Object.assign(shadow.camera, { left: -0.95, right: 0.95, top: 0.95, bottom: -0.95, near: 0.6, far: 4.4 });
  s.light = (night) => { const k = night ? "night" : "day"; LAMPS.forEach((l, i) => { all[i].color.setRGB(...l[k][0]); all[i].intensity = l[k][1]; }); sky.intensity = SKY[k]; s.scene.environmentIntensity = night ? 0.32 : 0.5; s.scene.background = new THREE.Color(AIR[k]); };
  s.light(dark()); s.lit = true;
}
// A run that is about to be shown: group holds its things, s.bodies one group for each body.
export async function dress(s, r, group) {
  const map = await oak(); if (!s.lit) lamps(s);
  for (const [i, body] of s.bodies.entries()) { const geoms = r.geoms.filter((g) => g.body === i); for (const [n, m] of [...body.children].entries()) {
    const g = geoms[n];
    if (!i && g?.kind === "box" && g.size[2] <= 0.03 && g.size[1] > 0.3) { if (map) { board(m.geometry); m.material.map = map; m.material.color.set("#d3cfcb"); m.material.roughness = 0.6; m.material.metalness = 0; } m.castShadow = false; }
    else m.material.roughness = g?.kind === "mesh" ? 0.36 : 0.5;
  } }
  const base = r.geoms.find((g) => g.kind === "mesh"), v = s.poses, p = 7 * base?.body; if (base && Math.abs(v[p + 2]) < 0.02) group.add(foot(v[p], v[p + 1]));
}

// On a device that can't keep up it is drawn more simply: first with fewer points, then with the shadow only every third picture.
// tick() with every picture of a running film.
export function ease(stages) {
  let last = 0, times = [], step = 0, n = 0;
  return () => {
    const now = performance.now(), dt = now - last; last = now; n++;
    if (step > 1 && n % 3 === 0) for (const s of stages) s.renderer.shadowMap.needsUpdate = true;
    if (step > 1 || dt > 5000) return;      // longer: it stood still in between
    if (times.push(dt) < 12) return;      // few, so that the slowest devices don't wait longest for it
    const middle = times.sort((a, b) => a - b)[6]; times = []; if (middle < 45) return;      // 25 pictures a second is as many as a run has
    step++; for (const s of stages) if (step === 1) s.renderer.setPixelRatio(1); else s.renderer.shadowMap.autoUpdate = false;
  };
}
