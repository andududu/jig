// One batch filling in while it runs, and the list of all batches.
import { match, reused } from "./versus.js";
import { menu, picture as thumbnail } from "./menu.js";
import { bones } from "./skeleton.js";
import { batchReport, identity, reportButton } from "./report.js";
import { differences } from "./file-notes.js";
import { canRecord, batchFiles, ago, ALIKE, amount, api, beside, catalog, changed, clean, download, el, fields, gone, inSim, keep, likely, named, neatly, olds, roughly, spans, starts, sure, thinks, unable, varying, saying } from "./ui.js";
import { reasons } from "./why.js";
import { info, shut } from "./info.js";
import { closeReplay, hoverFacts, identify, loadingBatch, playDot, portraits, replayPanel, setupReplay } from "./chart.js";
import { field, outcome, picture, say, signed, strip, varied } from "./dots.js";

let timer, here = "", watch, edit, waited = 0;
export const setup = (open, find, refresh, change) => { watch = open; edit = change; setupReplay(find, refresh); };
// One run of a batch by its number, as the CSV links to it.
export async function replay(host, id, n) {
  leave(); here = id; loadingBatch(host);
  history.replaceState(null, "", "#/batch/" + id);      // so that going back leads to the batch
  const b = await api("/api/batches/" + id).catch(() => null), r = b?.runs[n - 1];
  if (here !== id) return;
  if (r && "passed" in r && !gone(r)) watch({ ...r, own: b.config.own }); else await show(host, id);
}
export function leave() { closeReplay(); shut(); clearTimeout(timer); here = ""; }

export async function show(host, id) {
  leave(); here = id; waited = 0;
  const from = host.querySelector(`a.card[href="#/batch/${CSS.escape(id)}"]`);
  loadingBatch(host, from?.querySelector(".frame") ? "field" : from?.querySelector(".mini-grid") ? "grid" : "strip");
  const step = async () => {
    let b;
    try { b = await api("/api/batches/" + id); }
    catch (e) { if (here === id) host.replaceChildren(el("p", { className: "empty", textContent: e.status === 404 ? "This batch is gone. It may have been cut off by a restart." : e.message })); return; }
    if (here !== id) return;
    if (here !== id) return;
    waited = b.state === "waiting" ? waited + 1 : 0;
    draw(host, b);
    if (["waiting", "running"].includes(b.state)) timer = setTimeout(step, 700);
  };
  await step();
}
export const STATE = { done: "Batch ended", waiting: "Waiting for another batch to finish", running: "Running", stopped: "Stopped", late: "Ran out of time, the computer is busy with other work", broken: "This batch broke off" };
function name(b) {
  if (b.kind !== "compare") return `${named(b.config, "body")} · ${named(b.config, "brain")}`;
  if (!b.runs?.length) return "Robot comparison";
  const setups = new Set(b.runs.map((r) => r.config.body)).size, brains = new Set(b.runs.map((r) => r.config.brain));
  const scripts = [...brains].every((k) => catalog.brains[k]?.group === "Scripts");
  return `${setups} ${setups === 1 ? "robot" : "robots"} × ${brains.size} ${(scripts ? "script" : "brain") + (brains.size === 1 ? "" : "s")} × ${b.runs.length / setups / brains.size} starts`;
}
const under = (b) => [name(b), ...changed(b.config, !!b.config.survive), ...b.config.own ? ["with the job file's own rules"] : []].filter(Boolean).join(" · ");

const making = new Map();      // a redraw or a second visit finds the same download
function dataset(b, done) {
  const m = making.get(b.id) ?? {}, label = m.busy ? m.label : "Training data";
  const button = download(label, async () => {
    const key = Array.from(crypto.getRandomValues(new Uint8Array(16)), (x) => x.toString(16).padStart(2, "0")).join("");
    const status = { busy: true, label: "Preparing LeRobot ZIP" };
    making.set(b.id, status); again(b);
    let timer;
    const poll = async () => {
      const count = await api("/api/export/" + key).catch(() => null);
      if (!count || making.get(b.id) !== status) return;
      if (count.done != null) {
        status.label = count.done === done.length ? "Packing LeRobot ZIP" : `LeRobot · ${count.done} of ${done.length} recorded`;
        if (status.button?.isConnected) status.button.lastChild.textContent = status.label;
      }
      timer = setTimeout(poll, 1200);
    };
    timer = setTimeout(poll, 500);
    try {
      const r = await fetch("/api/export", { method: "POST", headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ progress: key, batch: b.id }) });
      if (!r.ok) throw new Error((await r.json()).error);
      keep(`${b.config.task}-lerobot.zip`, await r.blob(), "application/zip"); making.set(b.id, { saved: true });
    } catch (e) { making.set(b.id, { error: e.message }); }
    finally { clearTimeout(timer); again(b); }
  }, m.error || `Replay and film ${done.length} completed runs as a LeRobot ZIP`);
  button.disabled = !!m.busy;
  if (m.busy) { m.button = button; button.setAttribute("aria-live", "polite"); }
  // Filming takes a while: time to read what is in the file.
  const guide = m.busy || m.saved ? el("a", { className: "after", href: "export-guide.html", target: "_blank", textContent: "How to train on it" }) : null;
  return m.error ? el("div", {}, button, el("p", { className: "bad", role: "alert", textContent: m.error })) : guide ? el("div", { className: "with-after" }, button, guide) : button;
}
// The same runs once more, for a batch that ran out of time or was stopped.
export function againButton(b, text = "Run them all again") {
  const e = el("button", { type: "button", className: "link", textContent: text });
  e.onclick = async () => { e.disabled = true; try { const { told, ...config } = b.config; location.hash = "#/batch/" + (await api("/api/batch", { ...config, count: b.runs.length, like: b.id })).id; } catch (x) { e.disabled = false; e.textContent = x.message; } };
  return e;
}
const again = (b) => { if (here === b.id) draw(document.getElementById("batch"), b); };
// Train a brain from this batch's passed runs (train.js, fetched when a batch is open).
const train = (b, done) => { const slot = el("span", { hidden: true }); import("./train.js").then((m) => slot.replaceWith(m.trainButton(b, done))); return slot; };
// Where it failed, for somebody who has to pick a part: in one sentence if the failures lie together, else value by value.
function found({ where, failed, corners, spread }, going) {
  if (!going && failed.length && failed.length === corners.total + spread.total) return "It failed at every one of these values.";
  if (!failed.length) return going ? "No failure so far." : "It didn't fail at any of these values.";
  if (where.length) return where.join(" ");
  return `It failed at ${failed.slice(0, 4).map((f) => f.text).join("; at ")}${failed.length > 4 ? `; and at ${failed.length - 4} more` : ""}.`;
}
// Nothing failed: where it starts to fail is not known yet, and that is what somebody wanted to know. One click tries twice as far, as far as the setting goes.
function further(b) {
  const wide = Object.entries(b.config.survive ?? {}); if (b.told.failed.length || wide.length !== 1 || b.state !== "done") return null;
  const [key, [low, high]] = wide[0], f = varying(b.config).find((x) => x.key === key), step = f && Math.max(high - low, f.step), down = key === "grip"; if (!f) return null;      // friction gets harder downwards, the others upwards
  const to = down ? [+Math.max(f.low, low - step).toFixed(6), high] : [low, +Math.min(f.high, high + step).toFixed(6)]; if (to[0] === low && to[1] === high) return null;
  const e = el("button", { type: "button", className: "link", textContent: `Try ${down ? `down to ${amount(to[0], f.unit)}` : `up to ${amount(to[1], f.unit)}`}` });
  e.onclick = async () => { e.disabled = true; try { const { told, ...config } = b.config; location.hash = "#/batch/" + (await api("/api/batch", { ...config, survive: { [key]: to }, count: b.runs.length })).id; } catch (x) { e.disabled = false; e.textContent = x.message; } };
  return el("span", {}, " ", e);
}
// The ends were picked to be hard, so only the values spread evenly say how often it passes.
const shares = ({ corners, spread, inside }) => inside?.apart ? "" : [spread.total ? `Of the ${spread.total} runs spread evenly over the range ${spread.passed} passed; with many more runs it would be ${likely(spread.passed, spread.total)}.` : "", corners.total ? `At its very ends ${corners.passed} of ${corners.total} passed.` : ""].filter(Boolean).join(" ");
// Words between backticks belong into a job file as they stand.
const code = (t) => t.split("`").map((x, i) => i % 2 ? el("code", { textContent: x }) : x);
// The runs that would show which of the tied numbers decides, one changed at a time. The engine says which (told.inside.next).
function tell({ runs, body }) {
  const e = el("button", { type: "button", className: "tell", textContent: `Run ${runs} that would tell` });
  e.onclick = async () => { e.disabled = true; try { location.hash = "#/batch/" + (await api("/api/batch", body)).id; } catch (x) { e.disabled = false; e.textContent = x.message; } };
  return e;
}
// A job that names an object, run across what is known of it: one sentence says whether it holds everywhere, the ones below what to do (engine/inside.py).
function whole(b) {
  const said = b.told?.inside, name = b.config.object ?? ""; if (!said) return null;
  const end = name && said.line.includes(name) ? said.line.indexOf(name) + name.length : 0;
  const shown = said.shown ?? said.more.map(() => "show"), first = said.more.filter((t, i) => shown[i] !== "fold"), rest = said.more.filter((t, i) => shown[i] === "fold");      // which stays in sight is said by the engine
  return el("div", { className: "whole" }, el("p", {}, end ? el("strong", { className: said.holds ? "good" : "bad", textContent: said.line.slice(0, end) }) : null, said.line.slice(end)), ...first.map((t) => el("p", {}, ...code(t))), said.next ? tell(said.next) : null, rest.length ? el("details", {}, el("summary", { textContent: "More about these numbers" }), ...rest.map((textContent) => el("p", { textContent }))) : null);
}
// A model that works from pictures is fairly measured against the one that also has only pictures.
const fair = (b, k) => { const pictures = (x) => x === "camera" || catalog.brains[x]?.group === "Robot model"; return pictures(b.config.brain) && pictures(k) ? 0 : 1; };
// The batch's own name as a file name: five files called tray.csv tell nobody which is which.
const filed = (t) => t.replaceAll("−", "-").replaceAll("×", "x").replace(/,? +/g, "_").replace(/[^\w.-]/g, "").toLowerCase();
// Another brain or another robot on the same starts (the batch somebody already ran, or a new one), or any finished batch of the same job: another hand, grip or part.
function against(b) {
  const pick = el("select", { ariaLabel: "Compare with" }, el("option", { value: "", textContent: "Compare with" }), el("optgroup", { label: "Another brain, same starts" }, ...Object.entries(catalog.brains).filter(([k, v]) => k !== b.config.brain && !v.ask?.length && v.group !== "Language model")
    .sort(([x], [y]) => fair(b, x) - fair(b, y))
    .map(([k, v]) => el("option", { value: k, textContent: v.name, disabled: unable(v, b.config.task, b.config.body) })))), arms = el("optgroup", { label: "Another robot, same starts" }), saved = el("optgroup", { label: "A finished batch" }), notes = new Map(), box = el("div", { className: "with" }, pick), note = el("p", { className: "bad", role: "alert", hidden: true });
  const { brain: with_, task: job, body: mine } = b.config, need = catalog.tasks[job]?.hands ?? 1;      // the page also draws batches of robots that have left
  for (const [k, v] of Object.entries(catalog.bodies)) if (k !== mine && (v.hands ?? 1) >= need && !v.lacks?.includes(job) && !v.never?.includes(job) && !v.none?.includes(job) && !unable(catalog.brains[with_] ?? {}, job, k)) arms.append(el("option", { value: "robot " + k, textContent: v.name }));
  if (arms.children.length && !(b.config.sensors?.length || b.config.misplaced)) pick.append(arms);
  api("/api/batches").catch(() => []).then((all) => {
    for (const x of all.filter((x) => x.id !== b.id && x.kind === "many" && x.state === "done" && x.config.task === b.config.task && catalog.bodies[x.config.body]).slice(0, 40)) {
      const [, it] = differences([b, x].map(identity)); notes.set(x.id, `${x.passed} of ${x.total} passed, ${ago(new Date(x.at * 1000))}`);
      saved.append(el("option", { value: "batch " + x.id, textContent: it === x.id ? x.title || named(x.config, "task") : it }));
    }
    if (saved.children.length) pick.append(saved);
  });
  menu(pick, { width: 340, row: (o) => ({ note: !o.value ? "" : o.value.startsWith("batch ") ? notes.get(o.value.slice(6)) : o.value.startsWith("robot ") ? "" : o.disabled ? "Doesn't do this task with this robot" : thinks({ brain: o.value }) ? `Takes ${Math.round(20 * thinks({ brain: o.value }) / 60)} to ${Math.round(30 * thinks({ brain: o.value }) / 60)} minutes` : "" }) });
  box.append(note);
  pick.onchange = async () => {
    const brain = pick.value; if (!brain) return;
    if (brain.startsWith("batch ")) { location.hash = `#/batch/${b.id}/with/${brain.slice(6)}`; return; }
    pick.disabled = true; note.hidden = true;
    try {
      const { told, ...config } = b.config;
      const body = brain.startsWith("robot ") ? brain.slice(6) : null, { force, motors, ...plain } = config, ask = body ? { ...plain, body } : { ...config, brain };      // a grip force set for one hand means nothing on another
      const there = body ? null : await match(b, brain); if (there) reused.add(there);
      location.hash = `#/batch/${b.id}/with/${there ?? (await api("/api/batch", { ...ask, count: b.runs.length, like: b.id })).id}`;
    } catch (e) { note.textContent = e.message; note.hidden = false; pick.disabled = false; pick.value = ""; }
  };
  return box;
}
// In a comparison the same settings repeat once per robot and brain.
function grid(b, at) {
  const bodies = [...new Set(b.runs.map((r) => r.config.body))], brains = [...new Set(b.runs.map((r) => r.config.brain))];
  const bead = (r) => {
    const label = [named(r.config, "body"), named(r.config, "brain"), at(r)].join(" · ");
    const dot = el("button", { type: "button", className: `bead ${outcome(r)}`, disabled: !("passed" in r) || gone(r),
      onclick: () => playDot(b, r, label) });
    identify(dot, b, r, at(r), [named(r.config, "body"), named(r.config, "brain")].join(", "));
    return dot;
  };
  const which = starts(b.runs, b.config);
  const external = Object.entries(catalog.brains).filter(([key, v]) => !brains.includes(key)
    && (v.pairs || v.ask?.length || v.group === "Language model") && (!v.jobs || v.jobs.includes(b.config.task))).map(([, v]) => v.name);
  const head = el("tr", {}, el("th", {}, which ? info("starts", () => [
    el("p", { textContent: which }),
    external.length ? el("p", { textContent: "These need a model or controller outside Jig and run separately. " + external.join(", ") }) : ""]) : null),
    ...brains.map((k) => el("th", { textContent: catalog.brains[k]?.name ?? k })));
  const rows = bodies.map((k) => el("tr", {},
    el("th", { scope: "row" }, thumbnail(`bodies/${k}.png`, 24), catalog.bodies[k]?.name ?? k),
    ...brains.map((n) => {
      const some = b.runs.filter((r) => r.config.body === k && r.config.brain === n), out = some.filter((r) => "passed" in r);
      return el("td", {}, el("span", { className: "who", textContent: catalog.brains[n]?.name ?? n }),
        el("div", { className: "cells" }, ...some.map(bead), el("span", { textContent: out.length ? `${out.filter((r) => r.passed).length}/${out.length}` : "" })));
    })));
  return el("div", { className: "scroll" }, el("table", { className: "grid" }, head, ...rows));
}
function plot(b, axes, at) {
  const chart = picture(b, axes, { big: true, pick: (r) => playDot(b, r, at(r)) });
  const hint = el("div", { className: "dot-read dim", textContent: "Pick a dot to replay or repeat that run." });
  for (const dot of chart.querySelectorAll(".dot")) {
    const r = b.runs[dot.dataset.n];
    identify(dot, b, r, at(r));
  }
  // A phone can fit the chart, but a finger covers more than one dot. Pick
  // the nearest centre when the tap lands just outside a circle.
  for (const svg of chart.querySelectorAll(".dots")) svg.onclick = (e) => {
    if (e.target.closest(".dot")) return;
    let closest, distance = 16;
    for (const dot of svg.querySelectorAll(".dot")) {
      const box = dot.getBoundingClientRect(), d = Math.hypot(e.clientX - box.x - box.width / 2, e.clientY - box.y - box.height / 2);
      if (d < distance) { closest = dot; distance = d; }
    }
    closest?.onclick?.();
  };
  const box = el("div", { className: "wide-plot" }, chart, hint);
  // The dots can be closer together than a fingertip. Offer the same runs by name.
  if (matchMedia("(max-width:700px)").matches && b.state === "done") {
    const pick = el("select", { ariaLabel: "Replay a run" }, el("option", { value: "", textContent: "Choose a run to replay" }));
    b.runs.forEach((r, i) => {
      if ("passed" in r && !gone(r)) pick.append(el("option", { value: String(i), textContent: `Run ${i + 1} · ${r.passed ? "Passed" : "Failed"} · ${at(r)}` }));
    });
    if (pick.options.length > 1) {
      pick.onchange = () => { const r = b.runs[pick.value]; if (r) playDot(b, r, at(r)); };      // the one that plays stays named
      box.append(pick); menu(pick);
    }
  }
  return box;
}

function batchAxes(b) {
  const { task, survive } = b.config;
  if (!survive) return varied(b, fields(task));
  const decides = b.told?.inside?.decides ?? [];      // the number that decides is drawn first
  return Object.entries(survive).sort(([x], [y]) => decides.includes(y) - decides.includes(x)).map(([key, [low, high]]) => {
    const f = varying(b.config).find((f) => f.key === key);
    return { key, low, high, label: f?.label ?? key, unit: f?.unit ?? "", ...f?.choice ? { choice: f.choice } : {} };
  });
}
// Keep undo available across visits and while the grid refreshes.
const notices = el("div", { className: "batch-notices", role: "status" });
function removeButton(host, b) {
  const error = el("span", { className: "bad", role: "alert" });
  const label = b.title || named(b.config, "task"), ids = [b.id];
  const button = el("button", { type: "button", className: "danger", textContent: "Delete", ariaLabel: "Delete batch " + label });
  button.onclick = async () => {
    button.disabled = true;
    error.textContent = "";
    try {
      const moved = await api("/api/batches/delete", { ids });
      if (!moved.includes(b.id)) throw new Error("This batch is no longer here.");
      const undo = el("button", { type: "button", className: "link", textContent: "Undo" });
      const dismiss = el("button", { type: "button", className: "link", textContent: "×", ariaLabel: "Dismiss" });
      const notice = el("div", { className: "undo" },
        el("span", { textContent: `Deleted ${label} · ${shortDate.format(b.at * 1000)}` }), undo, dismiss, error);
      dismiss.onclick = () => notice.remove();
      undo.onclick = async () => {
        undo.disabled = dismiss.disabled = true;
        try {
          const restored = await api("/api/batches/restore", { ids });
          if (!restored.includes(b.id)) await api("/api/batches/" + b.id); // already back in another tab?
          notice.remove();
          if (here === "all") await index(host);
        } catch (e) {
          error.textContent = e.message;
          undo.disabled = dismiss.disabled = false;
        }
      };
      notices.prepend(notice);
      if (here === b.id) location.replace("#/batches");
      else if (here === "all") await index(host);
    } catch (e) {
      error.textContent = e.message;
      button.disabled = false;
    }
  };
  return el("div", { className: "batch-remove" }, button, error);
}

function draw(host, b) {
  const done = b.runs.filter((r) => "passed" in r), good = done.filter((r) => r.passed).length, broke = b.runs.filter((r) => r.error && !r.unanswered).length, silent = b.runs.filter((r) => r.unanswered).length, going = ["waiting", "running"].includes(b.state);
  const missing = [];
  const focus = document.activeElement?.dataset.run;
  const rate = b.kind === "many" && !b.told && done.length ? sure(done) : "";
  const facts = [
    b.told?.inside && done.length ? found(b.told, going) : "",
    b.told ? shares(b.told) : rate && rate !== ALIKE ? `From ${done.length} runs, the pass rate for these starts is ${rate}.` : rate,
    done.some((r) => r.passed && !clean(r)) ? `A pass with trouble means it dropped the object, slid over ${catalog.slide ?? 5} mm in the hand or needed another try.` : "",
  ].filter(Boolean);
  const faces = portraits(b.config);
  if (b.kind === "compare") fourRobots(b, faces);
  const parts = [el("div", { className: "top" }, el("div", { className: "batch-title" }, faces,
    el("div", {}, el("h1", { textContent: b.title || named(b.config, "task") }), el("div", { className: "dim", textContent: [b.title && named(b.config, "task") + inSim(b.config), under(b)].filter(Boolean).join(" · ") }))),
    el("div", { className: "files" }, !going && b.kind === "many" && !gone(b) ? el("button", { type: "button", textContent: "Change and run again", title: "This job in the form, with its ranges", onclick: () => edit(b) }) : null, going ? el("button", { type: "button", textContent: "Stop", onclick: (e) => { e.target.disabled = true; api("/api/batches/stop", { id: b.id }).catch(() => {}); } }) : null,
      ...batchFiles([b], filed(b.title || b.config.task)),
      done.length && !going ? reportButton(() => batchReport(b, { under: under(b), found: !b.told ? "" : b.told.inside?.line ?? found(b.told, going) })) : null,
      catalog.lerobot && !going && b.kind === "many" && done.length && canRecord(b.config.brain) ? dataset(b, done) : null,
      !going && b.kind === "many" && done.some((r) => r.passed) ? train(b, done) : null,
      going ? null : removeButton(host, b))),
    whole(b) ?? (b.told && done.length && !going ? el("p", { className: "where-failed" }, found(b.told, going), further(b)) : null),
    el("div", { className: "score-line" }, el("div", { className: "verdict" }, done.length ? `${good} of ${done.length} passed` : going ? "Running" : "No results", facts.length ? info("these results", () => facts.map((textContent) => el("p", { textContent }))) : null),
      !going && b.kind === "many" && done.length && !gone(b) ? against(b) : null),
    ...beside(done, b.kind === "compare").map((t) => el("p", { className: "beside", textContent: t })),
    done.some(gone) ? el("p", { className: "dim", textContent: b.kind === "compare" ? `${[...new Set(done.filter(gone).map((r) => r.config.body))].join(", ")}: not on Jig right now, so those runs can't be opened.` : "This robot isn't on Jig right now, so its runs can't be opened." }) : null,
    ...olds(done).map((o) => el("p", { className: "dim", textContent: `${o.run} A run you open from here may turn out differently now.` })),
    missing.length ? el("p", { className: "bad", role: "status", textContent: `${done.length} of ${b.runs.length} results came back. Missing starts (in run order) — ${missing.join(", ")}.` }) : null,
    broke && !missing.length ? el("p", { className: "bad", textContent: `${broke} ${broke === 1 ? "run" : "runs"} broke in the simulator and ${broke === 1 ? "isn't" : "aren't"} counted.` }) : null,
    silent ? el("p", { className: "silent", textContent: `${silent} ${silent === 1 ? "run" : "runs"} got no answer from the model in time and ${silent === 1 ? "isn't" : "aren't"} counted.` }) : null,
    b.state === "done" && !missing.length ? null : el("p", { className: "dim", role: "status", textContent: `${b.state === "waiting" && waited < 3 ? "Starting" : STATE[b.state]}${b.state === "waiting" ? "" : `, ${done.length} of ${b.runs.length} done`}. ` }, !going && done.length < b.runs.length && b.kind === "many" ? againButton(b) : null),
    going ? el("progress", { max: b.runs.length, value: done.length }) : null];
  const axes = batchAxes(b), at = (r) => axes.map((x) => x.label + " " + saying(x, r.config.settings[x.key])).join(" · ");
  const key = el("div", { className: "key" }, ...[["good", "Passed"], ["rough", "Passed with trouble"], ["bad", "Failed"],
    ["silent", "No answer"], ["broke", "Broke off"], ["none", "Not run yet"]]
    .filter(([k]) => b.runs.some((r) => outcome(r) === k)).map(([k, text]) => el("span", {}, el("i", { className: `bead ${k}` }), text)));
  const why = reasons(done);
  const details = el("div", { className: "results" },
    good ? el("p", { textContent: `${good} passed · ${neatly(done)}` }) : null,
    why.length ? el("div", {}, el("h2", { textContent: "Why they failed" }),
      el("table", { className: "why" }, ...why.map(([n, text]) => el("tr", {}, el("td", { textContent: n }), el("td", { textContent: text }))))) : null,
    b.kind === "compare" ? el("p", { className: "dim", textContent: "Pick a dot to replay or repeat that run." }) : null);
  const chart = b.kind === "compare" ? grid(b, at) : plot(b, axes, at);
  const layout = el("div", { className: "batch-layout" }, el("div", { className: "distribution" }, chart, key),
    el("div", { className: "watch-run" }, replayPanel, details));
  host.replaceChildren(el("div", { className: "box open-batch" }, ...parts.filter(Boolean), layout));
  if (focus) host.querySelector(`[data-run="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
}

// The list sends only the differences from the batch settings and a verdict code.
// Keep those codes separate from the measured runs used for playback and reports.
async function runsOf(b) {
  // The list doesn't send where a camera sat, so such a batch is read whole for its small plot.
  if (!b.dots || Object.keys(b.config.survive ?? {}).some((k) => k.startsWith("misplaced."))) return api("/api/batches/" + b.id);
  const runs = b.dots.map(({ r, at, ...changes }) => ({
    preview: ["bad", "rough", "good"][r] ?? "none",
    config: { ...b.config, ...changes, settings: { ...b.config.settings, ...at } },
  }));
  return { ...b, runs };
}
function fourRobots(b, faces) {
  const bodies = [...new Set(b.runs.map((r) => r.config.body))];
  faces.firstChild.replaceWith(el("span", { className: "four" }, ...bodies.slice(0, 4).map((body) =>
    thumbnail(`bodies/${body}.png`, 30))));
}
// A comparison keeps the same row order for the brains, and the same robot order within each row.
function matrix(b, faces) {
  const bodies = [...new Set(b.runs.map((r) => r.config.body))], brains = [...new Set(b.runs.map((r) => r.config.brain))];
  fourRobots(b, faces);
  return el("div", { className: bodies.length > 8 ? "mini-grid dense" : "mini-grid" }, ...brains.map((brain) =>
    el("div", { ariaLabel: catalog.brains[brain]?.name ?? brain }, ...bodies.map((body) =>
      el("span", {}, ...b.runs.filter((r) => r.config.body === body && r.config.brain === brain)
        .map((r) => el("i", { className: `bead ${r.preview ?? outcome(r)}` })))))));
}
function cardInfo(b, axis) {
  const rough = b.clean < b.passed ? roughly(b.rough ?? {}).join(", ") : "";
  const range = b.alike && b.kind === "many" && !b.config.survive ? ALIKE : "";
  return [el("b", { textContent: named(b.config, "task") + inSim(b.config) }),
    el("p", { textContent: [under(b), axis].filter(Boolean).join(" · ") }), rough || range ? el("p", { textContent: [rough, range].filter(Boolean).join(" · ") }) : "",
    el("div", { className: "dim", textContent: ago(new Date(b.at * 1000)) })];
}
// The short name describes the job. Keep it verbatim and distinguish repeat
// batches by their local start time, down to the second for quick repeats.
const shortDate = new Intl.DateTimeFormat("en-GB", { day: "2-digit", month: "short", hour: "2-digit", minute: "2-digit", second: "2-digit", hourCycle: "h23" });
function repeatTimes(all) {
  const names = new Map(), times = new Map();
  for (const b of all) {
    const name = b.title || named(b.config, "task");
    if (!names.has(name)) names.set(name, []);
    names.get(name).push(b);
  }
  for (const group of names.values()) {
    if (group.length < 2) continue;
    const seen = new Map();
    for (const b of group) {
      const stamp = shortDate.format(new Date(b.at * 1000));
      const n = (seen.get(stamp) || 0) + 1;
      seen.set(stamp, n);
      times.set(b.id, n === 1 ? stamp : stamp + " · " + n);
    }
  }
  return times;
}
// Under the name, in one line: what was varied, and what sets this batch apart from others of the same name.
const several = (n, what) => `${n} ${what}${n === 1 ? "" : "s"}`;
function over(all, axes) {
  if (all.kind === "compare") return [several(new Set(all.runs.map((r) => r.config.body)).size, "robot"), several(new Set(all.runs.map((r) => r.config.brain)).size, "brain")];
  const called = (x) => x.key === "shift" ? "Place" : x.key === "size" ? all.config.settings.shape ? "Diameter" : "Width" : x.label.replace(/^Block (.)/, (_, c) => c.toUpperCase());
  return axes.filter((x) => x.high > x.low).map((x) => `${called(x)} ${x.key === "shift" ? signed(x.low) : x.low} to ${say(x.high, { ...x, sign: x.key === "shift" })}`);
}
const fixed = (b) => [...changed(b.config, false).filter((t) => !spans(b.config).includes(t) && !/^Shape \d/.test(t)).map((t) => t.replace(/^Knocked while the arm is on its way /, "Knocked ")), ...b.config.own ? ["Own rules"] : []];
// Of the settings that not every batch of this name has, the first: { id: "Grip force 70 N" }.
function apart(all) {
  const groups = new Map(), out = new Map();
  for (const b of all) { const name = b.title || named(b.config, "task"); groups.set(name, [...groups.get(name) ?? [], [b.id, fixed(b)]]); }
  for (const group of groups.values()) for (const [id, own] of group) out.set(id, own.find((t) => group.some(([, others]) => !others.includes(t))) ?? "");
  return out;
}
const line = (parts) => parts.filter(Boolean).map((t, i) => i ? small(t) : t).join(", ").replace(/(\d) (?=[^\s\d]{1,4}(,|$))/g, "$1\u00a0");
const small = (t) => t[0].toLowerCase() + t.slice(1);
function card(b, time, other) {
  const going = ["waiting", "running"].includes(b.state), rest = b.total - b.done;
  const holder = el("div", { className: "sample" }), below = el("div", { className: "card-over", textContent: line([other]) || "\u00a0" }), faces = portraits(b.config);
  const photos = time ? el("span", { className: "batch-photos" }, faces,
    el("time", { dateTime: new Date(b.at * 1000).toISOString(), textContent: time })) : faces;
  const score = b.done ? `${b.passed}/${b.done}` : going ? "Starting" : "No results";
  let axis;
  const label = b.title || named(b.config, "task");
  const state = going ? `${rest} left` : rest ? `${rest} not run` : "";
  const link = el("a", { className: "card", href: "#/batch/" + b.id, ariaLabel: `${label}, ${time ? time + ", " : ""}${under(b)}, ${b.passed} of ${b.done} passed ${state}` },
    el("div", { className: "card-line" }, el("b", { textContent: label }),
      el("span", { className: "fraction" }, state ? el("small", { className: "silent", textContent: state }) : null, score)), below, el("div", { className: "card-art" }, photos, holder));
  hoverFacts(link, () => cardInfo(b, axis));
  runsOf(b).then((all) => {
    const axes = batchAxes(all); below.textContent = line([...over(all, axes), other]) || "\u00a0";
    if (!b.config.survive && b.kind === "many") {
      const x = axes[0];
      axis = `${x.label} ${say(x.low, x)} to ${say(x.high, x)}`;
    }
    if (all.kind === "compare") return holder.replaceChildren(matrix(all, faces));
    const chart = axes.length === 2 ? field(all.runs, ...axes, { height: 100, size: 6 }) : strip(all.runs, axes[0], { size: 6 });
    holder.replaceChildren(chart);
  }).catch(() => { holder.textContent = "Preview unavailable"; });
  return el("article", { className: "batch-card" }, link);
}
function loadingCards() {
  const cards = bones("cards", 16);
  for (const card of cards.children) {
    card.className = "batch-card";
    card.append(el("div", { className: "card" },
      el("div", { className: "card-line" }, el("span", { className: "bone" }), el("span", { className: "bone" })),
      el("div", { className: "card-art" }, bones("faces", 2), el("span", { className: "bone sample" }))));
  }
  return cards;
}
export async function index(host) {
  leave(); here = "all";
  const list = el("div", {}, loadingCards());
  host.replaceChildren(notices, list);
  const drawn = new Map();      // id → [what it showed, its card], so a card that hasn't changed stays as it is
  const step = async () => {
    let all;
    try { all = await api("/api/batches"); }
    catch (e) {
      if (here !== "all" || !list.isConnected) return;
      if (!drawn.size) list.replaceChildren(el("p", { className: "empty", role: "alert", textContent: e.message }));
      else timer = setTimeout(step, 2000);
      return;
    }
    if (here !== "all" || !list.isConnected) return;
    const times = repeatTimes(all), others = apart(all);
    const cards = all.map((b) => {
      const time = times.get(b.id), now = JSON.stringify([b.title, time, others.get(b.id), b.state, b.done, b.passed, b.dots]);
      const had = drawn.get(b.id);
      if (had?.[0] === now) return had[1];
      const c = card(b, time, others.get(b.id));
      drawn.set(b.id, [now, c]);
      return c;
    });
    list.replaceChildren(all.length ? el("div", {}, el("div", { className: "key" },
      el("span", {}, el("i", { className: "bead good" }), "Passed"),
      el("span", {}, el("i", { className: "bead rough" }), "Passed with trouble", info("passes with trouble", () => `It dropped the object, slid over ${catalog.slide ?? 5} mm in the hand, or needed another try.`)),
      el("span", {}, el("i", { className: "bead bad" }), "Failed")), el("div", { className: "cards" }, ...cards)) : el("p", { className: "empty", textContent: "No batches yet. Run 20 variations of something and they show up here." }));
    if (all.some((b) => ["waiting", "running"].includes(b.state))) timer = setTimeout(step, 2000);
  };
  await step();
}
