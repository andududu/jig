// A batch or a comparison as one file for somebody who doesn't have Jig: no links, no scripts, prints on A4.
import { reportName, differences } from "./file-notes.js";
import { still } from "./player.js";
import { happened, batchRows, varying, versions, NONE, api, amount, beside, catalog, couple, download, el, fields, forceOf, got, hasPart, idle, ignored, keep, madeWith, named, old, onOff, PART, part, productFacts, productName, sees, setTo, starts, trouble, yesNo } from "./ui.js";
import { merged, reasons } from "./why.js";

const STYLE = `@page{size:A4;margin:16mm 15mm}*{box-sizing:border-box}body{font:14px/1.5 -apple-system,BlinkMacSystemFont,"Segoe UI",Roboto,Helvetica,Arial,sans-serif;color:#1f2328;max-width:760px;margin:32px auto;padding:0 20px}
h1{font-size:24px;line-height:1.25;margin:0 0 4px}h2{font-size:15px;margin:26px 0 6px;break-after:avoid}p{margin:0 0 8px}.dim{color:#59636e}.big{font-size:22px;font-weight:600;margin:16px 0 2px}img{display:block;width:100%;border:1px solid #d1d9e0;border-radius:6px;margin:16px 0 4px}
table{border-collapse:collapse;width:100%;font-size:12.5px;font-variant-numeric:tabular-nums}th,td{text-align:left;vertical-align:top;padding:4px 12px 4px 0;border-top:1px solid #d1d9e0}thead th{border-top:0;color:#59636e;font-weight:600}thead{display:table-header-group}tr{break-inside:avoid}tbody th{font-weight:400}.tight tr>:first-child{white-space:nowrap;width:1%;padding-right:16px}
.good{color:#1a7f37;font-weight:600}.bad{color:#cf222e;font-weight:600}.two{display:flex;gap:32px}.two>div{flex:1}.two .big{margin-top:0}
h1 small{display:block;color:#59636e;font-weight:450;font-size:15px;margin:6px 0 12px}
.two>div{min-width:0;overflow-wrap:anywhere}.two td,.two th{padding-right:5px}summary{cursor:pointer}
@media screen and (max-width:660px){.two{display:block}body{margin:18px auto}table{overflow-wrap:anywhere}.tight tr>:first-child{white-space:normal}}
@media print{body{margin:0;padding:0;max-width:none;font-size:11pt}table{font-size:9.5pt}}`;
const ran = (r) => "passed" in r, small = (t) => t[0].toLowerCase() + t.slice(1), signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);
const p = (text, className = "") => el("p", { className, textContent: text }), h2 = (text) => el("h2", { textContent: text });
const mark = (r) => el("span", { className: r.passed ? "good" : "bad", textContent: r.passed ? "Passed" : "Failed" });
const table = (head, rows, tight = false) => el("table", { className: tight ? "tight" : "" }, head ? el("thead", {}, el("tr", {}, ...head.map((t) => el("th", { textContent: t })))) : null,
  el("tbody", {}, ...rows.map((row) => el("tr", {}, ...row.map((x, i) => { const c = el(i ? "td" : "th"); c.append(x); return c; })))));
const day = (b) => new Date(b.at * 1000).toLocaleDateString("en-GB", { day: "numeric", month: "long", year: "numeric" });
const VARIED = "Different from run to run";
const keys = (runs, kind) => [...new Set(runs.map((r) => r.config[kind]))];

// Every setting with the values it had. What moved from run to run says from where to where.
function settings(runs) {
  const c = runs[0].config, list = fields(c.task), whole = hasPart(c.task), out = [];
  if (whole) { const all = merged(runs.map((r) => part(r.config))); out.push(["Part", all.map(([, t]) => t).join("; "), new Set(runs.map((r) => part(r.config))).size > 1 ? VARIED : ""]); }
  for (const f of list) {
    if (whole && PART.includes(f.key)) continue;
    const seen = runs.filter((r) => !idle(f.key, r.config.settings)).map((r) => r.config.settings[f.key] ?? f.default); if (!seen.length) continue;
    const a = Math.min(...seen), z = Math.max(...seen), say = f.low < 0 ? signed : String;
    out.push([c.object ? f.label.replace(/^Block (.)/, (_, ch) => ch.toUpperCase()) : f.label, a === z ? setTo(f, a) : `${say(a)} to ${amount(say(z), f.unit)}`, a !== z ? VARIED : a !== f.default ? `Usually ${setTo(f, f.default)}` : ""]);
  }
  const force = [...new Set(runs.map((r) => forceOf(r.config)))]; if (force.length === 1 && force[0]) { const f = catalog.bodies[c.body]?.force; out.push(["Grip force", `${force[0]} N`, c.force ? "Set by hand" : f?.label ?? (f?.ours ? "Our estimate" : "")]); }      // whose number it is stands beside it: a customer would take it for the maker's
  return out;
}
// What had to be true for a pass, and what was measured over all runs.
function checks(runs) {
  const all = new Map(); for (const r of runs) for (const c of r.checks ?? []) { const k = `${c.own ? c.part : ""} ${c.key} ${c.label}`; all.set(k, [...(all.get(k) ?? []), c]); }
  return [...all.values()].map((list) => {
    const [c] = list, plain = c.key !== "drops" && c.unit !== "contacts", v = list.map((x) => x.got), a = Math.min(...v), z = Math.max(...v), bad = list.filter((x) => !x.passed).length;
    const far = (n) => n > 1000 ? "over 1000" : n;      // something flew off the table, and how far says nothing
    if (list.every(yesNo)) return [c.label, "yes", a ? "yes" : z ? `yes in ${v.filter(Boolean).length} of ${v.length}` : "no", bad ? `${bad} of ${list.length}` : "none"];
    return [c.label + (c.own ? " (own rule)" : ""), merged(list.map((x) => x.need)).map(([, t]) => t).join("; "), plain ? (a === z ? amount(far(a), c.unit) : `${a} to ${amount(far(z), c.unit)}`) : [...new Set(list.map(got))].join(", "), bad ? `${bad} of ${list.length}` : "none"];
  });
}
const facts = (k, { task, body }) => { const b = catalog.brains[k], card = b?.pairs?.[couple(task, body)]?.card ?? b?.card ?? {}; return [b?.pairs && card.sees || sees(k), card.use, card.misses && `Misses: ${card.misses}`].filter(Boolean).join(" "); };
const failed = (runs) => { const why = reasons(runs); return why.length ? table(null, why.map(([n, t]) => [`${n} ×`, t]), true) : p("No run failed."); };
async function picture(config) {
  try { return await still(await api("/api/scene", { ...config, brain: "watch", told: undefined })); } catch { return null; }      // a robot that has left, or a browser without 3D: the report goes without
}
// Twenty rows that all say the same are one sentence. sides: [[name, runs]]; null if the results of any side differ.
function samey(sides) {
  if (!sides.every(([, runs]) => runs.length > 1 && runs.every((r) => r.passed === runs[0].passed))) return null;
  const varied = settings(sides.flatMap(([, runs]) => runs)).filter(([, , note]) => note === VARIED).map(([label, value]) => `${small(label)}, ${value}`).join("; ");
  return p(`${sides.map(([name, runs]) => `“${name}” ${runs[0].passed ? "passed from every start" : "failed from every start"}`).join(", ")}.${varied ? ` What changed from start to start: ${varied}.` : ""}`);
}
const simulated = (runs) => { const all = [...new Set(runs.map((r) => named({ sim: r.config.sim ?? "mujoco" }, "sim")))]; return p(`Simulator${all.length > 1 ? "s" : ""}: ${all.join(" and ")}`); };
// Use the original order here, including any missing results. The visible results
// table above may be sorted by a setting or replaced by a single sentence.
function startList(b) {
  const varied = varying(b.config).filter((f) => b.config.survive ? b.config.survive[f.key] : f.key === "shift");
  const rows = b.runs.filter(({ config: c }) => c.body === b.runs[0].config.body && c.brain === b.runs[0].config.brain);
  const values = (key) => rows.map((r) => r.config.settings[key] ?? NONE).join(", ");
  const sources = Object.entries(b.object_sources ?? {}).map(([k, v]) => {
    const f = fields(b.config.task).find((f) => f.key === k);
    return `${f?.label ?? k} ${amount(v.value, f?.unit ?? "")} (${v.kind})`;
  });
  return el("details", {}, el("summary", { textContent: `Starting values in run order · ${named(b.config, "brain")}` }),
    p("Seeds — " + rows.map((r) => r.config.seed ?? NONE).join(", ")),
    ...varied.map((f) => p(`${f.label}${f.unit ? " (" + f.unit + ")" : ""} — ${values(f.key)}`)),
    sources.length ? p(`Source values for ${b.config.object} — ${sources.join(", ")}. Variations are test inputs.`) : null);
}
function made(runs, batches, includeStarts = true) {
  const known = [...new Set(runs.map(versions).map((v) => v.jig_version === NONE && v.simulator_version === NONE ? `Which version of Jig and ${named({ sim: v.simulator }, "sim")} it was wasn't recorded` : `Jig ${v.jig_version}, ${named({ sim: v.simulator }, "sim")} ${v.simulator_version}`))];
  const real = [...new Map(runs.flatMap(madeWith).map((x) => [x.name, x])).values()];
  return [...real.length ? [h2(real.length > 1 ? "The real products" : "The real product"), ...real.map((x) => el("p", {}, ...productName(x), `. ${productFacts(x).map(([k, t]) => `${k}: ${t}.`).join(" ")}`))] : [], h2("Where this comes from"),
    ...(includeStarts ? batches.map(startList) : []),
    runs.some(old) ? p("These runs used older gripper settings. They may turn out differently now.") : null,
    p(`Run on ${[...new Set(batches.map(day))].join(" and ")} with Jig. ${batches.length > 1 ? "Batches" : "Batch"} ${batches.map((b) => b.id).join(" and ")}.${known.length ? ` ${known.join("; ")}.` : ""}`, "dim")];
}
async function save(name, title, parts) {
  const body = el("body", {}, ...parts.flat().filter(Boolean)), page = el("html", { lang: "en" });
  page.append(el("head", {}, el("meta", { name: "viewport", content: "width=device-width" }), el("title", { textContent: title }), el("style", { textContent: STYLE })), body);
  page.querySelector("head").prepend(Object.assign(document.createElement("meta"), { httpEquiv: "Content-Type", content: "text/html; charset=utf-8" }));
  keep(name, "<!doctype html>\n" + page.outerHTML, "text/html");
}
const tail = (runs, batches) => [h2("What counted as passed"), timing(batches[0].config), table(["Check", "Needed", "Measured", "Not met in"], checks(runs)),
  h2("Settings"), table(null, settings(runs)), ...made(runs, batches)];
const shot = (src, runs) => src ? [el("img", { src, alt: "The start of a run" }), p(`The start of the first run${runs[0].config.settings.shift ? `, moved ${signed(runs[0].config.settings.shift)} mm from the usual spot` : ""}.`, "dim")] : [];

const without = (n, b) => n ? p(`${n} more ${n === 1 ? "run has" : "runs have"} no result and ${n === 1 ? "isn't" : "aren't"} counted. ${[...new Set(batchRows(b).filter((r) => !ran(r)).map((r) => r.why))].join(" ")}`) : null;
export function identity(b) {
  const c = b.config, robot = catalog.bodies[c.body], force = forceOf(c);
  const object = c.object || c.scan || (hasPart(c.task) ? part(c) : "");
  const sim = named({ sim: c.sim ?? "mujoco" }, "sim");
  if (b.kind === "compare") return { object, arm: "All arms", sim, id: b.id };
  const inputs = Object.fromEntries(varying(c).map((f) => {
    const value = c.settings[f.key] ?? f.default, range = c.survive?.[f.key];
    const label = f.label.replace(/^Block (.)/, (_, ch) => ch.toUpperCase());
    return [f.key, `${label} ${range ? range.join(" to ") : value}${f.unit ? " " + f.unit : ""}`];
  }));
  return {
    inputs, object, arm: robot?.arm ?? named(c, "body"), hand: robot?.gripper,
    force: force == null ? "Grip force unknown" : `${force} N`, ours: !c.force && !!robot?.force?.ours, sim, brain: named(c, "brain"), id: b.id,
  };
}
const setupLine = ({ arm, hand, force, ours, sim, brain }, heading = "") =>
  [arm, hand, force, sim, brain].filter((value) => value && !heading.split(" · ").includes(value)).map((value) => ours && value === force ? `${value}, our estimate` : value).join(" · ");
export function jobTitle(c) {
  const name = named(c, "task"), object = c.object || c.scan;
  if (!object) return name;
  return /the block\b/i.test(name) ? name.replace(/the block\b/i, () => object) : `${name} · ${object}`;
}
function timing(c) {
  const hold = catalog.tasks[c.task]?.hold;
  return hold ? p(`End checks use the worst reading in the last ${hold} s. A last frame can look settled even if the part moved too fast earlier in that interval. Limits that apply throughout use the whole run.`, "dim") : null;
}

export async function batchReport(b, { under, found }) {
  const runs = b.runs.filter(ran), c = b.config, all = b.kind === "compare", job = jobTitle(c), good = runs.filter((r) => r.passed).length, brains = keys(runs, "brain"), bodies = keys(runs, "body"), missing = b.runs.length - runs.length;
  const title = job, setup = identity(b), src = await picture(runs[0].config);
  // How far from failing the job is as it stands, from the check before a run. Only where the engine has measured it.
  const { told: _, survive: __, count: ___, ...plain } = c, { room = [] } = all ? {} : await api("/api/check", plain).catch(() => ({}));
  const start = (r) => b.told ? b.told.ranges.map((x) => amount(r.config.settings[x.key], x.unit)).join(", ") : `${signed(r.config.settings.shift)} mm`;
  // From the lowest value to the highest, the one that decides first, so the edge between passed and failed is seen.
  const order = b.told ? [...b.told.inside?.decides ?? [], ...b.told.ranges.map((x) => x.key)] : [], by = (x, y) => { for (const k of order) { const d = x.config.settings[k] - y.config.settings[k]; if (d) return d; } return 0; };
  const rows = b.told ? [...runs].sort(by) : [...runs].sort((x, y) => x.config.settings.shift - y.config.settings.shift);
  await save(reportName(c.task, [setup]), title, [
    el("h1", {}, title, el("small", { textContent: setupLine(setup) })),
    p(`${good} of ${runs.length} runs passed`, "big"), found && (good < runs.length || b.told?.inside) ? p(found) : null,      // where it starts to fail: what somebody varied it for. For a catalog object also what a full pass leaves open
    without(missing, b),
    all ? p(under) : p(facts(c.brain, c)), ...beside(runs, all).map((t) => p(t)),
    ignored(c) ? p(ignored(c)) : null,
    ...shot(src, runs), ...(good < runs.length ? [h2("Reported failures"), failed(runs)] : []),
    ...(room.length ? [h2("How much room is left, estimated"), ...room.map((x) => p(x.line))] : []),
    h2(all ? "Passed, by arm and brain" : "Every run"), all ? table(["", ...brains.map((k) => catalog.brains[k]?.name ?? k)], bodies.map((k) => [catalog.bodies[k]?.name ?? k, ...brains.map((n) => { const some = runs.filter((r) => r.config.body === k && r.config.brain === n), ok = some.filter((r) => r.passed).length; return some.length ? el("span", { className: ok === some.length ? "good" : ok ? "" : "bad", textContent: `${ok} of ${some.length}` }) : "–"; })]))
      : (missing ? null : samey([[named(c, "brain"), runs]])) ?? table([b.told ? b.told.ranges.map((x) => x.label).join(", ") : "Moved", "Result", ""], rows.map((r) => [start(r), mark(r), r.passed ? r.why || trouble(r) : happened(r).say]), true),
    ...all ? [starts(b.runs, c) ? p(`Every arm and brain had the same ${b.runs.length / keys(b.runs, "body").length / keys(b.runs, "brain").length} starts: ${starts(b.runs, c)}.`, "dim") : null, h2("What the brains get to know"), table(null, brains.map((k) => [catalog.brains[k]?.name ?? k, facts(k, c)]))] : [], ...tail(runs, [b])]);
}
// Two independently saved batches may have different starts or even different counts.
// Keep each batch's numbers, checks and explanations in its own column.
export async function twoReport(two, { rows, said, start, label } = {}) {
  const c = two[0].config, setups = two.map(identity);
  const names = differences(setups).map((name, i) => name === two[i].id ? `Batch ${i + 1} · ${day(two[i])}` : name);
  const runs = two.map((b) => b.runs.filter(ran)), titles = [...new Set(two.map((b) => jobTitle(b.config)))];
  const title = titles.join(" / ");
  const same = (a, b) => a && b && a.config.seed === b.config.seed && a.config.scan === b.config.scan &&
    a.config.object === b.config.object && JSON.stringify(a.config.settings) === JSON.stringify(b.config.settings) &&
    JSON.stringify(a.config.misplaced) === JSON.stringify(b.config.misplaced);
  const paired = rows?.length && start && rows.length === two[0].runs.length && rows.length === two[1].runs.length &&
    rows.every(([a, b]) => same(a, b));
  const values = two.map((b) => new Map(settings(b.runs).map(([k, v, note]) => [k, k === "Grip force" && note ? `${v}, ${small(note)}` : v])));
  const labels = new Set(values.flatMap((m) => [...m.keys()]));
  const columns = [...labels].map((key) => [key, ...values.map((m) => m.get(key) ?? "—")]);
  const pictures = [];
  for (const list of runs) pictures.push(list.length ? await picture(list[0].config) : null);
  if (pictures.some((src) => !src)) pictures.fill(null);
  const sides = two.map((b, i) => {
    const list = runs[i], good = list.filter((r) => r.passed).length;
    return el("div", {}, h2(names[i]), p(setupLine(setups[i], names[i]), "dim"),
      p(list.length ? `${good} of ${list.length} passed` : "No results", "big"),
      without(b.runs.length - list.length, b), ...beside(list).map((t) => p(t)), p(facts(b.config.brain, b.config)),
      ...shot(pictures[i], list), ...(list.some((r) => !r.passed) ? [h2("Reported failures"), failed(list)] : []),
      startList(b));
  });
  await save(reportName(c.task, setups), title, [
    el("h1", { textContent: title }), simulated(runs.flat()),
    el("div", { className: "two" }, ...sides),
    h2("Settings"), table(["Setting", ...names], columns),
    ...(paired ? [said ? p(said) : null, h2("Results by start"),
      table([label || "Start", ...names], rows.map(([a, b]) => [start(a), ...[a, b].map((x) => ran(x) ? mark(x) : "No result")]))]
      : [p("Each column counts its own starts. The rows are not paired.")]),
    timing(c),
    ...runs.flatMap((list, i) => list.length ? [h2(`Checks · ${names[i]}`), table(["Check", "Needed", "Measured", "Not met in"], checks(list))] : []),
    ...made(runs.flat(), two, false),
  ]);
}
// The picture takes a moment, so the button says so.
export function reportButton(make) {
  const b = download("Report", async () => { b.disabled = true; try { await make(); } finally { b.disabled = false; } }, "One file for a colleague: opens in any browser, prints on A4");
  return b;
}
