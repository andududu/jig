// The scan part of "Your own object". After Keep, done receives the kept scan: { scan (its key), name, size_mm: { size, depth, height }, source, ... }.
import * as THREE from "three";
import { api, el } from "./ui.js";
import { colour } from "./look.js";
import { menu } from "./menu.js";

document.head.append(el("link", { rel: "stylesheet", href: new URL("./scan.css", import.meta.url) }));

// Same corner layout as player.js, here in millimetres to match the rulers.
const linear = Float32Array.from({ length: 256 }, (_, i) => new THREE.Color().setRGB(i / 255, 0, 0, THREE.SRGBColorSpace).r);
async function shapes(key, signal) {
  const get = async (ext) => {
    const r = await fetch(`/api/scans/${key}.${ext}`, { signal });
    if (!r.ok) throw new Error("The picture didn’t load. Give the file again.");
    return ext === "bin" ? r.arrayBuffer() : r.json();
  };
  const [index, raw] = await Promise.all([get("json"), get("bin")]);
  return Object.fromEntries(index.map((m) => {
    const g = new THREE.BufferGeometry(), n = m.count * 3;
    const xyz = Float32Array.from(new Int16Array(raw, m.pos, n), (v) => v * m.scale * 1000 / 32767);
    g.setAttribute("position", new THREE.BufferAttribute(xyz, 3));
    g.setAttribute("normal", new THREE.BufferAttribute(new Int8Array(raw, m.normal, n), 3, true));
    if (m.colour != null) {
      const rgb = Float32Array.from(new Uint8Array(raw, m.colour, n), (v) => linear[v]);
      g.setAttribute("color", new THREE.BufferAttribute(rgb, 3));
    }
    return [m.name, g];
  }));
}

// A hand to compare with, 190 mm from wrist to fingertip, in the same plane as the centre of the object. Drawn by us from a few thick strokes:
// points in mm from the top left and how wide the stroke is there. Only the 190 is a measure, the rest is drawn by eye.
const HAND = [[22, [50, 156], [26, 130], [14, 106]], [18, [44, 120], [34, 29]], [19, [61, 118], [60, 9.5]], [18, [78, 118], [85, 26]], [15, [90, 128], [107, 61]], [32, [51, 127], [61, 170], [76, 170], [82, 130], [51, 127]], [47, [68, 140], [68, 215]]];
// Their common outline: everything thick, then the same a little thinner taken out again.
function outline(scale, colour) {
  const sheet = document.createElement("canvas"), dots = scale * devicePixelRatio, ctx = sheet.getContext("2d"), line = 1.4 / scale;
  sheet.width = Math.ceil(120 * dots); sheet.height = Math.ceil(190 * dots);
  ctx.scale(dots, dots); ctx.lineCap = ctx.lineJoin = "round"; ctx.strokeStyle = colour;
  for (const less of [0, 2 * line]) {
    for (const [wide, ...points] of HAND) { ctx.lineWidth = wide - less; ctx.beginPath(); for (const p of points) ctx.lineTo(...p); ctx.stroke(); }
    ctx.globalCompositeOperation = "destination-out";
  }
  return sheet;
}

function preview(host, scan, parts, overlay, pause) {
  const [w, d, h] = scan.size_mm, span = Math.hypot(w, d);
  const scene = new THREE.Scene(), camera = new THREE.OrthographicCamera(), turn = new THREE.Group();
  const surface = parts[`scan_${scan.key}`], model = new THREE.Mesh(surface, new THREE.MeshStandardMaterial({
    vertexColors: !!surface.attributes.color, side: THREE.DoubleSide,
  }));
  const pieces = new THREE.Mesh(parts.pieces, new THREE.MeshBasicMaterial({
    transparent: true, opacity: 0.35, depthTest: false, depthWrite: false,
  }));
  const edges = new THREE.LineSegments(new THREE.EdgesGeometry(parts.pieces, 12), new THREE.LineBasicMaterial({ depthTest: false, transparent: true, opacity: 0.85 }));
  turn.add(model, pieces, edges);
  const sun = new THREE.DirectionalLight(undefined, 2.1);
  sun.position.set(-2, -3, 4);
  scene.add(turn, new THREE.HemisphereLight(undefined, undefined, 1.95), sun);
  let renderer;
  try { renderer = new THREE.WebGLRenderer({ antialias: true, alpha: true }); }
  catch { throw new Error("This browser couldn’t draw the scan in 3D."); }
  const ruler = el("canvas"), ctx = ruler.getContext("2d");
  host.replaceChildren(ruler, renderer.domElement);
  host.ariaLabel = `From the scan, ${w} mm wide, ${d} mm deep and ${h} mm high. The hand is 190 mm long.`;

  let width, height, scale, x, base, colours, visible = false, frame, last = 0;
  const tilt = 0.22, sin = Math.sin(tilt), cos = Math.cos(tilt);
  camera.up.set(0, 0, 1);
  camera.position.set(0, -2000 * cos, 2000 * sin);
  camera.lookAt(0, 0, 0);
  turn.rotation.z = -1.26;

  function light() {
    colours = Object.fromEntries(["ink", "dim", "floor", "floor-line", "line-strong", "mint", "accent"].map((k) => [k, colour(k)]));
    if (!surface.attributes.color) model.material.color.set(colour("object"));
    pieces.material.color.set(colour("a"));
    edges.material.color.set(colours.accent);
    draw();
  }
  function fit() {
    width = host.clientWidth; height = host.clientHeight;
    if (width < 100 || height < 100) return;
    const ratio = Math.min(devicePixelRatio, 2);
    renderer.setPixelRatio(ratio);
    renderer.setSize(width, height, false);
    ruler.width = width * ratio; ruler.height = height * ratio;
    ctx.scale(ratio, ratio);
    const radius = span / 2, gap = Math.min(60, width * 0.08);
    scale = Math.min((width - 52 - gap) / (span + 123), (height - 62) / (Math.max(h * cos + radius * sin, 190) + radius * sin));
    x = (width - (123 * scale + gap) + 24) / 2;
    base = height - 45 - radius * sin * scale;
    const y = base - h * scale * cos / 2;
    Object.assign(camera, { left: -x / scale, right: (width - x) / scale, top: y / scale, bottom: (y - height) / scale, far: 4000 });
    camera.updateProjectionMatrix();
    draw();
  }

  // The two near edges of the footprint turn with the object. Keep their labels clear even end-on.
  function measure() {
    const r = span * scale / 2, top = base - h * cos * scale;
    const left = x - r - 12, palm = x + r + Math.min(60, width * 0.08);
    const line = (...points) => {
      ctx.beginPath();
      for (const [a, b] of points) ctx.lineTo(a, b);
      ctx.stroke();
    };
    ctx.clearRect(0, 0, width, height);
    ctx.fillStyle = colours.floor;
    ctx.fillRect(0, base - r * sin - 10, width, height);
    ctx.strokeStyle = colours["floor-line"];
    line([0, base - r * sin - 10], [width, base - r * sin - 10]);
    ctx.fillStyle = colours["line-strong"];
    ctx.globalAlpha = 0.22;
    ctx.beginPath();
    ctx.ellipse(x, base, r * 0.84, r * sin * 0.75, 0, 0, 2 * Math.PI);
    ctx.fill();
    ctx.globalAlpha = 1;
    ctx.drawImage(outline(scale, colours["line-strong"]), palm, base - 190 * scale, 120 * scale, 190 * scale);
    ctx.font = "12px system-ui";
    ctx.textAlign = "center";
    ctx.fillStyle = colours.dim;
    ctx.fillText("190 mm", Math.min(width - 29, palm + 61 * scale), base + 19);
    ctx.strokeStyle = colours.dim;
    ctx.fillStyle = colours.ink;
    line([left, base], [left, top]);
    for (const y of [top, base]) line([left - 4, y], [left + 4, y]);
    ctx.save();
    ctx.translate(left - 7, Math.min(height - 72, (base + top) / 2));
    ctx.rotate(-Math.PI / 2);
    ctx.fillText(`Height ${h} mm`, 0, 0);
    ctx.restore();

    const a = turn.rotation.z, c = Math.cos(a), s = Math.sin(a);
    const u = -Math.sign(s || 1) * w * scale / 2, v = -Math.sign(c || 1) * d * scale / 2;
    const point = (i, j) => [x + i * c - j * s, base + 7 - (i * s + j * c) * sin];
    const corner = point(u, v);
    const mid = Math.max(103, x);
    for (const [end, centre, label] of [[point(-u, v), point(0, v), `Width ${w} mm`], [point(u, -v), point(u, 0), `Depth ${d} mm`]]) {
      const tx = mid + (end[0] < corner[0] ? -1 : 1) * Math.max(53, r * 0.58);
      line(end, corner);
      line(centre, [tx, height - 27]);
      ctx.fillText(label, tx, height - 11);
    }
  }
  function draw() {
    if (!visible || width < 100 || height < 100 || !scale) return;
    pieces.visible = edges.visible = overlay.checked;
    measure();
    renderer.render(scene, camera);
  }
  function tick(now) {
    if (now - last >= 40) {
      turn.rotation.z += Math.min(now - last, 100) * 0.00032;
      last = now;
      draw();
    }
    frame = requestAnimationFrame(tick);
  }
  function play() {
    cancelAnimationFrame(frame);
    pause.textContent = pause.dataset.still ? "Spin" : "Pause";
    if (visible && !pause.dataset.still) frame = requestAnimationFrame(tick);
  }
  pause.onclick = () => { pause.dataset.still = pause.dataset.still ? "" : "yes"; play(); };
  overlay.onchange = draw;
  const size = new ResizeObserver(fit), view = new IntersectionObserver(([entry]) => {
    visible = entry.isIntersecting;
    if (visible) { light(); addEventListener("look", light); }
    else removeEventListener("look", light);
    play();
  });
  size.observe(host);
  view.observe(host);
  return () => {
    cancelAnimationFrame(frame);
    size.disconnect(); view.disconnect(); view.takeRecords();
    removeEventListener("look", light);
    for (const item of turn.children) { item.geometry.dispose(); item.material.dispose(); }
    renderer.dispose();
    renderer.forceContextLoss();
    host.replaceChildren();
    overlay.onchange = pause.onclick = null;
  };
}

function findings(scan) {
  const { pieces, came_leaning_deg: lean, underside_cut_mm: cut } = scan;
  const notes = [];
  if (!scan.stands) notes.push(el("p", { className: "scan-warning", textContent: "Put down this way up it rolled over. It is shown the way it came to rest. Stand it another way up if that is wrong." }));
  if (cut) notes.push(el("p", { textContent: `Its underside was uneven, as a scanner leaves it. The lowest ${cut} mm were cut flat.` }));
  else if (scan.stands && lean >= 0.5) notes.push(el("p", { textContent: `It leaned ${lean}° in the file. It is kept the way it comes to rest.` }));
  // Put on a table by itself for a second: a thing that rocks before a hand touches it says little about the hand.
  if (scan.rests) notes.push(scan.rests.still ? el("p", { textContent: "Put on the table by itself it stands still." })
    : el("p", { className: "scan-warning", textContent: `Put on the table by itself it does not stand still: it moves ${scan.rests.moved_mm} mm and tilts ${scan.rests.tilted_deg}°. A run with it says little about the hand.` }));
  const gap = Math.max(pieces.scan_sticks_out_mm, pieces.pieces_stand_out_mm);
  const shape = pieces.count === 1 ? "one simpler shape" : `${pieces.count} simpler pieces`;
  notes.push(el("p", { textContent: `For touching, the simulator uses ${shape}, at most ${gap} mm off the scan.` }));
  if (scan.attribution) notes.push(el("p", { className: "dim", textContent: [scan.attribution, scan.licence].filter(Boolean).join(" ") }));      // the credit a licence asks for, where the thing is shown
  return notes;
}

export function scanForm(done) {
  const field = (label, maxLength) => {
    const error = el("span", { className: "bad", role: "alert" });
    const input = el("input", { type: "text", maxLength, autocomplete: "off", oninput: () => { error.textContent = ""; } });
    return { input, error, row: el("label", {}, label, input, error) };
  };
  const name = field("Name", 40), source = field("Where the file is from", 200);
  const choose = (label, values) => {
    const input = el("select", { ariaLabel: label, onchange: upload }, ...values.map((value) => el("option", { value, textContent: value })));
    const row = el("div", { className: "scan-unit" }, el("span", { textContent: label }), input);
    menu(input, { label });      // the page's own menu; the select stays, out of sight, and holds the value
    return { input, row };
  };
  const SIZE = "its real size";      // photos turned into a shape come out at any size: then one real length decides
  const unit = choose("The file is in", ["m", "cm", "mm", "inch", SIZE]);
  const longest = el("input", { type: "number", min: 2, max: 1000, step: "any", ariaLabel: "Its longest side in mm", placeholder: "Longest side", onchange: upload, onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); upload(); } } });
  const real = el("span", { className: "scan-real", hidden: true }, longest, el("span", { className: "unit", textContent: "mm" }));
  unit.row.append(real);
  const ways = () => /\.glb$/i.test(object?.name ?? "") ? ["y", "x", "-y", "-x", "z", "-z"] : ["z", "x", "-z", "-x", "y", "-y"];      // a .glb says that y is up
  let way = 0;      // which of the six ways is up; nobody has to know what z is
  const turn = el("button", { type: "button", className: "link", textContent: "Stand it another way up", onclick: () => { way = (way + 1) % 6; upload(); } });
  const file = el("input", { type: "file", multiple: true, accept: ".obj,.stl,.ply,.glb,.png,.jpg,.jpeg", className: "held" });
  const caption = el("span", { textContent: "Drop a scan or choose a file" });
  const hint = el("span", { className: "dim", textContent: "OBJ, STL, PLY or GLB. An OBJ can come with a PNG or JPG." });
  const drop = el("label", { className: "scan-drop" }, file, caption, hint);
  const error = el("div", { role: "alert", className: "bad" });
  const busy = el("div", { role: "status", className: "scan-busy", hidden: true }, el("progress"), "Reading the scan. This can take a few minutes.");
  const host = el("div", { className: "scan-view", role: "img" });
  const pause = el("button", { type: "button", className: "link", textContent: "Pause" });
  if (matchMedia("(prefers-reduced-motion: reduce)").matches) pause.dataset.still = "yes";
  const overlay = el("input", { type: "checkbox" }), notes = el("div", { className: "scan-notes" });
  const keep = el("button", { type: "button", className: "main", textContent: "Keep", onclick: save });
  const saved = el("span", { role: "status" });
  const details = el("div", { className: "scan-details", hidden: true },
    el("div", { className: "scan-title" }, "Size from the scan", el("span", { className: "scan-turns" }, turn, pause)), host,
    el("div", { className: "scan-options" }, el("label", {}, overlay, "Show simpler shape")), notes,
    el("div", { className: "scan-fields" }, name.row, source.row), el("div", { className: "scan-actions" }, saved, keep));
  const options = el("div", { className: "scan-options", hidden: true }, unit.row);
  const root = el("fieldset", { className: "scan-form" }, drop, options, error, busy, details);
  let object, picture, request, draft, dispose;

  function select(files) {
    if (root.disabled) return;
    const objects = files.filter((f) => /\.(obj|stl|ply|glb)$/i.test(f.name));
    const images = files.filter((f) => /\.(png|jpe?g)$/i.test(f.name));
    if (files.length === 1 && images.length && /\.obj$/i.test(object?.name)) {
      picture = images[0];
    } else if (objects.length === 1 && files.length === objects.length + images.length && images.length <= 1 && (!images.length || /\.obj$/i.test(objects[0].name))) {
      object = objects[0]; picture = images[0];
      name.input.value = object.name.replace(/\.[^.]+$/, "").slice(0, 40);
      source.input.value = "";
      unit.input.value = "m"; longest.value = ""; way = 0;
    } else {
      error.textContent = "Choose one OBJ, STL, PLY or GLB file. Only an OBJ can have a picture with it.";
      return;
    }
    caption.textContent = [object.name, picture?.name].filter(Boolean).join(" + ");
    hint.textContent = !picture && /\.obj$/i.test(object.name) ? "Add a PNG or JPG for colour, or choose another file." : "Drop or choose another file";
    upload();
  }
  file.onchange = () => { if (file.files.length) select([...file.files]); file.value = ""; };
  drop.ondragover = (e) => { e.preventDefault(); drop.classList.add("over"); };
  drop.ondragleave = () => drop.classList.remove("over");
  drop.ondrop = (e) => { e.preventDefault(); drop.classList.remove("over"); select([...e.dataTransfer.files]); };

  async function upload() {
    real.hidden = unit.input.value !== SIZE;
    if (!real.hidden && !(+longest.value >= 2)) { request?.abort(); longest.focus(); return; }      // waits for the number
    request?.abort();
    request = new AbortController();
    const { signal } = request;
    dispose?.(); dispose = null;
    draft = null;
    busy.hidden = options.hidden = false;
    details.hidden = true;
    error.textContent = saved.textContent = name.error.textContent = source.error.textContent = "";
    const query = new URLSearchParams({ file: object.name, ...real.hidden ? { unit: unit.input.value } : { longest: longest.value }, up: ways()[way], picture: picture?.size ?? 0 });
    try {
      const body = new Blob(picture ? [object, picture] : [object]);
      const r = await fetch(`/api/scans?${query}`, { method: "POST", body, signal });
      const scan = await r.json();
      if (signal.aborted) return;
      if (!r.ok) {
        throw new Error(scan.error || "The scan couldn’t be read.");
      }
      const parts = await shapes(scan.key, signal);
      if (signal.aborted) return;
      dispose = preview(host, scan, parts, overlay, pause);
      notes.replaceChildren(...findings(scan));
      if (picture && !scan.coloured) notes.append(el("p", { textContent: "The picture couldn’t be used for colour." }));
      draft = scan.key;
      details.hidden = keep.disabled = name.input.disabled = source.input.disabled = false;
      keep.textContent = "Keep";
    } catch (e) {
      if (!signal.aborted) error.textContent = e instanceof TypeError || e instanceof SyntaxError ? "The engine isn’t answering. Give the file again." : e.message;
    } finally {
      if (!signal.aborted) busy.hidden = true;
    }
  }

  async function save() {
    if (!draft || root.disabled) return;
    root.disabled = true;
    keep.textContent = "Keeping…";
    error.textContent = name.error.textContent = source.error.textContent = "";
    let result;
    try {
      result = await api("/api/scans/keep", { draft, name: name.input.value, source: source.input.value });
    } catch (e) {
      name.error.textContent = e.fields?.name ?? "";
      source.error.textContent = e.fields?.source ?? "";
      error.textContent = e.fields ? e.fields.draft ?? "" : e.message;
      keep.textContent = "Keep";
    } finally {
      root.disabled = false;
    }
    if (!result) {
      if (name.error.textContent) name.input.focus();
      else if (source.error.textContent) source.input.focus();
      else error.scrollIntoView({ block: "nearest" });
      return;
    }
    draft = null;
    name.input.disabled = source.input.disabled = keep.disabled = true;
    keep.textContent = "Kept";
    saved.textContent = result.name;
    const { key: scan, size_mm: [size, depth, height], ...rest } = result;
    done({ ...rest, scan, size_mm: { size, depth, height } });
  }
  for (const { input } of [name, source]) input.onkeydown = (e) => {
    if (e.key === "Enter" && !e.isComposing) { e.preventDefault(); save(); }
  };
  return root;
}
