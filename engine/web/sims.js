// The Simulators tab: one table. Which simulator new jobs start in, the latest job in all of them, and how 20 starts of every task came
// out in each (simulators.json).
import { api, catalog, el, fields, named, readable, word } from "./ui.js";
import { info } from "./info.js";
import { bones } from "./skeleton.js";

let play;
export async function setup(open) { play = open; return true; }
// Is this the run that a click asks for: the same robot, brain, task, simulator and settings, nothing added?
export const alike = (r, c) => ["body", "brain", "task"].every((k) => r.config[k] === c[k]) && (r.config.sim ?? "mujoco") === (c.sim ?? "mujoco") && !r.config.force && !r.config.object && !r.config.motors && !r.config.believed && !r.config.misplaced && !r.config.training &&
  !r.checks.some((x) => x.own) && fields(c.task).every((f) => (r.config.settings[f.key] ?? f.default) === (c.settings[f.key] ?? f.default));

const STANDARD = "jig-sim", ARM = "jig-sims-arm";
const kept = (key) => { try { return localStorage.getItem(key); } catch { return null; } };
const standard = (sims) => sims.find((s) => s.ready && s.key === kept(STANDARD))?.key ?? "mujoco";

function unavailable(sim, config) {
  if (!sim.ready) return "Not installed";
  if (!catalog.bodies[config.body] || (sim.arms && !sim.arms.includes(config.body))) return "Can't run this robot";
  if (!catalog.tasks[config.task] || (sim.jobs && !sim.jobs.includes(config.task))) return "Can't run this task";
  return "";
}

const narrow = () => matchMedia("(max-width:600px)").matches;
const dot = (how) => el("span", { className: "sims-dot sims-" + how, ariaHidden: "true" });

function logo(sim) { return el("div", { className: "sims-logo" }, el("span", { textContent: sim.name })); }

// Keep the links when someone opens a replay and comes back. A newer job replaces them.
const results = new Map();
let running = false, latest;
function result(card, value) {
  card.cell.replaceChildren(...typeof value === "string" ? [el("span", { className: "dim", textContent: value })] :
    [el("a", { href: "#" + value.id, title: value.why || "" }, dot(value.passed ? "good" : "bad"), word(value))]);
}
function report(card, value) { results.set(card.sim.key, value); result(card, value); }

async function compare(job, cards, button, error) {
  running = button.disabled = true;
  latest = job.id;
  error.hidden = true;
  results.clear();
  for (const card of cards) report(card, "Waiting");
  try {
    // The list has the settings, but only the full run has a job file's own pass rules.
    const custom = job.checks?.some((c) => c.own);
    const own = custom ? (await api("/api/runs/" + job.id)).own : undefined;
    if (custom && !own) throw new Error("Couldn’t load this job’s pass rules.");
    const { body, brain, task, settings, seed, force, told } = job.config;
    for (const card of cards) {
      report(card, "Running");
      try {
        const { id, passed, why } = await api("/api/run", { body, brain, task, settings, seed, force, told, own, sim: card.sim.key });
        if (!id || typeof passed !== "boolean") throw new Error("The simulator returned no verdict.");
        latest = id;
        report(card, { id, passed, why });
      } catch (e) { report(card, `No result. ${e.message}`); }
    }
  } catch (e) {
    for (const card of cards) report(card, "Not run");
    error.textContent = e.message; error.hidden = false;
  } finally { running = button.disabled = false; }
}

// The same 20 starts of every task in every simulator, for one robot: a green dot where all passed, the number where not.
// First the tasks where the simulators come out differently, then the others by name.
function measured(sims, data, arm) {
  const rows = Object.entries(data.table[arm]).filter(([task]) => catalog.tasks[task]);
  const why = (task, sim) => data.agree.differ.concat(data.agree.silent, data.agree.alike).find((d) => d.robot === catalog.bodies[arm]?.name && d.job === catalog.tasks[task].name && d.simulator === sim.name)?.why ?? sim.differs?.[task] ?? "";
  const all = (got) => Object.values(got).every(([n, of]) => n === of && of === 20);
  rows.sort(([a, x], [b, y]) => all(x) - all(y) || catalog.tasks[a].name.localeCompare(catalog.tasks[b].name));
  const lines = rows.map(([task, got]) => el("tr", {}, el("th", { scope: "row", textContent: catalog.tasks[task].name }), ...sims.map((sim) => {
    const [n, of] = got[sim.key] ?? [], reason = of && (n < 20 || of < 20) ? why(task, sim) : "";
    if (of === undefined) return el("td", { className: "dim", ariaLabel: "Not run", textContent: "–" });
    // A click plays one of the starts: where the simulators differ, one that tells them apart, and the same one in every simulator.
    const go = (...inside) => sim.ready ? el("button", { type: "button", className: "sims-go", title: "Play one", ariaLabel: `${catalog.tasks[task].name} in ${sim.name}: ${n} of ${of} passed${of < 20 ? `, ${20 - of} gave no answer` : ""}. Play one`,
      onclick: () => play({ body: arm, brain: "watch", task, settings: { shift: 0, ...data.telling[arm]?.[task] }, sim: sim.key }) }, ...inside) : el("span", { role: "img", ariaLabel: `${n} of ${of} passed` }, ...inside);
    // A number we no longer fully believe ourselves keeps standing, with a mark and what is being looked at (sim.recheck).
    const again = sim.recheck?.[task] ?? "", cell = again ? { className: "sims-again" } : {};
    if (n === 20) return el("td", cell, go(dot("good")), again ? info(`${catalog.tasks[task].name} in ${sim.name}`, () => again) : null);
    const phone = narrow(), short = 20 - of, count = el("span", { className: "sims-count", style: `white-space:${short ? "normal" : "nowrap"}`, textContent: short ? `${n} passed, ${short} no answer` : `${n} of ${of}` }), why1 = reason || again ? info(`${catalog.tasks[task].name} in ${sim.name}`, () => [reason, again].filter(Boolean).join(" ")) : null;
    return el("td", cell, ...phone ? [go(dot(n === of ? "good" : n ? "some" : "bad"), count), why1] : [go(dot(n === of ? "good" : n ? "some" : "bad"), count), why1]);      // on a phone the count goes below, so that a line isn't three high
  })));
  // On a phone, two dozen rows of nothing but green dots hide the few that say something: they stand behind one line.
  const same = rows.filter(([, got]) => all(got)).length; if (!narrow() || same < 4) return lines;
  const rest = lines.slice(rows.length - same), more = el("button", { type: "button", className: "link", ariaExpanded: "false", textContent: `${same} ${same < rows.length ? "more " : ""}jobs passed all 20 wherever they ran` });
  rest.forEach((r) => { r.hidden = true; }); more.onclick = () => { const open = more.ariaExpanded !== "true"; more.ariaExpanded = String(open); rest.forEach((r) => { r.hidden = !open; }); };
  return [...lines.slice(0, rows.length - same), el("tr", { className: "sims-more" }, el("th", { colSpan: sims.length + 1 }, more)), ...rest];
}

function draw(host, sims, job, data) {
  const error = el("p", { role: "alert", className: "bad", hidden: true }), key = standard(sims), config = job?.config, phone = narrow();
  const cards = sims.map((sim) => {
    const why = config ? unavailable(sim, config) : "", cell = el("td", { role: "status" }, el("span", { className: "dim", textContent: why || "–" }));
    return { sim, cell, canRun: !!config && !why };
  });
  if (job?.id !== latest) results.clear();
  for (const card of cards) {
    if (card.canRun && results.has(card.sim.key)) report(card, results.get(card.sim.key));
    else if (config && !config.batch && card.sim.key === (config.sim ?? "mujoco")) result(card, job);      // where it ran already
  }
  const heads = sims.map((sim) => {
    const pick = el("input", { type: "radio", name: "sims-standard", ariaLabel: `${sim.name} for new jobs`, checked: sim.key === key, onchange() {
      try { localStorage.setItem(STANDARD, sim.key); }
      catch { error.textContent = "This browser couldn’t save the default simulator."; error.hidden = false; return; }
      dispatchEvent(new CustomEvent("jig-sim", { detail: sim.key }));      // for the form, which is open in the same visit
    } });
    return el("th", { scope: "col" }, logo(sim), el("div", { className: "dim" }, sim.version ? (phone ? sim.version : `${sim.name} ${sim.version}`) : phone ? "Not here" : "Not installed here", sim.version ? null : info("these results", () => "The results below are from 1 January.")),
      sim.ready ? el("label", {}, pick, phone ? null : "For new jobs") : null);
  });
  const ready = cards.filter((card) => card.canRun);
  const about = config ? [el("small", { className: "dim", textContent: "Latest job" }), el("a", { href: "#" + job.id, textContent: job.title ?? named(config, "task") }), el("small", { className: "dim", textContent: named(config, "brain") }),
    el("button", { type: "button", className: "main", textContent: "Run it in all", disabled: !ready.length, onclick: (e) => compare(job, ready, e.currentTarget, error) })] : null;
  // On a phone the job has a line of its own above its results: beside four columns it had room for two words.
  const first = !about ? [] : phone ? [el("tr", { className: "sims-latest" }, el("th", { colSpan: sims.length + 1 }, el("div", {}, ...about))), el("tr", { className: "sims-latest" }, el("th", { scope: "row", textContent: "Result" }), ...cards.map((c) => c.cell))]
    : [el("tr", { className: "sims-latest" }, el("th", { scope: "row" }, ...about), ...cards.map((c) => c.cell))];
  const body = el("tbody"), arms = Object.keys(data.table).filter((k) => catalog.bodies[k]);
  let arm = arms.includes(kept(ARM)) ? kept(ARM) : arms.includes(config?.body) ? config.body : arms[0];
  const tabs = arms.map((k) => el("button", { type: "button", textContent: catalog.bodies[k].name, onclick() { arm = k; try { localStorage.setItem(ARM, k); } catch {} fill(); } }));
  const fill = () => { tabs.forEach((b, i) => b.setAttribute("aria-pressed", arms[i] === arm)); body.replaceChildren(...measured(sims, data, arm)); };
  fill();
  host.replaceChildren(error, el("section", { className: "box sims-box" }, el("table", { className: "sims-table" },
    el("thead", {}, el("tr", {}, el("td", { className: "sims-for", textContent: phone ? "For new jobs" : "" }), ...heads)), el("tbody", {}, ...first),
    el("tbody", {}, el("tr", { className: "sims-arms" }, el("th", { colSpan: sims.length + 1, scope: "colgroup" }, el("span", { textContent: "The same 20 starts in each" }), el("small", { className: "dim", textContent: "Click a result to play one." }), el("p", { className: "dim sims-easy", textContent: "All with the usual objects and settings. Harder cases can come out further apart." }), el("div", { className: "names" }, ...tabs)))), body)));
}

export async function show(host) {
  if (running) return;
  const loading = bones("rows", 8);
  host.replaceChildren(loading);
  try {
    const [sims, runs, data] = await Promise.all([api("/api/simulators"), api("/api/runs"), api("simulators.json")]), [job] = readable(runs);
    if (host.contains(loading)) draw(host, sims, job, data);
  } catch (e) { if (host.contains(loading)) host.replaceChildren(el("p", { className: "empty", textContent: e.message })); }
}
