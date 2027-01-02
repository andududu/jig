// Small things every page uses.
export const $ = (id) => document.getElementById(id);
export const el = (tag, props = {}, ...kids) => { const e = Object.assign(document.createElement(tag), props); e.append(...kids.filter((k) => k != null)); return e; };
export const api = async (path, body) => {
  const r = await fetch(path, body && { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) }).catch(() => null);
  if (!r || r.status === 502 || r.status === 504) throw Object.assign(new Error("The engine isn't answering. Try again in a moment."), { status: 0 });
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw Object.assign(new Error(data.error || "Something went wrong."), { status: r.status, fields: data.fields });
  if (data?.runs && data.config?.survive) data.runs.forEach((r) => seat(r.config, data.config.survive));
  return data;
};
// A batch can vary how far a camera sits out of place. Such a value doesn't stand among the settings but in config.misplaced.top[0]; here it is laid
// beside the settings under the range's own key, so that every plot and list finds it. It isn't enumerable: it never goes back to the engine.
const CAMERA = /^misplaced\.(\w+)\.(right|up|back)$/, WAY = ["right", "up", "back"], WAYS = { right: "to the right", up: "towards the top of its picture", back: "too high" };
function seat(config, survive) { for (const key of Object.keys(survive)) { const m = key.match(CAMERA); if (m && config?.settings) Object.defineProperty(config.settings, key, { value: config.misplaced?.[m[1]]?.[WAY.indexOf(m[2])] ?? 0, enumerable: false, configurable: true }); } }
const camera = (key) => { const [, name, way] = key.match(CAMERA); return { key, label: `${name[0].toUpperCase()}${name.slice(1).replace("_", " ")} camera out of place, ${WAYS[way]}`, unit: "mm", default: 0, low: -100, high: 100, step: 1 }; };

// What the page can't start without. While the engine restarts, keep asking instead of staying empty.
export async function need(path) {
  for (let line; ; await new Promise((r) => setTimeout(r, 1000))) {
    try { const data = await api(path); line?.remove(); return data; }
    catch (e) { if (e.status) throw e; if (!line) document.querySelector("header").after(line = el("p", { className: "wait", role: "status", textContent: "Waiting for the engine to start" })); }
  }
}
export const catalog = await need("/api/catalog");
export const LISTS = { body: "bodies", brain: "brains", task: "tasks", sim: "sims" };
// The name of a run's body, brain, task or simulator. A key the engine no longer knows is shown as it is.
export const named = (config, kind) => config.names?.[kind] ?? catalog[LISTS[kind]]?.[config[kind]]?.name ?? config[kind] ?? "";
export const fields = (task) => { const t = catalog.tasks[task]; return t ? [...t.own, ...t.common] : []; };
// The runs this page can show. One made elsewhere, without the settings of a job, would stop everything that reads the list.
export const readable = (runs) => runs.filter((r) => r.config?.settings && r.config.body && r.config.task && Array.isArray(r.checks));
// The settings of a job, and what else its batch varies.
export const varying = (config) => [...fields(config.task), ...Object.keys(config.survive ?? {}).filter((k) => CAMERA.test(k)).map(camera)];
export const known = (config) => ["body", "brain", "task"].every((k) => catalog[LISTS[k]][config[k]]);
// A robot can leave the page for a while. Its runs stay in the list, but there are no shapes to draw them with.
export const GONE = "This robot isn't on Jig right now, so its run can't be shown.", gone = (r) => !catalog.bodies[r.config.body];
export const amount = (v, unit) => unit ? `${v} ${unit}` : `${v}`;
// A part has a shape and three sizes, which people say in one go. For the engine a 0 means "as wide as it is".
export const PART = ["shape", "size", "depth", "height"];
const PLAIN = { shape: "Shape", size: "Width or diameter", depth: "Depth", height: "Height", offset: "Weight off centre" };
for (const t of Object.values(catalog.tasks)) if (t.own.some((f) => f.key === "shape")) for (const f of t.own) f.label = PLAIN[f.key] ?? f.label;
export const hasPart = (task) => fields(task).some((f) => f.key === "shape");
export function sizes({ task, settings }) {
  const v = Object.fromEntries(fields(task).filter((f) => PART.includes(f.key)).map((f) => [f.key, settings[f.key] ?? f.default]));
  return { ...v, depth: v.shape ? v.size : v.depth || v.size, height: v.height || v.size };
}
export const part = (config) => { const s = sizes(config); return config.scan ? `${s.size} × ${s.depth} × ${s.height} mm scanned shape` : s.shape ? `${s.size} mm wide, ${s.height} mm high cylinder` : `${s.size} × ${s.depth} × ${s.height} mm box`; };
const usual = (task) => part({ task, settings: {} });
// A setting that is only on or off, and one that means nothing while another is 0.
export const onOff = (f) => f.key !== "shape" && !f.choice && f.low === 0 && f.high === 1 && f.step === 1 && !f.unit;
export const NEEDS = { knock_at: "knock", knock_high: "knock", knock_push: "knock" };
export const idle = (key, settings) => !!NEEDS[key] && !settings[NEEDS[key]] || key === "knock_at" && settings.knock_high > 0 || key === "depth" && settings.shape === 1;
// Each brain has its own way to be wrong about where a thing is. One that is told positions can be told them wrong: blur and shake.
// One that looks for itself never reads those; its camera can sit out of place instead (misplaced). Light and colours reach only the ones that see.
export const looks = (brain) => brain === "camera" || catalog.brains[brain]?.group === "Robot model";
const told = (brain) => catalog.brains[brain]?.positions ?? !(looks(brain) || brain === "routine");      // does it read the positions it is told (engine/uses.py)
export const unused = (brain, key) => key === "blur" || key === "shake" ? !told(brain) : key === "look" && ["routine", "glance", "watch"].includes(brain);
const SET = ["top", "front", "top_close", "wrist"];      // the ones the engine can put out of place; a chosen one on the hand isn't among them
export const eyes = (brain) => (catalog.brains[brain]?.cameras ?? (brain === "camera" ? ["top"] : [])).filter((c) => SET.includes(c));      // the cameras it looks through
export const ignored = (config) => { const k = ["blur", "shake"].some((k) => config.settings?.[k] && unused(config.brain, k)); return k ? "Position error isn't used by this brain." : ""; };
export const setTo = (f, v) => f.choice ? f.choice[v] ?? `${v}` : onOff(f) ? (v ? "On" : "Off") : amount(v, f.unit);
// The same in a list, where an on/off setting keeps its number: only a choice is told by its name.
export const saying = (f, v) => f.choice ? setTo(f, v) : amount(v, f.unit);
// Settings that were moved away from where the task starts.
// The ranges a batch was drawn from, in words.
export const spans = (config) => varying(config).filter((f) => config.survive?.[f.key]).map((f) => f.choice ? `${f.label}: ${setTo(f, config.survive[f.key][0])} to ${setTo(f, config.survive[f.key][1])}` : `${f.label} ${config.survive[f.key][0]} to ${amount(config.survive[f.key][1], f.unit)}`);
const oneSize = (config) => hasPart(config.task) && !PART.some((k) => config.survive?.[k]);      // not while a batch varies it
// A knock always comes with its time, since the same knock a moment later can end differently. In a batch the object starts somewhere
// else in every run, so there its place is left out (place = false).
// What a job file says beyond the form's own fields, in words.
const carried = (keys = []) => keys.map((k) => `With ${catalog.sensors?.products[k]?.name.replace(/^ATI Industrial Automation /, "ATI ").replace(/^Universal Robots UR5e$/, "the UR5e's own force sensor").replace(/^Intel /, "") ?? k}`);
export const aside = ({ motors, sensors, training, believed = {}, misplaced = {}, task, survive = {} }) => [...motors ? ["Maker's motor limits"] : [], ...carried(sensors), ...training ? [`Training ${training}`] : [],
  ...Object.entries(believed).map(([k, v]) => { const f = fields(task).find((x) => x.key === k); return `Brain told: ${f.key === "size" ? "width" : f.label[0].toLowerCase() + f.label.slice(1)} ${amount(v, f.unit)}`; }),
  ...Object.entries(misplaced).filter(([k]) => !Object.keys(survive).some((x) => x.startsWith(`misplaced.${k}.`))).map(([k, v]) => `${k[0].toUpperCase()}${k.slice(1).replace("_", " ")} camera ${+Math.hypot(...v).toFixed(1)} mm out of place`)];
export function changed(config, place = true) {
  const { survive = {}, task } = config, settings = Object.fromEntries(Object.entries(config.settings).filter(([k]) => k === "look" || !unused(config.brain, k))), now = (f) => settings[f.key] ?? f.default, list = fields(task), at = Object.fromEntries(list.map((f) => [f.key, f])), label = (f) => config.object ? f.label.replace(/^Block (.)/, (_, c) => c.toUpperCase()) : f.label;      // a thing with a name isn't a block
  const knock = settings.knock && at.knock_at && !survive.knock && !survive.knock_at;
  const say = (f) => knock && f.key === "knock" ? `Knocked ${amount(settings.knock, f.unit)} ${now(at.knock_high ?? { key: "", default: 0 }) ? `with the hand ${amount(settings.knock_high, "mm")} above` : `at ${amount(now(at.knock_at), at.knock_at.unit)}`}` : f.key === "shift" && !now(f) ? "In its usual spot" : f.choice ? `${label(f)}: ${setTo(f, now(f))}` : onOff(f) ? f.label : `${label(f)} ${amount(now(f), f.unit)}`;
  return [...spans(config), ...aside(config), ...config.force ? [`Grip force ${config.force} N`] : [], ...oneSize(config) && part(config) !== usual(task) ? [part(config)] : [],
    ...list.filter((f) => !(PART.includes(f.key) && oneSize(config)) && !survive?.[f.key] && now(f) !== f.default && !idle(f.key, settings) && !(knock && (f.key === "knock_at" || f.key === "knock_high")) && (place || f.key !== "shift")).map(say)];
}
// What differs between the starts of a comparison, in words: "45 mm and 800 g; 55 mm and 1200 g", or how far the object was moved.
export function starts(runs, { task, survive }) {
  const list = varying({ task, survive }).filter((f) => survive ? survive[f.key] : f.key === "shift"), first = runs.filter((r) => r.config.body === runs[0].config.body && r.config.brain === runs[0].config.brain);
  const say = (f, v) => f.choice ? setTo(f, v) : f.unit ? amount(v, f.unit) : `${f.label.toLowerCase()} ${v}`, sign = (v) => (v > 0 ? "+" : v < 0 ? "−" : "") + Math.abs(v);
  if (!list.length || first.length < 2) return "";
  return survive ? first.map((r) => list.map((f) => say(f, r.config.settings[f.key])).join(list.length > 2 ? ", " : " and ")).join("; ") : `moved ${first.map((r) => sign(r.config.settings.shift)).join(", ")} ${list[0].unit}`;
}
// The settings a task has if nobody touches them.
export const plainly = (task) => [...hasPart(task) ? [part({ task, settings: {} })] : [], ...catalog.tasks[task].own.filter((f) => !(hasPart(task) && PART.includes(f.key)) && !(f.key === "offset" && !f.default) && !f.more).map((f) => f.choice ? `${f.label}: ${f.choice[f.default]}` : onOff(f) ? `${f.label}: ${f.default ? "on" : "off"}` : `${f.label} ${amount(f.default, f.unit)}`)].join(" · ");
// Where it was simulated belongs in the heading, unless that is the usual place.
export const inSim = (config) => config.sim ? `, in ${named(config, "sim")}` : "";
// How the hands hold was corrected twice, so results from before and after can't be compared. A run carries a number (bodies.GRIPPERS), the catalog says the current one.
// By number: what a run from before it is called. All three simulators changed with 3.
const SETTINGS = { short: "Old gripper settings", run: "Old gripper settings.", many: "These runs used older gripper settings." };      // 2, on 28 December 2026: the hands' force and speed
const HOLDS = { 2: { ...SETTINGS, line: "Before the hands' force and speed were corrected on 28 December 2026" }, 3: { line: "Before the grip was corrected on 2 January 2027", short: "Before the grip was corrected", run: "Made before the grip was corrected on 2 January 2027.", many: "These runs were made before the grip was corrected on 2 January 2027." } };
export const grip = (r) => r.grippers ?? 1;
/** What was corrected after this run, the oldest first missing, or null. */
export const older = (r) => catalog.grippers == null || grip(r) === catalog.grippers ? null : grip(r) < catalog.grippers && HOLDS[grip(r) + 1] || SETTINGS;
/** In a list with the newest run first: where each correction came, [{ at: index, line, of }]. From there on no row has to say it again. */
export const corrected = (list) => {
  const out = [];
  for (let n = 2; n <= (catalog.grippers ?? 0); n++) {
    const at = list.findLastIndex((r) => typeof r.passed === "boolean" && grip(r) >= n) + 1;      // a run that broke off carries no number
    if (HOLDS[n]?.line && at < list.length && out.at(-1)?.at !== at) out.push({ at, line: HOLDS[n].line, of: HOLDS[n] });
  }
  return out;
};
export const old = (r) => !!older(r);
export const olds = (runs) => [...new Set(runs.map(older).filter(Boolean))];      // each once
// A brain that is trained per task and robot says for which pairs; others only for which tasks.
export const couple = (task, body) => `${task}-${body}`;
export const unable = (b, task, body) => b.pairs ? !b.pairs[couple(task, body)] : !!b.jobs && !b.jobs.includes(task);
// A big model computes for longer than the run lasts. The engine says how many seconds. In a batch its runs go one after the other.
export const thinks = (config) => Math.round((catalog.brains[config.brain]?.pace ?? 0) / 2);      // the pace is the most it may take; half of that is usual
// What a pass rate of so few runs can stand for: the range the real one lies in, 95 times out of 100 (Wilson).
export function likely(good, all) {
  const z = 1.96, p = good / all, d = 1 + z * z / all, mid = (p + z * z / (2 * all)) / d, off = z / d * Math.sqrt(p * (1 - p) / all + z * z / (4 * all * all));
  return `likely ${Math.round(100 * Math.max(0, mid - off))} to ${Math.round(100 * Math.min(1, mid + off))} percent`;
}
// A pass can hide that the arm dropped the thing, or that it nearly slid out. Clean means: at the first try, nothing dropped, hardly any slide.
const times = (n) => n === 1 ? "once" : n === 2 ? "twice" : `${n} times`;
const slipped = (r) => r.slid > (catalog.slide ?? 5);
export const clean = (r) => r.passed && (r.tries ?? 1) <= 1 && !r.drops && !slipped(r);
export const trouble = (r) => clean(r) || !r.passed ? "" : r.drops ? `It dropped the object ${times(r.drops)} before it worked.` : r.tries > 1 ? `It needed ${r.tries} tries.` : `The object slid ${Math.round(r.slid)} mm in the hand.`;
// "9 cleanly, 8 slid over 5 mm in the hand". Runs from before drops and slides were measured only know their tries.
export function neatly(runs) {
  const good = runs.filter((r) => r.passed), rest = good.filter((r) => !clean(r)), neat = good.length - rest.length;
  if (!good.length) return "";
  if (!rest.length) return `${good.length === runs.length ? "all" : `all ${neat}`} ${good.every((r) => r.slid != null) ? "cleanly at the first try" : "at the first try"}`;
  return [`${neat || "none"} cleanly`, ...roughly({ drops: rest.filter((r) => r.drops).length, tries: rest.filter((r) => !r.drops && r.tries > 1).length, slid: rest.filter((r) => !r.drops && !(r.tries > 1)).length })].join(", ");
}
export const roughly = ({ drops, tries, slid }) => [drops ? `${drops} dropped it on the way` : "", tries ? `${tries} needed another try` : "", slid ? `${slid} slid over ${catalog.slide ?? 5} mm in the hand` : ""].filter(Boolean);
// What stands beside the verdict and doesn't change it: hard pushing where the robot has no business to, and a knock that never came.
const HARD = 50, WHERE = { table: "on the table", itself: "against its own body" };      // newtons, held for a tenth of a second
const heavy = (n) => `about the weight of ${Math.round(n / 9.81)}\u00a0kg`;      // newtons say little to most people
export const pushed = (r) => Object.keys(WHERE).filter((k) => r.pressed?.[k] > HARD).map((k) => `It pressed ${WHERE[k]} with ${r.pressed[k]}\u00a0N, ${heavy(r.pressed[k])}.`);
export const unknocked = (r) => r.knocked === null;      // older runs don't say, so they have no such field
export const noKnock = (r) => unknocked(r) ? r.config.settings.knock_high ? `The knock never came, the hand did not get within ${r.config.settings.knock_high} mm.` : `The knock at ${r.config.settings.knock_at ?? fields(r.config.task).find((f) => f.key === "knock_at")?.default} s never came, the run was over at ${r.seconds} s.` : "";
// The same over many runs, in one sentence each. who: more than one robot, so say which.
export function beside(runs, who = false) {
  const n = runs.length, some = (k) => k === n ? (n === 1 ? "the only run" : `all ${n} runs`) : `${k} of ${n} runs`, late = runs.filter(unknocked).length;
  return [...Object.keys(WHERE).flatMap((k) => {
    const hard = runs.filter((r) => r.pressed?.[k] > HARD), names = [...new Set(hard.map((r) => named(r.config, "body")))];
    return hard.length ? [`In ${some(hard.length)} the robot pressed ${WHERE[k]}, with up to ${Math.max(...hard.map((r) => r.pressed[k]))}\u00a0N, ${heavy(Math.max(...hard.map((r) => r.pressed[k])))}${who ? `: ${names.join(", ")}` : ""}.`] : [];
  }), ...late ? [`In ${some(late)} the knock never came, because the run was over first. ${late === 1 ? "That one says" : "Those say"} nothing about knocks.`] : []];
}
// Twenty runs that all come out the same are the same run again, so a range of what else could happen would be made up.
const SAME = 0.25;     // readings have one decimal, so this is "up to 0.2 apart" whatever the last bit says; batches.py has the same
export function alike(runs) {
  const [first, ...rest] = runs, near = (a, b) => a === b || Math.abs((a ?? 0) - (b ?? 0)) <= SAME;
  return rest.length > 0 && rest.every((r) => r.passed === first.passed && (r.tries ?? 1) === (first.tries ?? 1) && (r.drops ?? 0) === (first.drops ?? 0) && near(r.slid, first.slid) && r.checks.length === first.checks.length && r.checks.every((c, i) => near(c.got, first.checks[i].got)));
}
export const ALIKE = "every run came out the same, wherever the object started";
export const sure = (runs) => alike(runs) ? ALIKE : likely(runs.filter((r) => r.passed).length, runs.length);
// A job file can bring rules of its own. Two runs are only the same if they were judged by the same ones.
export const rules = (own) => JSON.stringify([own?.done ?? null, own?.never ?? []]);
export const ruled = (r) => r.checks.some((c) => c.own) ? ["own rules"] : [];      // for the lists, where two runs with the same settings may end differently
// What a brain gets to know, which decides how fair a comparison is. Not "the true position": a run can have a position error set.
const TOLD = { routine: "Told nothing. It repeats the same moves.", glance: "Told where everything is once, before it starts. No real arm has that.", watch: "Told where everything is 50 times a second. No real arm has that.", camera: "Sees pictures from above. It knows each part's colour and size." };
export function sees(key) {
  const says = catalog.brains[key]?.card?.sees ?? "";
  return TOLD[key] ?? (/^positions from the simulator/.test(says) ? `Told where everything is by the simulator${/picture from/.test(says) ? ", and gets one picture" : ""}. No real arm has that.` : says && says[0].toUpperCase() + says.slice(1).replace(/\.?$/, "."));
}
export const forceOf = (config) => config.force ?? catalog.bodies[config.body]?.force?.now;
// What a brain gets to know, in a few words; nothing for the others.
const KNOWS = { routine: ["Never told where ", " is"], glance: ["Told once where ", " is, before it starts"], watch: ["Told where ", " is all the time"], camera: ["Looks from above before it reaches", ""], wristcam: ["Not told where anything is, looks with the camera on its hand", ""] };
export const knows = (brain, task) => { const [a, b] = KNOWS[brain] ?? []; return !a ? "" : !b ? a : `${a}${hasPart(task) && task !== "table" ? "the block" : brain === "routine" ? "anything" : "everything"}${b}`; };
export const word = (r) => el("span", { className: r.passed ? "good" : "bad", textContent: r.passed ? "Passed" : "Failed" });
// "At least 1 drawer" asks whether the drawer stayed open: yes or no. Not the ones that measure (1 mm, 1 N) or count (1 of several beads).
export const yesNo = (c) => c.key !== "drops" && /^at least 1 (?!mm\b|N\b|g\b|s\b|degrees|%|beads|blocks|crumbs)\S/.test(c.need ?? "") && (c.got === 0 || c.got === 1);
export const needed = (c) => yesNo(c) ? "yes" : c.need;
export const got = (c) => yesNo(c) ? c.got ? "yes" : "no" : c.key === "drops" ? (c.got ? times(c.got) : "no") : c.unit === "contacts" ? (c.got ? "still touching" : "clear") : amount(c.got, c.unit);

// Why a run failed, the way somebody watching would say it: one sentence, and the engine's whole text for behind "Details"
// (twelve lines of numbers stood between "Failed" and what would help). The engine says what one sees where it knows it; else the first check that failed, in words.
const NOT = [[/ is /, " wasn't "], [/ are /, " weren't "], [/ has /, " hadn't "], [/ have /, " hadn't "], [/ driven /, " wasn't driven "], [/ stopped /, " didn't stop "], [/ stayed /, " didn't stay "], [/ passes /, " didn't pass "], [/ (stay|stand|rest|sit|hang|point|lie|fit)s /, " didn't $1 "], [/ (stand|sit|line) /, " didn't $1 "]];
function unmet(c) {
  const hard = c.label.match(/^Never (.+)$/); if (hard) return `It ${hard[1]}.`;
  const [from, to] = NOT.find(([re]) => re.test(c.label)) ?? []; if (!from || /^(Both|All|Three|On|Still) /.test(c.label)) return `Not reached: ${c.label[0].toLowerCase()}${c.label.slice(1)}.`;
  const t = c.label.replace(from, to); return `In the end ${/^(It|Everything) /.test(t) ? "" : "the "}${t[0].toLowerCase()}${t.slice(1)}.`;
}
// Buttons to press in order: which one was pressed out of turn, and when. The check only counts the presses in the right order, so it says 0.
function outOfTurn(r) {
  const c = r.columns, rows = r.rows, w = c?.indexOf("wrong") ?? -1; if (r.config?.task !== "sequence" || w < 0 || !rows?.length) return "";
  const at = rows.findIndex((x) => x[w] > 0); if (at < 0) return "";
  // Until 1 January 2027 the third one was orange.
  const order = ["blue", "green", c.includes("red_depth") ? "red" : "orange"], deep = order.map((n) => c.indexOf(n + "_depth")), was = rows[Math.max(0, at - 1)], now = rows[at], hit = deep.map((d, i) => [now[d] - was[d], i]).sort((a, b) => b[0] - a[0])[0][1], due = order[was[c.indexOf("presses")]], t = `${now[c.indexOf("t")].toFixed(1)} s`;
  if (!due) return `It pressed ${order[hit]} once more at ${t}, after all three.`;
  return order[hit] === due ? `It pressed ${due} at ${t}, before letting go of the one before.` : `It pressed ${order[hit]}${due === "blue" ? " first" : ""}, at ${t}. ${due[0].toUpperCase()}${due.slice(1)} was next.`;
}
export function happened(r) {
  const why = r.why ?? "", at = why.search(/(?:^|(?<=[.:] ))(?:\d+|One) checks? failed:/), split = (t) => t.split(/(?<=[.]) (?=[A-Z“])/).map((x) => x.trim()).filter(Boolean);
  if (at < 0) { const all = split(why); return why.length <= 170 ? { say: why, more: "" } : { say: all[0], more: why }; }
  const before = why.slice(0, at).trim(), after = split(why.slice(at)).slice(1).filter((x) => !/^(Measured|Needed) /.test(x)), first = r.checks?.find((c) => !c.passed);
  const seen = (after[0] ?? "").replace(/^Before that, at ([\d.]+ s): (.)(.*)\.$/, (_, t, a, b) => `${a.toUpperCase()}${b} at ${t}.`);
  return { say: outOfTurn(r) || before || seen || (first ? unmet(first) : why), more: why.replace(/measured 0 [a-z]{3,}, needed at least 1 /g, "measured none, needed at least 1 ") };
}

// The robot of a run beside another run. The same arm with two hands: both hands by name, also the usual one, which the list leaves out.
export function robotBeside(c, d) {
  const a = catalog.bodies[c.body], b = catalog.bodies[d.body];
  return c.body !== d.body && a?.gripper && b?.gripper && a.arm === b.arm ? `${a.arm} with ${a.gripper}` : named(c, "body");
}

// Real products a job is built with (engine/props), by the name people say: "Adafruit 471, 30 mm arcade button", or "Scan of a real mug (YCB 025)".
// The number leads to the maker's page. p: the catalog's entry.
export function productName(p) {
  const scan = /^(YCB \d+) (.+)$/.exec(p.product ?? ""), id = scan ? scan[1] : [p.maker?.replace(/ Industries$/, ""), p.part_number].filter(Boolean).join(" ");
  const link = /^https:\/\//.test(p.page ?? "") ? el("a", { href: p.page, target: "_blank", rel: "noopener noreferrer", textContent: id }) : id;
  return scan ? [`Scan of a real ${scan[2]} (`, link, ")"] : [link, `, ${/^[A-Z][a-z]/.test(p.thing) ? p.thing[0].toLowerCase() + p.thing.slice(1) : p.thing}`];
}
// What else there is to say about it: how it differs in Jig, what nobody has measured, where its shape is from, whom to name, and the licence. Pairs of a word and a sentence.
export const productFacts = (p) => [["In Jig", p.here?.join(" ")], ["Not measured", p.guess?.join(", ")], ["Shape", p.built], ["Credit", p.credit], ["Licence", p.credit?.includes(p.licence) ? "" : p.licence]].filter(([, t]) => t).map(([k, t]) => [k, t[0].toUpperCase() + t.slice(1).replace(/\.$/, "")]);
// The products a run was made with. A run from before its job had any names none, and then none is shown.
export const madeWith = (r) => { const all = new Map(Object.values(catalog.tasks).flatMap((t) => t.products ?? []).map((p) => [p.name, p])); return (r.products ?? []).map((n) => all.get(n)).filter(Boolean); };

// A run's id starts with when it was made.
export function when(id) {
  const [, y, mo, d, h, mi, s] = id.match(/^(\d{4})(\d\d)(\d\d)-(\d\d)(\d\d)(\d\d)/);
  return new Date(Date.UTC(y, mo - 1, d, h, mi, s));
}
export function ago(date) {
  const s = Math.max(0, (Date.now() - date) / 1000);
  if (s < 60) return "just now";
  if (s < 3600) return `${Math.floor(s / 60)} min ago`;
  if (s < 86400) return `${Math.floor(s / 3600)} h ago`;
  return date.toLocaleDateString(undefined, { day: "numeric", month: "short" });
}

const DOWN = '<svg width="14" height="14" viewBox="0 0 16 16" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M8 2v8M4.8 7 8 10.2 11.2 7M2.5 13.5h11"/></svg>';
export function download(label, target, title = "") {      // target: an address, or a function to call
  const b = typeof target === "string" ? el("a", { className: "btn", href: target, download: "" }) : el("button", { type: "button", className: "btn", onclick: target });
  b.innerHTML = DOWN; b.append(label); b.title = title;
  return b;
}
export function keep(name, text, type) {
  const href = URL.createObjectURL(new Blob([text], { type })), page = type === "text/html", save = () => { const a = el("a", { href, download: name }); a.click(); };
  // A report is read right away: on a phone a file would land out of sight, so there it opens first and is saved if somebody wants it.
  if (page && matchMedia("(pointer:coarse)").matches) saved("The report is ready.", el("a", { href, target: "_blank", textContent: "Open" }), el("button", { type: "button", className: "link", textContent: "Save", onclick: save }));
  else { save(); saved(`Saved: ${name}`, ...page ? [el("a", { href, target: "_blank", textContent: "Open" })] : []); }
  setTimeout(() => URL.revokeObjectURL(href), 600000);
}
// On a phone nothing shows that a file was saved, so the page says it: for a moment, or until it is closed when there is something to do.
let note;
export function saved(text, ...more) {
  note?.remove(); const e = note = el("div", { className: "saved", role: "status" }, el("span", { textContent: text }), ...more, more.length ? el("button", { type: "button", className: "link", textContent: "×", ariaLabel: "Close", onclick: () => e.remove() }) : null);
  document.body.append(e); setTimeout(() => e.remove(), more.length ? 60000 : 3500);
}

// One row per run, with a column for every setting and measurement that appears in any of them.
// Retain the original position, even while a batch is running or after it stopped.
const missing = {
  waiting: "The batch is waiting to start.", running: "No result yet.",
  stopped: "The batch stopped before this result came back.",
  late: "The batch ran out of time.", broken: "The batch broke off.",
};
export function batchRows(b) {
  return b.runs.map((r, i) => ({
    ...r, own: r.own ?? b.config?.own, ranges: b.config?.survive, object_sources: b.object_sources,
    id: `${b.id}/${i + 1}`, link: `/batch/${b.id}/${i + 1}`, batch_state: b.state,
    why: "passed" in r ? r.why : r.error || missing[b.state] || "No result was recorded.",
  }));
}
export const NONE = "not recorded";
export function versions(r) {
  const sim = r.config.sim ?? "mujoco", made = r.made_with ?? {};
  return { simulator: sim, simulator_version: made[sim] ?? NONE, jig_version: made.jig ?? NONE };
}
function dimensions(c) {
  if (!hasPart(c.task)) return {};
  const { size, depth, height } = sizes(c);
  return { width_mm: size, depth_mm: depth, height_mm: height };
}
export function batchFile(b) {
  const runs = batchRows(b).map((r) => ({ ...r, ...versions(r), dimensions: dimensions(r.config) }));
  return { ...b, simulated: true, runs };
}
// The server replays the batch to film it. Only automatically replayable brains qualify.
export function canRecord(key) {
  if (catalog.replay_brains) return catalog.replay_brains.includes(key);
  const brain = catalog.brains[key];
  return !!brain && !brain.ask?.length && !brain.alone && brain.group !== "Language model"
    && key !== "wristcam" && !key.startsWith("trained-");
}
export function batchFiles(batches, name) {
  return [
    download("CSV", () => keep(name + ".csv", sheet(batches.flatMap(batchRows)), "text/csv"), "One row per start"),
    download("JSON", () => keep(name + ".json", JSON.stringify(batches.length === 1 ? batchFile(batches[0]) : batches.map(batchFile)), "application/json"), "Every start and result"),
  ];
}

// These come after all the older columns, and only where a row has something in them; that it is simulated and by which version always stands there. The complete settings stand in the JSON.
function detail(r) {
  const c = r.config, size = dimensions(c), v = versions(r);
  return {
    result: r.passed == null ? "No result" : r.passed ? "Passed" : "Failed",
    batch_state: r.batch_state, simulated: true,
    jig_version: v.jig_version, simulator_version: v.simulator_version,
    object_name: c.object, scan: c.scan, sensors: c.sensors?.join(","),
    motor_settings: c.motors, training: c.training,
    unused_settings: r.unused_settings?.join(","), unused_cameras: r.unused_cameras?.join(","),
    ...Object.fromEntries(Object.entries(r.object_sources ?? {}).map(([k, v]) =>
      [k + "_basis", c.settings[k] === v.value ? v.kind : "test input"])),
    part_width_mm: size.width_mm, part_depth_mm: size.depth_mm, part_height_mm: size.height_mm,
  };
}

// Some older index entries omit the software versions. Look in the saved
// recording only on download. A missing recording must not lose an index row.
export async function exportRow(row, read = api) {
  if ((row.made_with && (!row.config.object || row.object_sources))) return row;
  try {
    const saved = await read(`/api/runs/${row.id}?summary=1`);
    const extra = {};
    for (const k of ["made_with", "object_sources", "unused_settings", "unused_cameras"]) {
      if (row[k] == null && saved[k] != null) extra[k] = saved[k];
    }
    return { ...row, ...extra };
  } catch { return row; }
}

export function sheet(all) {
  const real = (r) => { const cards = madeWith(r); return cards.length ? JSON.stringify(cards.map(({ name, thing, maker, product, part_number, page, built, licence, credit }) => ({ name, thing, maker, product, part_number, page, built, licence, credit }))) : ""; }, sold = all.some((r) => real(r));      // the licence of a real product goes along, in the last column
  const details = all.map(detail), extra = [...new Set(details.flatMap(Object.keys))].filter((k) => details.some((row) => row[k] != null && row[k] !== ""));
  const settings = new Map(), checks = new Map(), head = (k, u) => u ? `${k}_${u.split(" ")[0]}` : k;
  const column = (c) => head(c.own ? `${c.part}_${c.key}` : c.key, c.unit);      // a job file's own line may read the same thing at other times
  const heading = (f, k) => f ? f.label.toLowerCase().replace(/[^a-z0-9]+/g, "_").replace(/^_|_$/g, "") : k;      // the same names as on the page
  // The size of a part is one column in words. Where it differs from row to row, the numbers come too.
  const parts = all.filter((r) => hasPart(r.config.task)), varied = new Set(PART.slice(1).filter((k) => new Set(parts.map((r) => sizes(r.config)[k])).size > 1));
  for (const r of all) {
    const list = Object.fromEntries(fields(r.config.task).map((f) => [f.key, f]));
    for (const k in r.config.settings) if (!(hasPart(r.config.task) && PART.includes(k)) || varied.has(k)) settings.set(head(heading(list[k], k), list[k]?.unit), k);
    for (const c of r.checks ?? []) if (!(c.own && c.key === "drops")) checks.set(column(c), c);      // drops have a column already
  }
  const cell = (v) => { v = String(v ?? ""); return /[",\n]/.test(v) ? `"${v.replaceAll('"', '""')}"` : v; };
  const value = (r, h, k) => { const f = fields(r.config.task).find((x) => x.key === k); return head(heading(f, k), f?.unit) !== h ? "" : varied.has(k) && hasPart(r.config.task) ? sizes(r.config)[k] : r.config.settings[k]; };
  const reading = (r, h) => r.checks?.find((c) => column(c) === h)?.got;
  const forces = Object.values(catalog.bodies).some((b) => b.force), drops = all.some((r) => r.drops != null), slides = all.some((r) => r.slid != null), causes = all.some((r) => r.cause != null), presses = all.some((r) => r.pressed), knocks = all.some((r) => r.knocked !== undefined);
  const grips = catalog.grippers != null;      // which gripper settings, as a number
  return [["run", "body", "robot_name", "brain", "brain_name", "task", "task_name", "simulator", ...grips ? ["gripper_settings"] : [], ...forces ? ["grip_force_N"] : [], "seed", ...parts.length ? ["part"] : [], ...settings.keys(), "passed", "time_s", "tries", ...slides ? ["slid_in_hand_mm"] : [], ...drops ? ["drops"] : [], ...presses ? ["pressed_on_table_N", "pressed_against_itself_N"] : [], ...knocks ? ["knock_came"] : [], ...[...checks.keys()].map((h) => settings.has(h) ? `measured_${h}` : h), ...causes ? ["cause", "brain_off_by_mm"] : [], "reason", "link", ...extra, ...sold ? ["real_products_json"] : []],
    ...all.map((r, i) => [r.id, r.config.body, named(r.config, "body"), r.config.brain, named(r.config, "brain"), r.config.task, named(r.config, "task"), r.config.sim ?? "mujoco", ...grips ? ["passed" in r ? grip(r) : ""] : [], ...forces ? [forceOf(r.config)] : [], r.config.seed, ...parts.length ? [hasPart(r.config.task) ? part(r.config).replaceAll("×", "x") : ""] : [], ...[...settings].map(([h, k]) => value(r, h, k)),
      r.passed, r.seconds, r.tries, ...slides ? [r.slid] : [], ...drops ? [r.drops] : [], ...presses ? [r.pressed?.table, r.pressed?.itself] : [], ...knocks ? [r.knocked === undefined ? "" : !unknocked(r)] : [], ...[...checks.keys()].map((h) => reading(r, h)), ...causes ? [r.cause, r.miss_mm] : [], r.why, `${location.origin}${location.pathname}#${r.link ?? r.id}`, ...extra.map((k) => details[i][k]), ...sold ? [real(r)] : []])].map((row) => row.map(cell).join(",")).join("\n") + "\n";
}
