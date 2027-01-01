// The robot picker loads this only when someone asks to add an arm.
import * as THREE from "three";
import { api, el } from "./ui.js";
import { menu } from "./menu.js";
import { Player } from "./player.js";

document.head.append(el("link", { rel: "stylesheet", href: new URL("./robot.css", import.meta.url) }));
const words = (tag, textContent, className = "") => el(tag, { textContent, className });
const button = (textContent, onclick, className = "") => el("button", { type: "button", textContent, onclick, className });
const group = (className, ...items) => el("div", { className }, ...items);
function choices(label, names, current, change) {
  const buttons = names.map((name, i) => button(name, () => { select(i); change(i); }));
  function select(i) { buttons.forEach((b, n) => { b.role = "radio"; b.ariaChecked = String(n === i); }); }
  select(current);
  return el("div", { className: "seg", role: "radiogroup", ariaLabel: label }, ...buttons);
}

function modelTable(data) {
  const row = (tag, values) => el("tr", {}, ...values.map(v => words(tag, v)));
  return el("details", {}, words("summary", "What was read from the file"),
    words("p", data.joints.length + " joints · " + data.motors + " motors · Gap " + data.minimum + " to " + data.gap + " mm"),
    el("table", {}, el("thead", {}, row("th", ["Joint", "Limits", "Motor"])),
      el("tbody", {}, ...data.joints.map(j => row("td", [j.name, j.limits, j.motor])))));
}

function viewer(host) {
  const player = new Player(host), stage = player.stages[0];
  stage.fine = false;
  stage.orbit.minDistance = 0.12;
  function view(index, focus, normal) {
    const toward = [new THREE.Vector3(1, 0, .12), new THREE.Vector3(0, -1, .12), new THREE.Vector3(0, -.001, 1), normal][index];
    const target = stage.orbit.target;
    let distance = .27;
    if (focus) target.copy(focus);
    else {
      // Fit the arm, stand, tray and block. Body zero is the table itself.
      stage.pose(player.now); stage.robot.updateMatrixWorld(true);
      const bounds = new THREE.Box3();
      for (const body of stage.bodies.slice(1)) bounds.expandByObject(body);
      bounds.getCenter(target);
      const right = stage.camera.up.clone().cross(toward).normalize();
      const up = toward.normalize().clone().cross(right);
      const slope = Math.tan(THREE.MathUtils.degToRad(stage.camera.fov / 2)) * .88;
      const aspect = stage.canvas.clientWidth / (stage.canvas.clientHeight || 1) || stage.camera.aspect;
      for (const x of [bounds.min.x, bounds.max.x]) for (const y of [bounds.min.y, bounds.max.y]) for (const z of [bounds.min.z, bounds.max.z]) {
        const p = new THREE.Vector3(x, y, z).sub(target);
        const halfHeight = Math.max(Math.abs(p.dot(up)), Math.abs(p.dot(right)) / aspect);
        distance = Math.max(distance, p.dot(toward) + halfHeight / slope);
      }
      stage.orbit.maxDistance = Math.max(4, distance * 1.25);
    }
    stage.camera.position.copy(target).addScaledVector(toward, distance);
    stage.orbit.update(); player.stale = true;
  }
  return { player, stage, view };
}

// Show the measured closing axis in the current camera, even after the picture turns.
// A click adjusts depth along the pads. The point stays centred between the two faces.
async function handView(form, data, keep, previous) {
  const host = group("picture"), { player, stage, view } = viewer(host);
  const centre = new THREE.Vector3(...data.point), down = new THREE.Vector3(...data.down), axis = new THREE.Vector3(...data.axis);
  const normal = down.clone().cross(axis).normalize();
  if (normal.x < 0) normal.negate();
  normal.addScaledVector(axis, .48).normalize();    // look past the stand
  const cursor = group("grip-dot"), arrow = group("grip-line");
  const tip = el("input", { type: "number", min: 1, max: data.maxTip || 30, step: .1, value: previous ?? data.tip, ariaLabel: "Millimetres from the tips" });
  const projection = p => {
    const v = p.clone().project(stage.camera);
    return new THREE.Vector2((v.x + 1) * stage.canvas.clientWidth / 2, (1 - v.y) * stage.canvas.clientHeight / 2);
  };
  const point = () => centre.clone().addScaledVector(down, (data.tip - tip.valueAsNumber) / 1000);
  player.ontime = () => {
    if (!tip.validity.valid || !tip.value) return;
    const p = projection(point()), delta = projection(point().addScaledVector(axis, .03)).sub(p);
    cursor.style.left = p.x + "px"; cursor.style.top = p.y + "px";
    arrow.hidden = delta.length() < 3;
    arrow.style.transform = "rotate(" + delta.angle() + "rad)";
  };
  cursor.append(arrow); stage.root.append(cursor);
  let start;
  stage.canvas.addEventListener("pointerdown", e => { start = [e.clientX, e.clientY]; });
  stage.canvas.addEventListener("click", e => {
    if (!start || Math.hypot(e.clientX - start[0], e.clientY - start[1]) > 5) return;
    const a = projection(centre), v = projection(centre.clone().addScaledVector(down, .001)).sub(a);
    if (v.length() < .1) return;
    const at = new THREE.Vector2(e.offsetX, e.offsetY).sub(a);
    const mm = data.tip - at.dot(v) / v.lengthSq();
    if (Math.abs(at.cross(v)) / v.length() > 65 || mm < -4 || mm > +tip.max + 4) return;
    tip.value = Math.max(1, Math.min(+tip.max, Math.round(mm * 10) / 10)); player.stale = true;
  });
  tip.required = true; tip.oninput = () => { player.stale = true; };
  const views = choices("View", ["Front", "Side", "Above", "Hand"], 3, i => view(i, i === 3 ? centre : null, normal));
  const gap = words("span", "Gap " + data.gap + " mm", "dim");
  const jaws = choices("Fingers", ["Open", "Closed"], 0, i => {
    player.seek(i); gap.textContent = "Gap " + (i ? data.minimum : data.gap) + " mm";
  });
  const label = group("row", words("b", data.name), gap);
  const reset = button("Reset", () => { tip.value = data.tip; player.stale = true; }, "link");
  const distance = group("row", el("label", {}, "From the tips ", tip, " mm"), reset);
  form.show(1, group("fixed-picture", host, views), group("fields", label, jaws,
    words("p", (data.gripBasis === "pads" ? "Suggested from the pads." : "Estimated from the finger shapes.") +
      " Tap between the arrows to move the grip point."),
    distance, modelTable(data)), "Use this grip", () => { if (tip.reportValidity()) keep(tip.valueAsNumber); });
  form.cleanup = () => { player.close(); stage.orbit.dispose(); };
  // A still has zero playback duration. Allow stepping between the two measured frames.
  await player.load(data.scene);
  player.end = (data.scene.frames - 1) / data.scene.fps;
  view(3, centre, normal); player.seek(0);
  stage.canvas.tabIndex = 0; stage.canvas.ariaLabel = "Turn the hand";
  requestAnimationFrame(() => stage.canvas.focus());
}

function dialog(done) {
  const content = group("robot-content"), nav = group("steps"), foot = group("own-foot");
  const box = el("dialog", { className: "pick-box own add-robot", ariaLabel: "Add your robot" },
    group("pick-top", words("h2", "Add your robot"), button("Close", () => box.close(), "link")), nav, content, foot);
  const form = { box, content, foot, done, back: [], show(i, picture, fields, action, next) {
    form.cleanup?.(); form.cleanup = null;
    form.box.querySelector(".robot-status").textContent = "";
    nav.replaceChildren(...["Files", "Hand", "Limits", "Try it"].map((title, j) => {
      const b = button(title, form.back[j], "link"); b.disabled = j >= i;
      if (j === i) b.setAttribute("aria-current", "step"); return b;
    }));
    content.replaceChildren(...[picture, fields].filter(Boolean));
    foot.replaceChildren(...(i ? [button("Back", form.back[i - 1], "link")] : []), button(action, next, "main"));
  }};
  box.onkeydown = e => e.stopPropagation();
  box.onclose = () => { form.cleanup?.(); box.remove(); done(form.saved ?? null); };
  document.body.append(box); box.showModal(); return form;
}

async function step(action, data, status, working) {
  const request = crypto.randomUUID(), started = performance.now(), files = action === "upload";
  let stopped = false, next;
  const poll = async () => {
    const state = await api("/api/robots/status", { request }).catch(() => null);
    if (stopped) return;
    const elapsed = Math.ceil((performance.now() - started) / 1000);
    if (state) {
      const waiting = (files ? "Files received. " : "") + "One moment, another robot is being read.";
      status.textContent = ({ waiting, working, received: files ? "Sending the files…" : "Preparing…" }[state.phase]) + " " + elapsed + " s";
    }
    next = setTimeout(poll, 1000);
  };
  try {
    next = setTimeout(poll, 600);
    const response = await fetch("/api/robots/" + action, { method: "POST", headers: { "X-Jig-Request": request },
      body: files ? data : JSON.stringify(data) });
    const result = await response.json();
    if (!response.ok) throw Error(result.error);
    status.textContent = files ? "Files received." : "Drawing the robot…";
    return result;
  } finally { stopped = true; clearTimeout(next); }
}

async function upload(files, status) {
  const zip = files.length === 1 && /\.zip$/i.test(files[0].name);
  if (!files.length) throw Error("Choose a folder or zip.");
  if (files.length > 600 || files.reduce((n, f) => n + f.size, 0) > 80000000) throw Error("Use up to 600 files and 80 MB.");
  const list = files.map(f => [f.webkitRelativePath || f.relative || f.name, f.size]);
  const header = new TextEncoder().encode(JSON.stringify(list)), size = new DataView(new ArrayBuffer(4));
  size.setUint32(0, header.length);
  const body = zip ? files[0] : new Blob(["JIG1", size, header, ...files]);
  return step("upload", body, status, zip ? "Checking the zip…" : "Checking the folder…");
}

async function dropped(entries) {
  const files = [];
  async function collect(entry, path) {
    if (!entry) throw Error("Choose the folder or zip directly.");
    if (entry.isFile) {
      const file = await new Promise((ok, fail) => entry.file(ok, fail));
      file.relative = path + entry.name; files.push(file);
      if (files.length > 600) throw Error("Use at most 600 files.");
    } else if (entry.isDirectory) {
      const reader = entry.createReader();
      for (;;) {
        const batch = await new Promise((ok, fail) => reader.readEntries(ok, fail));
        if (!batch.length) break;
        for (const e of batch) await collect(e, path + entry.name + "/");
      }
    }
  }
  for (const e of entries) await collect(e, "");
  return files;
}

function limit(label, unit, initial, values) {
  const field = values[initial.key] ??= { value: initial.options ? "both" : "", basis: "guessed", source: "" };
  const source = el("input", { type: "text", ariaLabel: label + " source", value: field.source, maxLength: 200,
    oninput: () => field.source = source.value });
  function from(i) {
    field.basis = ["measured", "published", "guessed"][i];
    source.placeholder = i === 0 ? "With what, and when" : "Manual or data sheet";
    source.hidden = i === 2; source.required = !source.hidden;
    if (source.hidden) source.value = field.source = "";
  }
  const current = ["measured", "published", "guessed"].indexOf(field.basis);
  const basis = choices(label + " source", ["Measured", "Published", "Guessed"], current, i => { from(i); if (!source.hidden) source.focus(); });
  from(current);
  const input = initial.options ? choices(label, initial.options, Number(field.value === "each"), i => { field.value = i ? "each" : "both"; }) :
    el("input", { type: "number", min: .001, max: initial.max || 1000, step: "any", required: true, value: field.value, ariaLabel: label,
      oninput: e => field.value = e.target.valueAsNumber });
  return group("limit", words("span", label), group("value", input, unit), basis, source);
}

function limitsView(form, values, next) {
  const fields = group("fields", words("b", "Where did the numbers come from?"),
    limit("Grip force", "N", { key: "force" }, values),
    limit("Force applies to", "", { key: "sharing", options: ["Both together", "Each finger"] }, values),
    words("p", "If the manual doesn’t say, count the force as both together to be cautious.", "dim"),
    limit("Closing speed per finger", "mm/s", { key: "speed", max: 2000 }, values),
    limit("Payload", "kg", { key: "payload" }, values),
    words("p", "Jig warns if the block exceeds the payload. The simulation can still lift it.", "dim"));
  form.show(2, null, fields, "Find a pose", () => {
    if ([...fields.querySelectorAll("input")].every(input => input.reportValidity())) next();
  });
}

function snapshot(stage) {
  const canvas = document.createElement("canvas");
  canvas.width = canvas.height = 160;
  const w = stage.canvas.width, h = stage.canvas.height, side = Math.min(w, h);
  stage.draw(0);
  canvas.getContext("2d").drawImage(stage.canvas, (w - side) / 2, (h - side) / 2, side, side, 0, 0, 160, 160);
  return canvas.toDataURL().split(",")[1];
}

async function tryView(form, key, values) {
  const host = group("picture"), { player, stage, view } = viewer(host);
  const views = choices("View", ["Front", "Side", "Above"], 1, viewIndex => view(viewIndex));
  const tick = el("input", { type: "checkbox", onchange: enable });
  const confirm = el("label", { hidden: true }, tick, " The pose looks right.");
  const result = words("p", ""), warning = words("p", "", "warn");
  const submit = button("Try it", trial, "main"), adjust = button("Starting pose", pose, "link");
  let ticket, watched, picture, ready = false, changed = false;
  function enable() { save.disabled = !(ticket && watched && tick.checked); }
  function clear() { ticket = null; watched = false; tick.checked = false; confirm.hidden = true; enable(); }
  function mount(label, key, max, unit) {
    const input = el("input", { type: "number", step: 1, min: key === "height" ? 0 : -180, max, value: values[key], required: true,
      oninput: () => { clear(); changed = true; values[key] = input.valueAsNumber; submit.textContent = "Update pose"; submit.className = "main"; result.textContent = "Update the picture to check the new pose."; } });
    return el("label", {}, label, " ", input, " " + unit);
  }
  const inputs = group("row mounts", mount("Base height", "height", 500, "mm"), mount("Turn", "turn", 180, "°"));
  const fields = group("fields", inputs, warning, result,
    group("row", words("span", "Practice runs don’t count toward a score.", "dim"), adjust, submit), confirm);
  form.show(3, group("fixed-picture", host, views), fields, "Save", () => form.busy("Saving…", async () => {
    if (!ticket || !watched || !tick.checked) return;
    const saved = await api("/api/robots/save", { key, ticket, confirmed: true, watched, picture });
    form.saved = saved.key; form.box.close();
  }));
  form.cleanup = () => { player.close(); stage.orbit.dispose(); };
  const save = form.foot.lastChild;
  function pose() {
    if (![...inputs.querySelectorAll("input")].every(e => e.reportValidity())) return;
    clear(); adjust.hidden = true; inputs.hidden = false; player.playing = false; ready = false;
    return form.busy("Finding a pose…", async () => {
      const answer = await step("pose", { key, ...values }, form.status, "Finding the starting pose…");
      if (!form.box.open) return;
      await player.load(answer.scene); view(1); player.seek(0);
      picture = snapshot(stage); ready = true; changed = false;
      submit.textContent = "Try it"; submit.className = "main";
      warning.textContent = answer.problems.map(p => p.text).join(" ");
      const s = answer.settings;
      result.textContent = "Move a " + s.size + " mm wide, " + s.height + " mm tall block into the tray.";
    });
  }
  function trial() {
    if (!ready || changed) return pose();
    clear();
    return form.busy("Trying the pickup…", async () => {
      const answer = await step("try", { key, ...values }, form.status, "Simulating the pickup…");
      if (!form.box.open) return;
      const run = answer.run;
      if (!answer.ticket || !run.frames) throw Error(run.why || "No replay was recorded. Check the pose.");
      await player.load(run);
      inputs.hidden = matchMedia("(max-width:600px)").matches;
      ticket = answer.ticket; submit.textContent = "Try again"; submit.className = run.passed ? "" : "main"; adjust.hidden = false;
      result.textContent = run.passed ? "The block landed in the tray." : run.why;
      player.ontime = (now, end) => {
        if (!watched && !changed && ticket && end > 0 && now >= end) {
          watched = true; confirm.hidden = false; enable();
          confirm.scrollIntoView({ block: "nearest" });
        }
      };
    });
  }
  await pose();
}

export async function addRobot(done) {
  const form = dialog(done);
  let pack, data, values = {}, name = "", file = "";
  const status = words("p", "", "robot-status");
  form.status = status; status.role = "status"; form.foot.before(status);
  form.busy = async (text, work) => {
    status.textContent = text; status.classList.remove("bad");
    form.box.querySelector(".steps").inert = true;
    form.box.setAttribute("aria-busy", "true");
    form.content.inert = form.foot.inert = true;
    try { await work(); status.textContent = ""; }
    catch (error) { status.textContent = error.message; status.classList.add("bad"); }
    finally { form.box.removeAttribute("aria-busy"); form.box.querySelector(".steps").inert = form.content.inert = form.foot.inert = false; }
  };
  function discard() { if (pack && !form.saved) api("/api/robots/discard", { key: pack.key }).catch(() => {}); }
  form.box.addEventListener("close", discard);
  function filesView() {
    const pick = (text, directory) => {
      const input = el("input", { type: "file", hidden: true, accept: directory ? "" : ".zip", webkitdirectory: directory,
        onchange: () => receive([...input.files]) });
      return button(text, () => input.click());
    };
    function receive(files) {
      form.busy("Preparing the files…", async () => {
        const incoming = await upload(await files, status);
        if (!form.box.open) { api("/api/robots/discard", { key: incoming.key }).catch(() => {}); return; }
        discard(); pack = incoming; data = null; values = {};
        file = pack.files[0];
        name = ""; filesView();
      });
    }
    const zone = group("drop", words("b", matchMedia("(pointer: coarse), (max-width:600px)").matches ? "Choose a folder or zip" : "Drop a folder or zip here"), words("p", "MuJoCo XML with its meshes"),
      group("picks", pick("Choose folder", true), pick("Choose zip", false)));
    zone.ondragover = e => { e.preventDefault(); zone.classList.add("over"); };
    zone.ondragleave = () => zone.classList.remove("over");
    zone.ondrop = e => {
      e.preventDefault(); zone.classList.remove("over");
      const items = [...e.dataTransfer.items];
      const entries = items.map(i => i.webkitGetAsEntry?.());
      receive(entries.length && entries.every(Boolean) ? dropped(entries) : [...e.dataTransfer.files]);
    };
    const fields = group("fields", zone);
    if (pack) {
      const title = el("input", { type: "text", value: name || file.split("/").pop().replace(/\.xml$/i, "").slice(0, 40), maxLength: 40, required: true });
      const select = el("select", { onchange: () => { file = select.value; title.value = file.split("/").pop().replace(/\.xml$/i, "").slice(0, 40); } },
        ...pack.files.map(f => {
          const leaf = f.split("/").pop();
          const unique = pack.files.filter(path => path.split("/").pop() === leaf).length === 1;
          return el("option", { value: f, textContent: unique ? leaf : f, title: f, selected: f === file });
        }));
      fields.append(el("label", { className: "file-field" }, "Robot XML", select),
        el("label", { className: "file-field" }, "Name", title),
        words("p", pack.licences.length ? "Licence kept with the robot." : "No licence found. Only use a model you’re allowed to use.", "dim"));
      menu(select, { label: "Robot XML" });
      if (data) { select.disabled = true; title.disabled = true; }
      else requestAnimationFrame(() => title.focus());
      form.back[1] = () => title.reportValidity() && form.busy("Loading the hand…", async () => {
        name = title.value;
        data ??= await step("inspect", { key: pack.key, xml: file, name }, status, "Checking the hand…");
        if (!form.box.open) return;
        values.height ??= data.height; values.turn ??= data.turn;
        await handView(form, data, tip => { values.tip = tip; form.back[2](); }, values.tip);
      });
    }
    fields.append(words("p", "Use a fixed arm with six or seven joints and two sliding fingers. Jig can’t use wheels, extra fingers or complex tendons."),
      words("p", "Stays on this computer.", "dim"));
    form.show(0, null, fields, "Check the model", form.back[1]);
    form.foot.lastChild.disabled = !pack;
    zone.querySelector("button").focus();
  }
  form.back[0] = filesView;
  form.back[2] = () => limitsView(form, values, () => tryView(form, pack.key, values));
  filesView();
}
