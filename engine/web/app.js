import { $, amount, api, aside, catalog, changed, couple, download, el, eyes, fields, GONE, gone, got, hasPart, idle, ignored, known, knows, LISTS, madeWith, named, need, needed, NEEDS, noKnock, old, older, onOff, PART, part, pushed, readable, ruled, rules, sizes, thinks, trouble, unable, unused, word, happened, setTo } from "./ui.js";
import { filmButton, Player } from "./player.js";
import * as table from "./runs.js";
import * as pair from "./pair.js";
import * as batch from "./batch.js";
import * as sims from "./sims.js";
import * as versus from "./versus.js";
import * as sensors from "./sensors.js";
import { look } from "./load.js";
import { mount } from "./look.js";
import { mountJob } from "./job.js";
import * as ranges from "./vary.js";
import { picker } from "./picker.js";
import { icon } from "./icons.js";
import { info, products } from "./info.js";
import { menu, tiles } from "./menu.js";
import { ownForm } from "./own.js";
import { chart, lines } from "./chart.js";

const player = new Player($("player"));
let run = null, runs = [], seed = 0, front = player;      // front is the player that the keys steer

// ---- result ----
// The name of what stands there, two to four words from the engine (titles.py); nothing while a new job is being put together.
function called(title) { $("what").textContent = title ?? ""; $("what").hidden = !title; document.title = title ? `${title} · Jig` : "Jig"; }
function verdict(r) {
  called(r.title);
  const about = [named(r.config, "body"), named(r.config, "brain"), named(r.config, "task"), ...hasPart(r.config.task) ? [part(r.config)] : []].join(" · ");
  const sees = knows(r.config.brain, r.config.task).replace("the block", r.config.object ? "it" : "the block");      // told the position or seen it: without that, a pass reads as more than it is
  const other = changed(r.config).filter((t) => !hasPart(r.config.task) || t !== part(r.config)).filter((t) => !noKnock(r) || !/^Knocked /.test(t)).map((t, i) => i ? t[0].toLowerCase() + t.slice(1) : t).join(", ");      // the part is named already, and so is a knock that never came
  $("verdict").replaceChildren(el("div", { className: "outcome" }, el("p", { className: "verdict" }, word(r)), r.why && !r.passed ? el("p", { className: "went", textContent: happened(r).say }) : r.why ? el("p", { textContent: r.why }) : trouble(r) ? el("p", { textContent: trouble(r) }) : null, r.beside ? el("p", { textContent: r.beside }) : null, noKnock(r) ? el("p", { textContent: noKnock(r) }) : null, !r.passed ? el("div", { id: "help", hidden: true }) : null, !r.passed && happened(r).more ? el("details", { className: "went-more" }, el("summary", { textContent: "Details" }), el("p", { textContent: happened(r).more })) : null,
    el("p", { className: "dim", textContent: `${about}. ${other && `${other}. `}${sees ? `${sees}. ` : ""}${r.config.brain !== "watch" && r.passed && r.miss_mm >= 1 ? `It was ${Math.round(r.miss_mm)} mm off about where the thing is. ` : ""}${r.config.sim ? `Simulator: ${named(r.config, "sim")}. ` : ""}The job took ${r.seconds.toFixed(1)} s${r.tries > 1 ? `, ${r.tries} tries` : ""}${r.waited >= 0.05 && !r.still_moving ? `, ${r.waited.toFixed(1)} s of that waiting for everything to come to rest` : ""}.` }), ...products(madeWith(r)), r.still_moving ? el("p", { textContent: "Something was still moving when this was checked." }) : null, old(r) ? el("p", { className: "dim", textContent: `${older(r).run} It may turn out differently now.` }) : null, r.older_collisions ? el("p", { className: "dim", textContent: "The first go broke off, so Jig ran it again with MuJoCo's older contacts." }) : null, r.ghost_contact ? el("p", { textContent: "MuJoCo threw the box here. What follows says nothing about the robot." }) : r.box_as_mesh ? el("p", { className: "dim", textContent: "MuJoCo threw the box the first time. This is the second go, with the box as a mesh." }) : null, ignored(r.config) ? el("p", { className: "dim", textContent: ignored(r.config) }) : null),
    el("div", { className: "files" }, el("a", { className: "btn", href: "#/film/" + r.id, textContent: "Show big", title: "The run alone, to send to somebody" }), filmButton(player, [r], r.title ?? named(r.config, "task")), download("CSV", `/api/runs/${r.id}.csv`, "Every reading, 50 a second"), download("JSON", `/api/runs/${r.id}.json`, "The whole run")));
  const own = r.config.brain.match(/^trained-(\d{8}-\d{6}-[0-9a-f]{4})/)?.[1], line = $("verdict").querySelector(".outcome > p.dim"), [head, ...rest] = own && catalog.brains[r.config.brain] ? line.textContent.split(named(r.config, "brain")) : [];      // trained here: its name leads to its page
  if (rest.length) line.replaceChildren(head, el("a", { href: "#/training/" + own, textContent: named(r.config, "brain") }), rest.join(named(r.config, "brain")));
  $("verdict").hidden = false; mended = ""; help();
  $("checks").replaceChildren(el("table", {}, el("tr", {}, ...["Check", "Needed", "Measured", ""].map((t) => el("th", { textContent: t }))),
    ...r.checks.map((k) => el("tr", {}, el("td", {}, k.label, k.own ? el("small", { className: "dim", textContent: "From the job file" }) : null), el("td", { textContent: r.config.task === "carry" && k.key === "carried" && !k.own ? k.need + " towards the mat" : needed(k) }), el("td", { textContent: got(k) }), el("td", {}, word(k))))), catalog.tasks[r.config.task]?.hold && r.checks.some((k) => !k.own && !/^nothing|any (time|reading)/.test(k.need)) ? el("p", { className: "dim", textContent: `Measured is the worst value of the last ${catalog.tasks[r.config.task].hold} s, so a chart below can end on another number.` }) : "", r.checks.some((k) => /any reading/.test(k.need)) ? el("p", { className: "dim", textContent: "There are 50 readings a second." }) : "", ...pushed(r).map((t) => el("p", { textContent: t })), r.own?.done ? el("p", { className: "dim", textContent: "The job file says what counts as done, so the usual checks at the end are left out." }) : "");
  $("checks").hidden = false;
  // What the brain itself wanted shown: text, pictures or small tables.
  $("notes").hidden = !r.notes?.length;
  const trayTests = r.config.task === "tray" && /^learned(10|50|200)$/.test(r.config.brain);
  $("notes").replaceChildren(...(r.notes ?? []).map(([name, body]) => el("figure", {}, el("figcaption", { textContent: name }),
    trayTests && name.startsWith("Moved, knocked") ? el("p", { className: "dim", textContent: "These 50 tests share no starting positions with the 100 on the Hard list." }) : null,
    Array.isArray(body) ? el("table", {}, ...body.map((row, i) => el("tr", {}, ...row.map((cell) => el(i ? "td" : "th", { textContent: cell })))))
      : String(body).startsWith("data:image/") ? el("img", { src: body, alt: name }) : el(/\n|[{}]/.test(body) ? "pre" : "p", { textContent: body }))));      // a sentence reads as one, what a model wrote stays as it wrote it
}
function charts(r) {
  const list = lines([r]);
  $("charts").hidden = !list.length;
  $("charts").replaceChildren(...list.map((c) => chart(c, [r], (t) => player.seek(t))));
}
let sensed = null;      // what the hand's sensors measured in this run, if it carried any
player.ontime = (now) => { for (const f of $("charts").children) f.at(now); sensed?.(now); };
async function show(r) { asked3d++; await player.load(r); run = r; still = empty = false; verdict(r); charts(r); sensed = sensors.show($("sense"), r, (t) => player.seek(t)); recent(); past(); }
// Once the form says something else than the run on the left, the robot and task it says stand there instead, not run yet.
let still = false, empty = false, asked3d = 0, instead = "", soon;      // empty: there was nothing to show, so whatever is picked can stand there
function differs() { return run ? apart(run) : empty; }
// Where the page picks a robot or a task by itself, a pair that failed from all its starts comes last.
const passes = (list, pair) => list.find((x) => { const { body, task } = pair(x); const b = catalog.bodies[body]; return !b?.never?.includes(task) && !b?.none?.includes(task); }) ?? list[0];
// This robot can't do this task (any more), or has too few hands for it: the form doesn't offer it.
const cant = ({ body, task }) => !!catalog.bodies[body]?.lacks?.includes(task) || (catalog.bodies[body]?.hands ?? 1) < (catalog.tasks[task]?.hands ?? 1);
// Does the form ask for something else than this run was?
function apart(run) {
  const c = chosen(), r = run.config;
  // A run from when this brain still did this robot: the form can't say it any more, which isn't a change of mind.
  const says = unable(catalog.brains[r.brain] ?? {}, r.task, r.body) ? ["body", "task"] : ["body", "brain", "task"];
  // The same for a robot that can't do this task any more: the form took another one, and only a change from that one counts.
  const swapped = cant(r), body = swapped ? instead : r.body;
  return known(r) && (says.some((k) => c[k] !== (k === "body" ? body : r[k])) || (c.sim ?? "mujoco") !== (r.sim ?? "mujoco") || !swapped && c.force !== r.force || JSON.stringify(c.sensors ?? []) !== JSON.stringify(r.sensors ?? []) || JSON.stringify(extras(c)) !== JSON.stringify(extras(r, c)) || rules(jobBox?.own) !== rules(run.own)
    || fields(c.task).some((f) => !idle(f.key, c.settings) && !unused(c.brain, f.key) && c.settings[f.key] !== (r.settings[f.key] ?? f.default)));
}
const lastRun = () => `Last run: ${run.title ?? `${named(run.config, "body")}, ${named(run.config, "task").toLowerCase()}`}`;
// How often exactly what stands in the form was run, and how often it passed. A run of a job that has left the menu is never one of them. Nothing while ranges or rules of its own are in play.
function tried() {
  if (jobBox?.survive || jobBox?.own) return "";
  const mine = runs.filter((r) => known(r.config) && !gone(r) && !old(r) && typeof r.passed === "boolean" && !r.own && !unable(catalog.brains[r.config.brain] ?? {}, r.config.task, r.config.body) && !cant(r.config) && !apart(r)), n = mine.length;
  return n ? `With these settings: ${mine.filter((r) => r.passed).length} of ${n} passed.` : "";
}
// The Run button stays where it is on the screen while the page around it changes: somebody may be aiming at it. If the page gets
// shorter, the room below stays until somebody scrolls away from it.
let spare = 0; const room_ = (px) => { spare = px; $("run").style.paddingBottom = px ? `${px + 20}px` : ""; };
function steady(change) {
  const go = $("go"), top = go.getBoundingClientRect().top, y = scrollY, seen = !$("run").hidden && top > 0 && top < innerHeight, out = change(); if (!seen) return out;
  const to = (v) => { room_(0); const lack = Math.ceil(v + innerHeight - document.documentElement.scrollHeight); if (lack > 0) room_(lack); scrollTo({ top: v, behavior: "instant" }); };
  to(y); const off = go.getBoundingClientRect().top - top; if (Math.abs(off) > 1 && y + off >= 0) to(y + off); return out;
}
addEventListener("scroll", () => { if (spare && scrollY + innerHeight <= document.documentElement.scrollHeight - spare) room_(0); }, { passive: true });
function past() {      // until the new picture is there, or if there is none, the old one is marked
  const old = !!run && differs() && !still;
  $("run").classList.toggle("past", old); player.note.textContent = old ? lastRun() : "";
}
function preview() {
  past(); clearTimeout(soon);
  soon = setTimeout(async () => {
    if (locked || !(differs() || still)) return;      // a run is on its way and brings its own picture
    const mine = ++asked3d, quiet = () => { if (!locked) player.busy.hidden = true; };
    if (!differs()) { await show(run); return quiet(); }
    const slow = setTimeout(() => { if (mine === asked3d && !locked) { player.busy.textContent = "Loading"; player.busy.hidden = false; } }, 400);
    try {
      const s = await api("/api/scene", { ...chosen(), brain: "watch", told: undefined, sensors: undefined }).catch(() => null);
      if (mine !== asked3d) return;
      if (!s) { if (still && run) await show(run); return quiet(); }
      await player.load(s);
      if (mine !== asked3d) return;
      quiet();
    } finally { clearTimeout(slow); }
    still = true; past(); player.playing = false; called();
    steady(() => { for (const id of ["checks", "notes", "charts", "sense"]) $(id).hidden = true; });
    if (lostWith === JSON.stringify(chosen())) return;      // a picture that comes late doesn't take away the words about what went wrong
    $("verdict").replaceChildren(el("div", {}, el("p", { className: "verdict", textContent: "Not run yet" }), mended ? el("p", { className: "mended" }, mended, " ", el("button", { type: "button", className: "main", textContent: "Run", onclick: () => $("form").requestSubmit() })) : null, run ? el("p", { className: "dim" }, `${lastRun()}, ${run.passed ? "passed" : "failed"}. `, el("button", { type: "button", className: "link", textContent: "Go back to it", onclick: back })) : brought ? el("p", { className: "dim", textContent: "With the part this brain was trained on." }) : restored ? el("p", { className: "dim" }, "The form is as you left it. ", el("button", { type: "button", className: "link", textContent: "Start fresh", onclick: startOver })) : null));
  }, 250);
}
const back = () => busy("Loading", () => open(run.id));
// The run this browser looked at last, for the next time the page is opened without an address.
const LAST = "jig-last-run";
const remember = (id) => { try { localStorage.setItem(LAST, id); } catch {} };
// The simulator somebody made the standard on the Simulators page; MuJoCo if nobody did.
const standard = () => { let k; try { k = localStorage.getItem("jig-sim"); } catch {} return catalog.sims?.[k] ? k : "mujoco"; };
function latest() {
  let mine; try { mine = localStorage.getItem(LAST); } catch {}
  const usual = standard(), here = (r) => known(r.config) && (r.config.sim ?? "mujoco") === usual;      // never a robot that has left the page, and in the simulator the form starts with
  return (runs.find((r) => r.id === mine && here(r)) ?? runs.find((r) => r.passed && here(r)) ?? runs.find((r) => r.passed && known(r.config)))?.id;
}

// ---- form ----
const ORDER = ["Robot model", "Small network", "Language model", "Your own", "Scripts"];      // anything else comes after these
function fill(id, items) {      // in groups, if the engine names them
  const groups = new Map(ORDER.filter((g) => Object.values(items).some((v) => v.group === g)).map((g) => [g, []]));
  for (const [k, v] of Object.entries(items)) groups.set(v.group ?? "", [...(groups.get(v.group ?? "") ?? []), el("option", { value: k, textContent: v.name })]);
  $(id).replaceChildren(...[...groups].flatMap(([label, options]) => label && groups.size > 1 ? [el("optgroup", { label }, ...options)] : options));
}
const CARD = { size: "Size", sees: "Sees", trained_on: "Trained on", recordings: "Recordings", baselines: "Baselines on the same starts", without_pictures: "Without pictures", misses: "Misses", speed: "Speed", licence: "Licence" };
const kinds = Object.keys(LISTS).filter((k) => catalog[LISTS[k]]);
let showTask = () => {};
// What the page says about a brain. One that is trained per task and robot has its own facts for each pair.
const brain = (key, task = $("task").value, body = $("body").value) => { const b = catalog.brains[key]; return b && { ...b, ...b.pairs?.[couple(task, body)] }; };
const small = (t) => t[0].toLowerCase() + t.slice(1), first = (t) => t[0].toUpperCase() + t.slice(1);
// What stands on the page about a choice is short: a warning, a score. The rest is behind the "i" beside it.
function about() {
  document.querySelectorAll("#settings .names").forEach((n) => n.sync()); { const none = fails(catalog.bodies[$("body").value], $("task").value); $("never").hidden = !none; $("never").textContent = `${none}.`; } showTask();
  const score = brain($("brain").value)?.card?.score, [, passed, starts] = score?.match(/^(\d+ of \d+) (.+)$/) ?? [, score, ""];
  $("score").hidden = !score; $("score").title = starts ? `Passed ${passed}, from ${starts}` : ""; $("score").replaceChildren(el("b", { textContent: passed ?? "" }), " passed", starts ? el("span", { className: "dim", textContent: " from new starts" }) : "");
}
function aboutBrain() {
  const b = brain($("brain").value), { score, use, misses, ...facts } = b?.card ?? {}, card = Object.entries({ misses, ...facts }).filter(([, v]) => v);      // where it fails comes first: at the end of the card nobody saw it without scrolling
  // Measured on 28 December 2026: with the light, colours and cameras varied it passed 67 of 150 on the tray and 71 of 150 on stacking, each start with its own look.
  return [el("p", { textContent: b.about + ($("brain").value === "camera" ? " Change the light or move the camera and it fails about half the time." : "") }), ...use ? [el("p", { textContent: use })] : [],
    ...card.length ? [el("dl", {}, ...card.flatMap(([k, v]) => [el("dt", { textContent: CARD[k] ?? k }), el("dd", { textContent: v })]))] : []];
}
// Some brains ask for something of their own, such as the address of your own brain.
function ask(values = {}) {
  const { ask: list = [], help } = catalog.brains[$("brain").value];
  $("told").replaceChildren(...list.map(([key, label, start]) =>      // an address stays empty: a filled-in one would run somebody else's brain
    el("label", {}, label, el("input", { type: "text", name: key, value: values[key] ?? (key === "address" ? "" : start), placeholder: key === "address" ? "http://127.0.0.1:8000/act" : "", maxLength: 300 }))),
  ...help ? [el("p", { className: "dim" }, el("a", { href: help, target: "_blank", textContent: "How to connect your own" }))] : []);
}
const told = () => { const all = [...$("told").querySelectorAll("input")]; return all.length ? { told: Object.fromEntries(all.map((i) => [i.name, i.value])) } : {}; };
// Values with a name, as small buttons under a slider: "Apple" for 182 g. They come with the catalog (engine/presets.json): { name, value or
// values, about }. What the chosen robot can't take isn't offered. use(entry) puts it in, same(entry) says whether it is what stands there.
function names(list, use, same) {
  if (!list.length) return null;
  const all = list.map((x) => el("button", { type: "button", textContent: x.name, onclick: () => { use(x); sync(); } })), box = el("div", { className: "names" }, ...all);
  function sync() { list.forEach((x, i) => { all[i].hidden = !!x.not_for?.includes($("body").value); all[i].setAttribute("aria-pressed", same(x)); }); }
  box.sync = sync; sync(); return box;
}
const whole = (list) => (Array.isArray(list) ? list : []).filter((x) => x?.name && (x.values || typeof x.value === "number"));      // a list in another shape must not stop the page
const namedFor = (task, key) => whole(catalog.named?.[task]?.[key]);
// Only figures somebody looked up. That we chose a value, or that a quarter turn is 90 degrees, helps nobody.
const sources = (list, unit = "") => { const said = list.filter((x) => x.about && !x.ours && !/^our choice|by definition\.?$/i.test(x.about)); return said.length ? [el("dl", {}, ...said.flatMap((x) => [el("dt", { textContent: x.name }), el("dd", { textContent: `${x.values ? "" : `${amount(x.value, unit)}. `}${first(x.about)}`.replace(/\.?$/, ".") })]))] : []; };
// One setting: its name, a number with its unit, the sign for a range, the slider and the values with a name.
function setting(f, value, { label = f.label, more = [], named = [], known = "" } = {}) {      // known: a source that is said already
  const make = (type) => el("input", { type, min: f.low, max: f.high, step: type === "number" ? "any" : f.step, value, ariaLabel: f.label });      // the slider moves in steps, a typed number can be anything in range
  const slide = make("range"), num = make("number"), unit = el("span", { className: "unit", textContent: f.unit });
  if (f.key) num.name = f.key;
  const put = (v) => { num.value = slide.value = v; num.dispatchEvent(new Event("input", { bubbles: true })); }, chips = names(named, (x) => { const was = +num.value; put(x.value); offer(was); }, (x) => +num.value === x.value);
  // A finger that slips onto one of these overwrites a number somebody typed: for a while it can be had back.
  const undo = el("button", { type: "button", className: "link", hidden: true }); let fades;
  function offer(was) { if (was === +num.value || was === f.default || named.some((x) => x.value === was)) return; clearTimeout(fades); undo.textContent = `Back to ${amount(was, f.unit)}`; undo.onclick = () => { put(was); undo.hidden = true; }; undo.hidden = false; fades = setTimeout(() => { undo.hidden = true; }, 12000); }
  chips?.append(undo);
  slide.oninput = () => { num.value = slide.value; chips?.sync(); }; num.oninput = () => { slide.value = num.value; chips?.sync(); };
  const v = f.key ? ranges.vary(f, num, { hide: [num, slide, unit, ...chips ? [chips] : []] }) : null, words = [...more, ...sources(named.filter((x) => x.about !== known), f.unit)];
  const e = el("div", { className: "set" }, el("span", { className: "what" }, label, words.length ? info(small(label), () => words) : null, f.key ? el("span", { className: "basis" }) : null), num, unit, v?.link ?? el("span"), slide, chips, v?.box);
  if (f.key) { e.dataset.key = f.key; e.querySelector(".basis").dataset.basis = f.key; } return e;
}
// The part: a box or a cylinder, and its sizes side by side. An empty field is as big as the first one.
function shape(task, values) {
  const f = Object.fromEntries(task.own.map((x) => [x.key, x])), now = (k) => values[k] ?? f[k].default, kind = el("input", { type: "hidden", name: "shape", value: now("shape") });
  const field = (k) => {
    const name = el("span"), i = el("input", { type: "number", name: k, min: k === "size" ? f[k].low : 1, max: f[k].high, step: "any", value: k === "size" ? now(k) : now(k) || "" });
    if (k !== "size") i.onchange = () => { if (!+i.value) i.value = ""; };
    const v = ranges.vary({ ...f[k], low: k === "size" ? f[k].low : 1 }, i, { base: () => k === "size" ? f[k].default : +wide.querySelector("input[name]").value, say: k === "size" ? "Width" : first(k), unit: "" });
    return Object.assign(el("div", { className: "side" }, el("div", { className: "what" }, name, v.link), i, v.box), { say: (word, like) => { name.textContent = word; i.ariaLabel = `${word}, mm`; i.placeholder = k === "size" ? "" : like; } });
  };
  const wide = field("size"), deep = field("depth"), high = field("height"), both = ["Box", "Cylinder"].map((name, v) => el("button", { type: "button", role: "radio", textContent: name, onclick: () => { kind.value = v; if (v && jobBox?.survive?.depth) jobBox.vary("depth", null); draw(); kind.dispatchEvent(new Event("input", { bubbles: true })); } }));
  function draw() {
    const round = +kind.value === 1; both.forEach((b, v) => b.setAttribute("aria-checked", v === +kind.value)); deep.hidden = round;
    wide.say(round ? "Diameter" : "Width"); deep.say("Depth", "as wide"); high.say("Height", "as wide");
  }
  const box = el("div", { className: "part" }), at = (k) => ({ shape: kind, size: wide.querySelector("input[name]"), depth: deep.querySelector("input[name]"), height: high.querySelector("input[name]") })[k];
  // A whole thing sets its sizes at once, and its weight and friction where they are known.
  box.put = (values) => {
    for (const [k, v] of Object.entries({ shape: 0, depth: 0, height: 0, ...values })) { const e = at(k); if (e) e.value = k === "shape" ? v : v || ""; }
    draw(); for (const [k, v] of Object.entries(values)) if (!at(k)) { const e = $("settings").querySelector(`input[name="${k}"]`); if (e) { e.value = v; e.dispatchEvent(new Event("input", { bubbles: true })); } }
    kind.dispatchEvent(new Event("input", { bubbles: true }));
  };
  box.append(el("div", { className: "seg", role: "radiogroup", ariaLabel: "Shape" }, ...both), kind, el("div", { className: "three" }, wide, deep, high, el("span", { className: "unit", textContent: "mm" })), Object.assign(el("p", { className: "basis" }))); box.lastChild.dataset.basis = "size"; draw();
  return box;
}
// Things to choose as a whole, from the catalog (engine/presets.py): { name, values, about } and, where somebody looked them up, basis (measured,
// published or guessed, by value), range, sources and why_not. Which one is chosen isn't kept anywhere: it is the one whose numbers stand there.
// The ones people saved themselves come first, in the same shape, with yours: true.
let mine = await api("/api/objects").catch(() => ({})), picked = "", plain = false;      // plain: a scan's numbers, but as a box. picked: which of two with the same numbers
const things = (task = $("task").value) => [...whole(mine.named?.[task]), ...namedFor(task, "part")];
function thing(task = $("task").value, now = held()) {
  const full = (v) => v.shape ? { ...v, depth: 0, height: v.height || v.size } : { shape: 0, ...v, depth: v.depth || v.size, height: v.height || v.size }, here = full(now);
  const same = hasPart(task) ? things(task).filter((x) => (!x.why_not || x.scan) && !(plain && x.scan) && Object.entries(full(x.values)).every(([k, v]) => here[k] === undefined || here[k] === v)) : [];
  return same.find((x) => x.name === picked) ?? same[0] ?? null;
}
// "Sizes measured", or which is which where they differ: "Width and depth measured, height guessed".
const sized = (basis, round) => { const by = new Map(); for (const k of ["size", "depth", "height"]) if (basis[k]) by.set(basis[k], [...by.get(basis[k]) ?? [], k]); const called = (k) => k !== "size" ? k : round ? "diameter" : "width"; return by.size === 1 ? `Sizes ${[...by.keys()][0]}` : first([...by].map(([w, l]) => `${l.map(called).join(" and ")} ${w}`).join(", ") || " ").trim(); };
const fits = (x) => x.why_not || (x.not_for?.includes($("body").value) ? "Doesn't fit this hand." : "");
const ADD = "\n", ownObject = ownForm((now) => { mine = now; objects.changed?.(now.thing); });      // no name has a line break
function objects(box) {
  let list = things(), told = ""; if (!list.length) return [];
  const select = el("select", { id: "thing" }), group = (label, l) => l.length ? [el("optgroup", { label }, ...l.map((x) => el("option", { value: x.name, textContent: x.name })))] : [];
  function fill() {
    list = things(); const basis = list.filter((x) => x.basis && !x.yours).sort((a, b) => !!fits(a) - !!fits(b)), yours = list.filter((x) => x.yours);
    select.replaceChildren(el("option", { value: "", textContent: "My own numbers" }), el("option", { value: ADD, textContent: mine.things?.length ? "Add or delete your own" : "Add your own object" }), ...group("Yours", yours), ...group("Weight and friction too", basis), ...group("Sizes only", list.filter((x) => !x.basis)));
  }
  fill();
  const find = (o) => list.find((x) => x.name === o.value), say = el("p", { className: "dim", id: "thing-say" }), row = el("div", { className: "field" }, select), i = info("where these numbers come from", () => { const t = thing(); return !t ? null : t.sources ? el("dl", {}, ...Object.entries(t.sources).flatMap(([k, v]) => [el("dt", { textContent: (k === "size" ? t.values.shape ? "Diameter" : "Width" : k === "grip" ? "Friction" : k === "mass" ? "Weight" : first(k)) }), el("dd", { textContent: t.yours ? first(t.basis[k]) + (v ? `: ${v}` : "") : v })])) : el("p", { textContent: t.about }); });
  const take = (x) => { picked = x.name; plain = false; box.put(x.values); };
  select.onchange = (e) => { e.stopPropagation(); told = ""; const x = find(select), add = select.value === ADD; if (x) take(x); else if (!add && scanned()) { plain = true; extra = { ...extra, scan: undefined }; check(); keepDraft(); } sync(); if (add) ownObject(held(), mine.things ?? []); };
  objects.changed = (now) => { fill(); const x = now && list.find((o) => o.name === now.name); told = !now ? "" : x && fits(x) ? `${now.name} is saved. ${fits(x)}` : ""; if (x && !fits(x)) take(x); sync(); };
  select.oninput = (e) => e.stopPropagation();
  objects.add = () => ownObject(held(), mine.things ?? []);      // #/new?add=object, from the page with the guides
  function sync() {
    for (const o of select.options) { const x = find(o); o.disabled = !!x && !!fits(x); }
    const t = thing(); select.value = t?.name ?? ""; i.hidden = !t || !t.sources && !t.about;
    // A scan that came with a run and isn't among the saved things still says what it is.
    const scan = !!scanned(), SCAN = "a scan"; let o = [...select.options].find((x) => x.value === SCAN); if (scan && !t) { if (!o) select.append(o = el("option", { value: SCAN, textContent: "A scanned shape" })); select.value = SCAN; } else o?.remove();
    if (box.isConnected) presets($("preset").value);      // which situations fit depends on whether an object is chosen
    box.classList.toggle("scanned", scan); for (const e of box.querySelectorAll("input[type=number]")) e.readOnly = scan;
    const off = $("settings").querySelector("[data-key=offset]"); if (off) { off.hidden = scan; if (scan) { off.querySelector("input[name]").value = 0; if (jobBox?.survive?.offset) jobBox.vary("offset", null); } }      // its sizes are the scan's own
    const known = Object.entries(t?.range ?? {}).filter(([k, [low, high]]) => high > low && fields($("task").value).some((f) => f.key === k) && !(k === "depth" && t.values.shape)), on = known.length && known.every(([k, v]) => JSON.stringify(jobBox?.survive?.[k]) === JSON.stringify(v));
    say.hidden = !told && (!t?.basis || t.yours && !known.length); say.replaceChildren(told ? told + " " : "", ...t?.basis ? [t.yours || Object.values(t.basis).includes("measured") ? "" : "Not measured by us. ", ...known.length ? [el("button", { type: "button", className: "link", textContent: on ? "Back to one value each" : "Run across what is known", title: known.map(([k, [low, high]]) => { const f = fields($("task").value).find((x) => x.key === k); return `${f.label} ${low} to ${amount(high, f.unit)}`; }).join(", "), onclick: () => { for (const [k, v] of known) jobBox.vary(k, on ? null : v); } })] : []] : []);
    for (const e of $("settings").querySelectorAll("[data-basis]")) { const k = e.dataset.basis, b = t?.basis; e.textContent = !b ? "" : k !== "size" ? b[k] ?? "" : sized(b, t.values.shape); }
  }
  menu(select, { label: "Object", over: "What it is", width: 340, row: (o) => { const x = find(o); return x ? { name: x.name, note: fits(x) || (x.basis ? x.about.split(". ")[0] : "") } : { name: o.textContent }; } });
  row.append(i); objects.sync = sync; return [row, say];
}
// What the common settings mean, and a shorter name for the narrow column. The full names stay in the files and lists.
const COMMON = {
  shift: ["Moved aside", "A brain that doesn't look still reaches for the usual spot."],
  knock: ["Knocked", "A push while the arm is on its way. A brain that looks only once misses it if it comes after that look."],
  knock_at: ["Time of the knock"],
  knock_push: ["Knocked by a push", "A force on the part for 0.2 s, so a part in the hand stays there. Off: the part is moved aside, through a finger if one is in the way."],
  knock_high: ["Or at a height above it", "The knock comes when the hand is this far above the part, the same moment for a quick brain and a slow one. 0: by the time above."],
  mass: ["Weight"], grip: ["Friction"],      // the heading says of what
  look: ["Changing light and colours", "Only matters to brains that work from camera pictures. The others don't notice."],
  blur: ["Position error, steady", "The place it is told is off by this much, the same at every look. Looking again doesn't help."],
  shake: ["Position error, jumping", "Every look is off by a new amount, left or right and forwards or back, usually about this much, sometimes more. Looking again can help."],
};
const inForm = (f) => ["mass", "grip"].includes(f.key) ? f.label : COMMON[f.key]?.[0] ?? f.label;      // a setting by the name it has in the form; "Weight" alone needs its heading
function settings(values = {}) {
  ranges.clear();
  const key = $("task").value, task = catalog.tasks[key], whole = hasPart(key), was = $("settings").querySelector("details"), rest = $("settings").querySelector("details.rest"), now = (f) => values[f.key] ?? f.default;
  const row = (f) => {
    const [label, words] = COMMON[f.key] ?? [f.label], more = words ? [el("p", { textContent: words })] : f.key === "offset" ? [el("p", { textContent: "Measured along the longer side." })] : f.note ? [el("p", { textContent: f.note })] : [];
    if (onOff(f)) { const e = el("div", { className: "set flip" }, el("label", { className: "what", htmlFor: `on-${f.key}`, textContent: label }), more.length ? info(small(label), () => more) : null, el("input", { type: "checkbox", id: `on-${f.key}`, name: f.key, checked: !!now(f), role: "switch" })); e.dataset.key = f.key; return e; }
    if (f.choice) {      // one of several ways: their names, not their numbers
      const num = el("input", { type: "hidden", name: f.key, value: now(f) }), ways = names(f.choice.map((name, value) => ({ name, value })), (x) => { num.value = x.value; num.dispatchEvent(new Event("input", { bubbles: true })); }, (x) => +num.value === x.value);
      num.oninput = () => ways.sync(); const e = el("div", { className: "set" }, el("span", { className: "what" }, label, more.length ? info(small(label), () => more) : null), ways, num); e.dataset.key = f.key; return e;
    }
    return setting(f, now(f), { label, more, named: namedFor(key, f.key) });
  };
  const own = task.own.filter((f) => !whole || !PART.includes(f.key)), moved = task.common.some((f) => now(f) !== f.default);
  $("settings").replaceChildren(el("section", { className: "group" }, el("h2", { textContent: whole ? $("task").value === "stack" ? "Both blocks" : "Object" : "Details" }), ...whole ? (() => { const box = shape(task, values); return [...objects(box), box]; })() : [], ...own.filter((f) => !f.more).map(row)),
    el("details", { className: "group", open: was ? was.open || moved : moved }, el("summary", {}, el("h2", { textContent: "Disturbances" }), el("span", { className: "dim", id: "now-off" })), ...task.common.map(row)),
    ...own.some((f) => f.more) ? [el("details", { className: "group rest", open: !!rest?.open || own.some((f) => f.more && now(f) !== f.default) }, el("summary", {}, el("h2", { textContent: "More settings" })), ...own.filter((f) => f.more).map(row))] : []);
  $("eye").replaceChildren(askew());      // whose camera it is stands above, so its place stands there too
  hush(); about(); objects.sync?.();
}
// With the group closed, its heading says what is going on in there.
function brief() {
  const s = settled(), c = catalog.tasks[$("task").value].common, say = { shift: (v) => v ? `${v > 0 ? "+" : ""}${v} mm aside` : "", knock: (v) => v ? "knocked" : "", look: (v) => v ? "changing light" : "", blur: (v) => v ? "position error" : "", shake: (v) => v ? "position error" : "" };
  $("now-off").textContent = [...new Set(c.map((f) => jobBox?.survive?.[f.key] ? `${small(COMMON[f.key]?.[0] ?? f.label)} varies` : say[f.key]?.(s[f.key]) ?? "").filter(Boolean))].join(", ") || "none";
}
// The time of the knock only matters when there is one.
function hush() {
  const s = held(), b = $("brain").value;
  for (const f of catalog.tasks[$("task").value].common) { const e = $("settings").querySelector(`[data-key=${f.key}]`), out = unused(b, f.key); if (!e) continue; e.hidden = out || idle(f.key, s); if (out && jobBox?.survive?.[f.key]) jobBox.vary(f.key, null); }
  if (!eyes(b).length) for (const k of Object.keys(jobBox?.survive ?? {})) if (k.startsWith("misplaced.")) jobBox.vary(k, null);
  aside3d(); brief(); if (hasPart($("task").value)) objects.sync?.();
}
// How far the camera of a brain that looks for itself sits from where the brain takes it to be. The engine wants three numbers in the camera's own picture: right, up, back.
const WAYS = [["to the right", 0, 1], ["to the left", 0, -1], ["towards the top of its picture", 1, 1], ["towards the bottom of its picture", 1, -1], ["too high", 2, 1], ["too low", 2, -1]];
const AXES = ["right", "up", "back"];
function aside3d() {
  const box = $("eye").firstChild, cam = eyes($("brain").value)[0]; if (!box) return; box.hidden = !cam; if (!cam || box.contains(document.activeElement)) return;
  const v = extra.misplaced?.[cam] ?? [0, 0, 0], k = v.findIndex(Boolean), many = v.filter(Boolean).length > 1, num = box.querySelector("input"), way = box.querySelector("select");
  const wide = Object.keys(jobBox?.survive ?? {}).find((x) => x.startsWith(`misplaced.${cam}.`)), a = AXES.indexOf(wide?.split(".")[2]);
  num.value = a >= 0 ? v[a] : k < 0 ? 0 : +Math.hypot(...v).toFixed(1); num.disabled = many; if (a >= 0) way.value = 2 * a; else if (k >= 0) way.value = WAYS.findIndex(([, b, d]) => b === k && d === Math.sign(v[k])); ranges.sync();
}
function askew() {
  const num = el("input", { type: "number", min: 0, max: 100, step: "any", value: 0, ariaLabel: "Camera out of place, mm" }), way = el("select", { ariaLabel: "Which way" }, ...WAYS.map(([textContent], value) => el("option", { value, textContent })));
  const put = () => { const cam = eyes($("brain").value)[0], [, a, d] = WAYS[way.value], v = [0, 0, 0]; v[a] = d * Math.min(100, Math.max(-100, +num.value || 0)); const { [cam]: _, ...rest } = extra.misplaced ?? {}, all = v[a] ? { ...rest, [cam]: v } : rest; extra = { ...extra, misplaced: Object.keys(all).length ? all : undefined }; also(); brief(); };
  // As a range it goes along one direction, from minus to plus; "to the left" is then the minus side of "to the right".
  const f = { label: "Camera out of place", low: -100, high: 100, step: 1, default: 0, unit: "mm", get key() { return `misplaced.${eyes($("brain").value)[0] ?? "top"}.${AXES[WAYS[way.value][1]]}`; } }, unit = el("span", { className: "unit", textContent: "mm" }), v = ranges.vary(f, num, { hide: [num, unit] });
  let last = f.key; const click = v.link.onclick; v.link.onclick = () => { if (!jobBox?.survive?.[f.key] && +way.value % 2) { way.value--; num.value = -num.value; } last = f.key; if (!jobBox?.survive?.[last] && !+num.value) { jobBox.vary(last, [0, 20]); num.dispatchEvent(new Event("input", { bubbles: true })); } else click(); };
  way.onchange = () => { const s = jobBox?.survive?.[last]; if (s) { if (+way.value % 2) way.value--; if (f.key !== last) { jobBox.vary(last, null); jobBox.vary(f.key, s); } } last = f.key; put(); };
  num.oninput = put; num.onchange = () => { num.value = Math.min(100, Math.max(jobBox?.survive?.[f.key] ? -100 : 0, +num.value || 0)); put(); };
  const e = el("div", { className: "set askew", hidden: true }, el("span", { className: "what" }, "Camera out of place", info("camera out of place", () => el("p", { textContent: "The camera sits this far from where the brain takes it to be, like a mount that was measured wrong. It still points the same way. The brain isn't told." }))), num, unit, v.link, way, v.box);
  menu(way, { label: "Which way" }); return e;
}
// What goes with a run: a setting that means nothing now goes back to its start, so two runs that are the same also look the same.
function settled() { const s = held(); for (const f of fields($("task").value)) if (idle(f.key, s) || unused($("brain").value, f.key)) s[f.key] = f.default; return s; }
const held = () => Object.fromEntries([...$("settings").querySelectorAll("input[name]")].map((i) => [i.name, i.type === "checkbox" ? +i.checked : +i.value]));
// A situation is something that happens to the part, and then the part in the form stays. The ones that bring a part of their own stand apart and say which.
const ITSELF = [...PART, "mass", "grip", "offset"], brings = (p, task = $("task").value) => hasPart(task) && ITSELF.some((k) => k in p.settings);
function presets(now = 0) {
  const all = catalog.tasks[$("task").value].presets.map((p, i) => [p, el("option", { value: i, textContent: p.name })]), [other, stays] = [true, false].map((x) => all.filter(([p]) => brings(p) === x).map(([, o]) => o));
  // Somebody who chose an object keeps it: a situation that would swap it for our box isn't offered then, unless it is the one that stands there.
  const kept = hasPart($("task").value) && $("settings").childElementCount && (thing() || scanned()) && !other.some((o) => o.value === String(now)), swaps = kept ? [] : other;
  $("preset").replaceChildren(...swaps.length ? [el("optgroup", { label: "The part stays" }, ...stays), el("optgroup", { label: "With another part" }, ...swaps)] : stays, el("option", { value: "", textContent: "My own settings" }));
  $("preset").value = now;
}
let carries = { read: () => [], put() {}, sync() {}, need() {} };      // what the hand carries: sensors.js
// A scanned shape goes along with its object. One that came with a run and isn't among the saved ones stays as long as its sizes do.
function scanned() {
  const t = thing(); if (t || !extra.scan) return t?.scan;
  const now = held(), of = extra.scanSizes; return of && PART.every((k) => (now[k] || 0) === (of[k] || 0)) ? extra.scan : undefined;
}
const chosen = () => ({ ...squeeze(), ...(carries.read().length ? { sensors: carries.read() } : {}), ...(thing()?.basis ? { object: thing().name } : {}), ...extras({ ...extra, body: $("body").value, brain: $("brain").value, task: $("task").value }, extra), scan: scanned(), body: $("body").value, brain: $("brain").value, task: $("task").value, seed, ...told(), ...(catalog.sims && $("sim").value !== "mujoco" ? { sim: $("sim").value } : {}),
  settings: settled() });
const everything = (c) => Object.fromEntries(fields(c.task).map((f) => [f.key, c.settings[f.key] ?? f.default]));
const absent = (text) => { $("absent").textContent = text; $("absent").hidden = !text; };
let filling = false;      // the page fills the form, not a person: nothing to remember
function choose(c) { const was = filling; filling = true; try { put(c); } finally { filling = was; } }
function put(c) {
  // A run from another computer, or an old one: what isn't here can't stand in the form, and the form says so.
  const own = catalog.brains[c.brain], without = !own || unable(own, c.task, c.body), lost = !catalog.tasks[c.task] || !catalog.bodies[c.body];
  absent(lost ? "This run's robot or task isn't here any more. The form is for a new job." : without ? `This run's brain, ${own?.name ?? first(c.brain).replaceAll("_", " ")}, ${own ? "can't do this here right now" : "isn't on this computer"}. To run it again, pick another one.` : "");
  if (lost) return;
  if (without) c = { ...c, brain: "watch", training: undefined, told: undefined };
  seed = c.seed ?? 0;
  picked = c.object ?? ""; plain = !c.scan; for (const k of ["body", "brain", "task"]) $(k).value = c[k];
  if (catalog.sims) $("sim").value = c.sim ?? "mujoco";
  hold(c.force); carries.put(c.sensors); extra = { ...extras(c), scanSizes: c.scan ? c.settings : undefined, body: c.body, brain: c.brain, task: c.task }; also();
  const list = fields(c.task), full = (s) => JSON.stringify(list.map((f) => s[f.key] ?? f.default));
  const same = catalog.tasks[c.task].presets.findIndex((p) => full(p.settings) === full(c.settings));
  presets(same < 0 ? "" : same); settings(c.settings); ask(c.told); check();
}

let locked = false, going = false, jobBox;      // going: a single run is on its way
const lock = (on = locked) => { locked = on; const s = thinks({ brain: $("brain").value }); for (const k of ["go", "many", "compare"]) $(k).disabled = on; const wide = jobBox?.survive && jobBox.over, far = Math.max(20, Math.abs(chosen().settings.shift ?? 0));
  // With ranges the twenty are what somebody came for, so that button is the green one.
  $("go").className = wide ? "" : "main"; $("many").className = wide ? "main" : ""; $("go").textContent = on && going ? "Running" : wide ? "Run once" : "Run";
  const { setups, brains, starts, total } = comparison();
  $("comparison").textContent = `${setups} ${setups === 1 ? "robot" : "robots"} × ${brains} ${brains === 1 ? "brain" : "brains"} × ${starts} starts`;
  const button = $("compare");
  if (button.dataset.sure !== String(total)) {
    delete button.dataset.sure;
    button.textContent = `Compare (${total} runs)`;
  }
  const mine = jobBox?.own; const sim = $("sim").value !== "mujoco" ? $("sim").selectedOptions[0]?.textContent : ""; const still = wide && !jobBox.survive.shift; const line = [sim ? `Runs in ${sim}.` : "", mine ? (mine.done ? "The job file says what counts as done." : "The job file's own rules count too.") : "", wide ? `20 variations: ${wide}.${still ? " All start from the same place. " : ""}` : "", !s ? "" : `20 variations take ${Math.round(20 * s / 60)} to ${Math.round(30 * s / 60)} minutes with this model.`].filter(Boolean).join(" "), at = line.indexOf("same place. ") + 12;
  moves = wide ? "Each of the 20 runs takes its values from the ranges you set." : `They move the object up to ${far} mm to either side. So does the comparison.`;
  if (line === lined) return; lined = line;      // left alone while it says the same, or a click on it would hit nothing
  $("single").replaceChildren(...still ? [line.slice(0, at), el("button", { type: "button", className: "link", textContent: "Vary the place too", onclick: elsewhere }), " " + line.slice(at).trim()] : [line]); $("single").hidden = !line; };
let lined, moves = "";
$("many-i").append(info("the 20 variations", () => [el("p", { textContent: moves }), jobBox?.survive ? null : el("p", {}, icon("vary", 13), " beside a number varies that one instead.")].filter(Boolean)));
// Count the same setups, brains and starts as /api/batch and ranges.draw.
function comparison() {
  const task = $("task").value, t = catalog.tasks[task], only = catalog.sims?.[$("sim").value]?.arms, n = Object.keys(jobBox?.survive ?? {}).length;
  const setups = Object.entries(catalog.bodies).filter(([k, b]) => (!only || only.includes(k)) && (b.hands ?? 1) >= (t.hands ?? 1) && !b.lacks?.includes(task)).length;
  const brains = Object.values(catalog.brains).filter((b) => b.sweep && (!b.jobs || b.jobs.includes(task))).length;
  const count = Math.max(3, Math.min(6, Math.floor(100 / (setups * brains))));
  const starts = n ? Math.min(count, 2 ** n + 1) : count;      // range ends, then the middle
  return { setups, brains, starts, total: setups * brains * starts };
}
// As far to either side as "Run 20 variations" moves it when nothing else is varied.
function elsewhere() {
  const f = fields($("task").value).find((x) => x.key === "shift"), far = Math.max(20, Math.abs(chosen().settings.shift));
  jobBox.vary("shift", [Math.max(f.low, -far), Math.min(f.high, far)]);
  const more = $("settings").querySelector("details"); if (more) more.open = true;      // that's where it stands now
}
async function busy(text, work, about = 0) {      // about: how long it usually takes, if it is long
  const began = Date.now(), tell = () => { const s = Math.floor((Date.now() - began) / 1000); player.busy.textContent = text + (about > s ? (s ? `, ${s} of about ${about} s` : `, about ${about} s`) : s ? `, ${s} s` : ""); };
  $("error").textContent = ""; tell(); player.busy.hidden = false; lock(true);
  const clock = setInterval(tell, 1000); setTimeout(look, 300);
  try { await work(); } catch (e) { $("error").textContent = e.message; } finally { clearInterval(clock); player.busy.hidden = true; lock(false); look(); }
}
function nothing(why, title = "No result", hash = "") {      // the run broke: don't leave the one before it standing there as if it were the answer
  clearTimeout(soon); asked3d++;      // a picture still on its way would take the place of these words
  player.clear(); called(); run = null; still = false; empty = true; history.replaceState(null, "", "#" + hash); recent(); past();
  for (const id of ["checks", "notes", "charts", "sense"]) $(id).hidden = true;
  $("verdict").replaceChildren(el("div", {}, title ? el("p", { className: "verdict", textContent: title }) : null, why ? el("p", { textContent: why }) : null)); $("verdict").hidden = false;
}
const phone = matchMedia("(max-width:900px)");
// No verdict came: it says so where the verdict would stand, with what to do next. Without an answer nobody knows whether the engine got the job.
let lostWith = "";      // the choice that got no verdict, for as long as it stands in the form
function unanswered(e, again) {
  lostWith = JSON.stringify(chosen());
  const lost = !e.status, box = el("div", {}, el("p", { className: "verdict", textContent: lost ? "No answer" : "Not run" }), el("p", { role: "alert", textContent: lost ? "The engine didn't answer. It may still be working on this run: if it is, it shows up under Runs in a moment." : e.message }),
    lost ? el("p", { className: "row" }, el("button", { type: "button", textContent: "Try again", onclick: again }), el("a", { href: "#/runs", textContent: "Look under Runs" })) : null);
  $("verdict").replaceChildren(box); $("verdict").hidden = false; for (const id of ["checks", "notes", "charts", "sense"]) $(id).hidden = true;
}
const running = (config, own) => { lostWith = ""; const s = thinks(config); const was = [...$("verdict").childNodes], hidden = $("verdict").hidden; going = true;
  $("verdict").replaceChildren(el("div", {}, el("p", { className: "verdict", textContent: s ? "The model is thinking" : "Running" }))); $("verdict").hidden = false;      // not the answer to the run before it
  return busy(s ? "The model is thinking" : "Running", () => fresh(own ? { ...config, own } : config).catch((e) => { if (e.status >= 500) throw e; unanswered(e, () => running(config, own)); }).finally(() => { going = false; }), s); };      // own: the job file's own rules, which judge the run too
async function fresh(config) {
  if (phone.matches) scrollTo({ top: 0, behavior: "smooth" });
  const r = await api("/api/run", config).catch((e) => { if (e.status >= 500) nothing(e.message); throw e; });
  runs.unshift(r); count(); remember(r.id); await show(r); history.replaceState(null, "", "#" + r.id); answered = ""; check();      // the line above Run counts this one too
}
async function open(id) {
  const r = await api("/api/runs/" + id);
  if (gone(r)) { nothing(GONE, "", id); lostWith = JSON.stringify(chosen()); return; }      // the picture for the form that comes after this doesn't take the words away
  jobBox?.judge(r.own); ranges.picked(everything(r.config)); choose(r.config); instead = $("body").value; await show(r);
}
$("form").noValidate = true;      // what is out of range is said by the engine, in the page's own words, not by the browser
$("form").onsubmit = (e) => { e.preventDefault(); if (!nowhere()) running({ ...chosen() }, jobBox?.own); };

// Same settings, same outcome: if that run is already saved, open it instead of running it again.
const judged = (r) => JSON.stringify(r.checks.filter((c) => c.own).map((c) => [c.part, c.key, c.need]));
const same = (a, b) => JSON.stringify(a.config) === JSON.stringify(b.config) && a.passed === b.passed && a.seconds === b.seconds && older(a) === older(b) && judged(a) === judged(b);
const play = (r) => {
  const saved = runs.find((x) => same(x, r));
  if (saved) { location.hash = "#" + saved.id; return; }
  page("run", hall ? last : "run"); front = player; jobBox?.judge(r.own); ranges.picked(everything(r.config)); choose(r.config); history.pushState(null, "", "#/new"); running(r.config, r.own);
};
// A batch's job back in the form, with its ranges, to change something and run it again. Nothing runs yet.
function edit({ config }) {
  page("run"); front = player; nothing("", "Not run yet", "/new"); restored = brought = false; fill_(config, config.survive, config.own); keepDraft();
  check(); $("form").scrollIntoView({ block: "nearest" });
}
batch.setup(play, (r) => runs.find((x) => same(x, r))?.id, refresh, edit);
const simTab = sims.setup((config) => {      // a result somebody clicked: the run that is there already, or a new one
  const old = runs.find((r) => sims.alike(r, config));
  if (old) { location.hash = "#" + old.id; return; }
  page("run", hall ? last : "run"); front = player; jobBox?.judge(); ranges.picked(everything(config)); choose(config); history.pushState(null, "", "#/new"); running(config);
}).then((there) => { document.querySelector("nav [data-page=sims]").hidden = !there; });
// Your own brain needs its address first; the words above Run say so.
function nowhere() { const e = $("told").querySelector("input[name=address]"); if (!e || e.value.trim()) return false; e.focus(); return true; }
const start = (extra) => nowhere() || busy("Starting", async () => { location.hash = "#/batch/" + (await api("/api/batch", { ...chosen(), ...jobBox.survive ? { survive: jobBox.survive } : {}, ...jobBox.own ? { own: jobBox.own } : {}, ...extra })).id; });
$("many").onclick = () => start({ count: 20 });
$("compare").onclick = () => {      // hundreds of runs: a slip of the finger beside Reset must not start them
  const b = $("compare"), n = comparison().total; if (n <= 60 || b.dataset.sure) { delete b.dataset.sure; return start({ compare: true }); }
  b.dataset.sure = n; b.textContent = `Start ${n} runs?`; setTimeout(() => { delete b.dataset.sure; lock(); }, 4000);
};
// Some brains know only some tasks, and a simulator may know only some arms. Those are greyed out.
function reason(item, hands) {
  if (item.pairs) {
    const arms = Object.keys(catalog.bodies).filter((k) => item.pairs[couple($("task").value, k)]);
    return !Object.keys(item.pairs).length ? "not loaded right now" : arms.length ? `trained for this only on the ${arms.map((k) => catalog.bodies[k].name).join(", ")}` : "not trained for this task";
  }
  if ((item.hands ?? 1) < hands) return "this task needs two hands";
  if (item.lacks?.includes($("task").value)) return catalog.tasks[$("task").value]?.why_not?.[Object.keys(catalog.bodies).find((k) => catalog.bodies[k] === item)] ?? "can't do this task yet";
  if (item.arms && !item.arms.includes($("body").value)) {
    const robot = catalog.bodies[$("body").value];
    const fits = robot?.arm && item.arms.map((k) => catalog.bodies[k]).find((b) => b?.arm === robot.arm);
    if (fits) return `the ${robot.gripper} isn't supported on the ${robot.arm}. Use the ${fits.gripper}`;
    return `only the ${item.arms.map((a) => catalog.bodies[a]?.name ?? a).join(", ")}`;
  }
  return item.jobs.length === 1 ? `only: ${(catalog.tasks[item.jobs[0]]?.name ?? item.jobs[0]).toLowerCase()}` : "doesn't know this task";
}
function limits() {
  $("sim-why").hidden = true;
  const task = $("task").value, hands = catalog.tasks[task].hands ?? 1, off = { body: (b) => (b.hands ?? 1) < hands || b.lacks?.includes(task), brain: (b) => unable(b, task, $("body").value), sim: (s) => (s.arms && !s.arms.includes($("body").value)) || (s.jobs && !s.jobs.includes(task)) };
  for (const kind of kinds.filter((k) => off[k])) {
    const select = $(kind);
    for (const o of select.options) {
      const item = catalog[LISTS[kind]][o.value]; if (!item) continue;      // "Add your robot" is no robot
      o.disabled = !!off[kind](item);
      o.dataset.why = o.disabled ? reason(item, hands) : "";
      o.textContent = item.name + (o.disabled ? ` (${o.dataset.why})` : "");
    }
    if (select.selectedOptions[0]?.disabled) { select.value = { sim: "mujoco", brain: "watch" }[kind] ?? passes([...select.options].filter((o) => !o.disabled && o.value in catalog[LISTS[kind]]).map((o) => o.value), (body) => ({ body, task })); if (kind === "brain") ask(); about(); }
  }
  carries.sync($("body").value, $("sim").value); grippers(); if (hasPart(task)) objects.sync?.();
}
// One arm can come with several grippers. Each pair is a body of its own in the catalog, with the same `arm` and its own `gripper`; catalog.pairs lists them;
// the robot menu shows the arm once, and the gripper is the choice below it.
const pairs = (key) => Object.values(catalog.pairs ?? {}).find((l) => l.includes(key))?.filter((k) => catalog.bodies[k]) ?? [key];      // by arm, the usual pair first
const usable = (key) => ![...$("body").options].find((o) => o.value === key)?.disabled;
const stands = (key) => { const all = pairs(key); return all.includes($("body").value) ? $("body").value : all.find(usable) ?? all[0]; };      // which pair an arm's line in the menu picks
function grippers() {
  const now = $("body").value, all = pairs(now); $("hand").hidden = all.length < 2;
  if (all.length < 2) return;
  $("gripper").replaceChildren(...all.map((k) => el("option", { value: k, textContent: catalog.bodies[k].gripper ?? catalog.bodies[k].name, disabled: !usable(k) }))); $("gripper").value = now;
}
$("gripper").oninput = (e) => e.stopPropagation();      // a plain menu says input first, and the form would fill this one anew
$("gripper").onchange = (e) => { e.stopPropagation(); $("body").value = $("gripper").value; $("body").dispatchEvent(new Event("change", { bubbles: true })); };
// A trained brain on a robot it never trained on: allowed, but said. Its card names the robots.
function trained() {
  const on = brain($("brain").value)?.card?.trained_on?.toLowerCase() ?? "", those = Object.keys(catalog.bodies).filter((k) => on.includes(k));
  return those.length && !those.includes($("body").value) ? those.map((k) => catalog.bodies[k].name).join(" and ") : "";
}
// How hard the hand presses, within what its maker allows. It belongs to the robot, so another robot starts at its own.
function hold(value) {
  hold.tell = null; const set = () => +box.querySelector("input[type=number]").value;
  const f = catalog.bodies[$("body").value]?.force, box = $("force"); box.dataset.body = $("body").value;
  const why = (t) => info("the grip force", () => el("p", { textContent: t }));
  if (f === undefined) { box.replaceChildren(); return; }
  if (!f) { box.replaceChildren(el("p", { className: "fixed" }, el("span", { className: "what", textContent: "Grip force" }), el("span", { className: "dim", textContent: "not set for this hand" }))); return; }
  // Whose number it is. On a robot somebody added it is theirs, never ours (engine/robots.py, grip): the force, or only whether it is per finger, may be their guess.
  const whose = f.basis ? `, ${f.basis === "guessed" ? "your guess" : f.ours ? "partly your guess" : f.basis === "measured" ? "your measurement" : "published"}` : f.ours ? ", our estimate" : "";
  if (f.low == null) { box.replaceChildren(el("p", { className: "fixed" }, el("span", { className: "what" }, "Grip force", why([`${first(f.source).trim().replace(/\.$/, "")}.`, f.label && f.now != null && !f.source.includes(f.label) ? `${f.label[0].toUpperCase()}${f.label.slice(1).replace(/\.$/, "")}.` : "", "It can't be changed."].filter(Boolean).join(" "))), el("span", { textContent: f.now != null ? `${f.now} N${whose}` : f.label }))); return; }
  // Most people never touch it, so it is one line with its value until somebody opens it.
  const now = el("span"), most = f.maker_motors ?? 0, tell = () => { const v = box.querySelector("input[type=number]").value;
    if (extra.motors && extra.body === $("body").value) { now.className = ""; now.textContent = most && +v > most ? `about ${most} N on a 40 mm block` : `${v} N, within its motor limits`; if (!most) now.textContent = `${v} N at most`; return; } now.className = +v === f.now ? "dim" : ""; now.textContent = +v === f.now ? `${v} N, ${f.ours ? "our estimate" : "as usual"}` : f.ours ? `${v} N, our estimate is ${f.now}` : `${v} N`; };      // ours: the maker gives no figure
  box.replaceChildren(el("details", { className: "fold", open: !!box.querySelector("details")?.open }, el("summary", {}, el("span", { className: "what", textContent: "Grip force" }), now), setting({ label: "How hard it presses", low: f.low, high: f.high, step: 0.5, unit: "N" }, value ?? f.now, { more: [el("p", { textContent: f.source + "." })], named: whole(catalog.named?.force?.[$("body").value]), known: f.source }),
    ...most && !(extra.motors && extra.body === $("body").value) ? [el("button", { type: "button", className: "link", textContent: `Use its maker's motor limit, about ${most} N`, onclick: () => { extra = { ...extra, motors: "maker", body: $("body").value, brain: $("brain").value, task: $("task").value }; hold(set()); also(); check(); } })] : []));
  tell(); box.oninput = tell; hold.tell = tell;
}
function squeeze() {
  if ($("force").hidden = !!catalog.tasks[$("task").value]?.held) return {};      // a tool fixed to the hand: the fingers' force changes nothing
  if ($("force").dataset.body !== $("body").value) hold();      // the page can change the robot by itself, for a task that needs two hands
  const n = $("force").querySelector("input[type=number]"), f = catalog.bodies[$("body").value]?.force;
  return n && f && +n.value !== f.now ? { force: +n.value } : {};
}
// What a job file can say and the form has no field for. It stays with the job it came with, so running that job again from the page
// is the same job: the motors belong to the robot, what the brain takes a number to be belongs to the task.
let extra = {};
function extras(c, from = c) {
  return { ...c.motors && c.body === from.body ? { motors: c.motors } : {}, ...c.believed && c.task === from.task ? { believed: c.believed } : {}, ...c.scan && c.task === from.task ? { scan: c.scan } : {}, ...c.misplaced && !["routine", "glance", "watch"].includes(c.brain) ? { misplaced: c.misplaced } : {}, ...c.training && catalog.brains[c.brain]?.pairs && c.brain === from.brain && c.body === from.body && c.task === from.task ? { training: c.training } : {} };
}
function also() {
  hold.tell?.();
  const c = chosen(), shown = eyes(c.brain)[0], { [shown]: _, ...rest } = c.misplaced ?? {}, said = aside({ ...c, force: undefined, sensors: undefined, misplaced: rest }); aside3d();      // the camera has a line of its own in the form
  $("also").hidden = !said.length;
  $("also").replaceChildren(...said.length ? [el("span", { textContent: said.join(", ") }), " ", el("button", { type: "button", className: "link", textContent: "Remove", onclick: () => { extra = {}; hold(squeeze().force); also(); check(); } })] : []);
}
// Settings a trained brain never saw. It may still run; the words are the ones the result carries too.
function outside() {
  const c = chosen(), has = catalog.brains[c.brain]?.ranges?.[couple(c.task, c.body)], list = [];
  if (has && hasPart(c.task) && has.shape == null) {      // these brains learned from cubes, before there were other parts
    const z = sizes(c); if (z.shape || z.depth !== z.size || z.height !== z.size) list.push(["shape", `the part is a ${part(c)} (cubes in training)`]);
  }
  if (has) for (const f of fields(c.task)) {
    const v = c.settings[f.key], r = has[f.key]; if (r == null || (f.key === "blur" || f.key === "shake") && catalog.brains[c.brain].group === "Robot model" || idle(f.key, c.settings)) continue;
    const [low, high] = Array.isArray(r) ? r : [r, r]; if (v >= low && v <= high || (f.key === "blur" || f.key === "shake") && v < low || onOff(f) && !v) continue;      // a better camera or the usual light is nothing to warn about
    list.push([f.key, f.key === "knock_push" ? "the knock is a push (in training the part was moved aside)" : onOff(f) ? "the light, colours and cameras vary (they didn't in training)" : `${f.label[0].toLowerCase() + f.label.slice(1)}: ${amount(v, f.unit)} (${low === high ? amount(low, f.unit) : `${low} to ${amount(high, f.unit)}`} in training)`]);
  }
  const knock = has && c.settings.knock && list.length && !list.some(([k]) => k === "knock") ? `with a ${Math.abs(c.settings.knock)} mm knock, ` : "", all = list.map(([, t]) => t), text = knock + (all.length > 1 ? `${all.slice(0, -1).join(", ")} and ${all.at(-1)}` : all[0] ?? "");
  $("outside").hidden = !list.length; $("outside").replaceChildren(el("b", { textContent: "Outside the training range. " }), text ? text[0].toUpperCase() + text.slice(1) + "." : "");
}
// What is wrong with this choice, worked out before running it.
let waiting, asked = 0, answered = "";      // answered: the question the problems on the page belong to
// The first fix the check found, as a button. It is off as soon as the form says something else, until the check has answered again.
// It changes the form and nothing runs. Not while a job file draws from ranges: there the file says what to try.
// What somebody at a bench can do soonest comes first: press harder or lay it differently, then another part, then another program, another arm last.
const doable = ({ force, body, brain: b, settings = {} }) => force ? 0 : b ? 5 : body ? 6 : "grip" in settings ? 4 : "mass" in settings ? 3 : "size" in settings ? 2 : 1;
// The fix as something a person does, and then the number.
const ACT = { grip: (v, now) => v > now && `Make it less slippery: friction ${v}`, mass: (v, now) => v < now ? `Take a lighter one: ${v} g at most` : `Take a heavier one: ${v} g`, size: (v, now) => v < now ? `Take a narrower one: ${v} mm` : `Take a wider one: ${v} mm` };
function mend(change) {
  if (!change || jobBox?.survive) return null;
  const { brain: b, body, force, settings: set } = change, [key, v] = Object.entries(set ?? {})[0] ?? [], f = fields($("task").value).find((x) => x.key === key), free = (id, k) => [...$(id).options].some((o) => o.value === k && !o.disabled);
  const to = catalog.bodies[body], say = b ? free("brain", b) && `Use “${catalog.brains[b].name}”` : body ? free("body", body) && `Use the ${to.gripper && to.arm === catalog.bodies[$("body").value].arm ? to.gripper : to.name}` : force ? `Set the grip force to ${force} N` : set && "size" in set && "height" in set ? "Lay it on another face" : !f ? "" : key === "shift" && !v ? "Put it in its usual spot" : onOff(f) ? `Turn ${v ? "on" : "off"} “${inForm(f)}”` : key === "shift" ? `Put it within ${Math.abs(v)} mm of its usual spot` : hasPart($("task").value) && ACT[key]?.(v, chosen().settings[key]) || `Set “${inForm(f)}” to ${amount(v, f.unit)}`;
  return say ? el("button", { type: "button", className: "mend", textContent: say, onclick: () => {
    const { told: _, force: now, ...c } = chosen();
    choose({ ...c, ...b ? { brain: b, training: undefined } : {}, ...body ? { body, motors: undefined, training: undefined } : {}, ...body ? {} : force ?? now ? { force: force ?? now } : {}, ...b ? {} : told(), settings: { ...c.settings, ...set } });
    mended = b ? `The brain is “${catalog.brains[b].name}” now.` : body ? `The robot is the ${to.name} now.` : force ? `The grip force is ${force} N now.` : Object.entries(set).length > 1 ? "It lies on another face now." : `${inForm(f)} is ${f.choice ? setTo(f, v) : onOff(f) ? v ? "on" : "off" : amount(v, f.unit)} now.`;
    keepDraft(); $("go").focus({ preventScroll: true });
  } }) : null;
}
// How much is left before it would fail: the engine's sentence, and a bar that fills up as the room gets less (check_job.py, room).
// One line: the tightest of them in numbers. The engine's own sentences, of all of them, wait behind the "i".
function room({ what, line, has, most, needs, unit }, all) {
  const n = (v) => `${+(v >= 10 ? v.toFixed(0) : v.toFixed(1))} ${unit}`, short = what === "grip" && needs != null ? `Presses with ${/at least/.test(line) ? "at least" : "about"} ${n(has)}, needs ${n(needs)}.` : what === "aim" && most != null ? most ? `May land ${n(most)} off, here it's ${n(has)}.` : "Has to land exactly." : line;
  const used = Math.min(1, most ? has / most : needs / has), bar = el("i"); bar.style.width = `${Math.max(2, 100 * used)}%`;
  return el("div", { className: `room${used > 0.8 ? " tight" : ""}` }, el("div", { className: "odds" }, el("span", {}, short), info("how much room is left", () => all.map((x) => el("p", { textContent: x.line })))), el("span", { className: "room-bar", role: "img", ariaLabel: `${Math.round(100 * used)} % of the room used, ${most ?? has} ${unit} at most` }, bar));
}
// After a run that failed, what would help stands right under the verdict and not at the end of the form. In the form it is hidden meanwhile.
let aid = null, mended = "";      // aid: the first thing the check found, with its line in the form. mended: what the button there has just changed
function help() {
  const slot = $("help"), on = !!(slot && aid && run && !run.passed && !differs() && !jobBox?.survive); if (aid) aid.line.hidden = on; if (!slot) return;
  slot.hidden = !on; slot.replaceChildren(...on ? [problem(aid.found, 0, 0, true)] : []);
}
function problem(p, _, __, after = false) {      // the short version and the fix; the whole reasoning when opened
  const first = (t) => t.split(/(?<=[.:]) (?=[A-Z])/)[0], short = p.short ?? first(p.text), fix = first(p.fix ?? ""), more = !!p.fix && fix !== p.fix, button = [...p.changes ?? []].sort((a, b) => doable(a) - doable(b)).map(mend).find(Boolean);
  const fails = p.level === "error" && !p.refused, cut = fails && short.length > 32 && /; (at most \d|how much works is unmeasured|this brain won't see it)/.test(short), brief = cut ? short.split("; ")[0] + "." : short;      // one line in the sidebar; the whole sentence then stands first under "Why". Only these endings: "the job allows 25 N" is half of what is said
  const why = short === p.text && !more && !button ? null : el("details", {}, el("summary", { textContent: "Why" }), [cut ? short : "", p.text, p.fix].filter(Boolean).join(" "));
  return el("div", { className: p.level }, fails ? el("b", { textContent: after ? "Likely reason. " : "Likely to fail. " }) : null, brief, fix && !button ? el("b", { textContent: " " + fix }) : null, button ? el("div", { className: "act" }, button, why) : why);
}
// "Will it work?" in one line above Run. What the count was made with, the runs with exactly these settings and what has no check wait behind the "i".
// In sight stay another version or simulator than the one chosen, and that nobody has counted this case.
let mujocoNow = ""; api("/api/simulators").then((s) => { mujocoNow = s.find((x) => x.key === "mujoco")?.version ?? ""; answered = ""; check(); }).catch(() => {});
function counted(say, tally, score, why = "") {      // why: what the check adds to its line
  const past = /^Past runs in MuJoCo (\S+) · (.+? passed [^.]*)\. ?(.*)$/.exec(say), open = /^Not checked(?:: these settings| yet[^.]*)\. ?(.*)$/.exec(say), mine = /(\d+ of \d+)/.exec(tally)?.[1];
  let line = say, rest = [tally]; const sofar = /^\d+ of 1$/.test(mine) ? `Not counted yet: one run so far, and it ${mine[0] === "1" ? "passed" : "failed"}.` : `Not counted yet: ${mine} runs passed so far.`;
  if (past) { const here = past[1] === mujocoNow && !chosen().sim; line = `${past[2][0].toUpperCase()}${past[2].slice(1)}${here ? "" : ` (MuJoCo ${past[1]})`}.`; rest = [here ? `Past runs in MuJoCo ${past[1]}.` : "", tally, past[3]]; }
  else if (open && !score) { const never = /never passed|\b0 of \d/.test(open[1]);      // "not checked" alone would sound more open than it is
    line = [mine ? sofar : say.slice(0, say.length - open[1].length).trim(), never ? open[1] : ""].filter(Boolean).join(" "); rest = [mine ? "With exactly these settings." : "", never ? "" : open[1]]; }
  else if (!score && mine && /^No check yet/.test(say)) { line = sofar; rest = ["With exactly these settings."]; }
  rest = [...rest, why].filter(Boolean);
  return el("p", { className: "dim odds" }, el("span", {}, line), rest.length ? info("this count", () => rest.map((t) => el("p", { textContent: t }))) : null);
}
function check() {
  limits(); lock(); outside(); preview(); clearTimeout(waiting);
  // Leaving a field says "changed" once more though nothing did. The answer that stands there is still the right one then.
  const question = JSON.stringify([chosen(), jobBox?.survive]); const same = question === answered;
  $("problems").className = same ? "" : "old"; for (const b of $("problems").querySelectorAll(".mend")) b.disabled = !same;
  if (same) { asked++; return; }
  waiting = setTimeout(async () => {
    const mine = ++asked, found = await api("/api/check", { ...chosen(), ...jobBox?.survive ? { survive: jobBox.survive } : {} }).catch((e) => ({ lost: e.status !== 400, problems: e.status === 400 ? [{ level: "error", refused: true, text: e.message + "." }] : [] }));
    if (mine !== asked) return;      // something changed while we asked
    $("problems").className = ""; answered = found.lost ? "" : question;      // no answer: ask again at the next chance
    const only = trained();
    // A run from before a job changed can stand in the form with a value the job no longer takes (the real button goes in 2.2 mm, the one before went in 8). Nobody typed that.
    const range = /^(.+) must be between (\S+) and (.+)\.$/; if (run && !apart(run)) for (const p of found.problems) if (p.refused && range.test(p.text)) p.short = p.text = p.text.replace(range, "This run is from an older version of the job. $1 now goes from $2 to $3.");
    // A run from before the job had its real things: run again, it would be made with others.
    const real = catalog.tasks[$("task").value].products ?? [], remade = run && run.config.task === $("task").value && real.some((p) => !(run.products ?? []).includes(p.name));
    if (remade) for (const p of found.problems) if (p.refused && /^This (task has no setting called|run is from an older version)|must be between/.test(p.text)) p.short = p.text = "This run can't be run again: it was made with a made-up object. This task has a real one now. New job starts one.";
    const wrong = found.problems.filter((p) => p.level !== "note"), lines = wrong.map(problem); aid = wrong.length && !wrong[0].refused ? { found: wrong[0], line: lines[0] } : null;
    const blank = $("told").querySelector("input[name=address]")?.value.trim() === "";
    const blocked = wrong.some((p) => p.refused || /^Can't start\b/.test(p.short ?? p.text)), tally = found.known === false ? tried() : "", own = catalog.brains[chosen().brain], score = own?.jobs?.includes($("task").value) ? own.about?.match(/ Passed (\d+ of \d+) on the test list/)?.[1] : "";
    // "Not checked yet" beside "1 of 1 passed" said two things at once; a brain trained here has its own test.
    const plain = found.note && !/^Not checked yet/.test(found.note) ? found.note : "", say = plain || (score ? `This brain passed ${score} in its own test.` : found.note || "No check yet for this task on this arm.");
    $("go").classList.toggle("main", !blocked);      // a green button beside "Can't start" says two things at once
    steady(() => $("problems").replaceChildren(...blank ? [el("p", { textContent: "Type the address of your brain first." })] : [], ...only ? [el("p", { className: "dim", textContent: `Trained on the ${only} only.` })] : [],
      ...found.known === false ? [counted(say, tally, score, say === found.note ? found.note_why : "")] : [],
      ...(found.beside ?? []).map(({ short, why }) => el("p", { className: "odds" }, el("span", {}, short), why ? info("this", () => why) : null)), ...remade && !wrong.some((p) => p.refused) ? [el("p", { className: "dim", textContent: "This run was made with a made-up object. Run again, it uses the real one." })] : [],
      ...lines, ...(found.room ?? []).map((x) => [x, x.most ? x.has / x.most : x.needs / x.has]).sort((x, y) => y[1] - x[1]).map(([x]) => x).slice(0, 1).map((x) => room(x, found.room))));      // the tightest only
    help();
  }, 200);
}
$("form").addEventListener("input", (e) => { if (e.isTrusted) mended = ""; check(); }); $("form").addEventListener("change", check);
$("task").onchange = () => { presets(); settings(); also(); ranges.pull(); };
$("preset").onchange = () => { const p = catalog.tasks[$("task").value].presets[$("preset").value]; if (!p) return; const here = chosen().settings, part = hasPart($("task").value) && !brings(p) ? Object.fromEntries(ITSELF.filter((k) => k in here).map((k) => [k, here[k]])) : {}; ranges.picked(p.settings); settings({ ...part, ...p.settings }); ranges.pull(); };
$("settings").addEventListener("input", () => { $("preset").value = ""; hush(); });
$("sim").onchange = about; $("body").onchange = () => { hold(); also(); about(); }; $("brain").onchange = () => { absent(""); carries.sync($("body").value, $("sim").value); carries.need($("brain").value, $("body").value); about(); ask(); hush(); };
$("reset").onclick = () => { seed = 0; carries.put(); hold(); extra = {}; also(); jobBox.forget(); presets(); settings(); check(); };

// ---- the last few runs, next to the form ----
function count() { $("total").textContent = runs.length; $("total").hidden = !runs.length; }
function recent() {
  $("recent").hidden = !runs.length;
  $("recent").replaceChildren(el("h2", {}, "Latest runs"), el("ul", {}, ...runs.slice(0, 6).map((r) => el("li", { className: r.id === run?.id ? "on" : "" },
    el("a", { href: "#" + r.id, onclick: (e) => { if (r.id === run?.id && differs()) { e.preventDefault(); back(); } } }, word(r), el("span", {}, r.title ?? named(r.config, "task"), el("small", { textContent: [named(r.config, "brain"), ...r.config.sim ? [`in ${named(r.config, "sim")}`] : [], ...changed(r.config), ...ruled(r)].join(" · ") })))))),
    el("a", { href: "#/runs", textContent: "All runs" }));
}
async function refresh() { runs = readable(await api("/api/runs")); count(); recent(); if (!$("runs").hidden) table.show(runs, location.hash.split("?")[1]); }

// What somebody set up last, so that looking at a result and coming back doesn't lose it. Only what they did themselves, not a run they opened.
const DRAFT = "jig-draft"; let restored = false, brought = false;      // brought: the form came from a trained brain
function keepDraft() { if (filling || !jobBox) return; try { localStorage.setItem(DRAFT, JSON.stringify({ config: chosen(), survive: jobBox.survive, own: jobBox.own })); } catch {} }
function draft() { try { const d = JSON.parse(localStorage.getItem(DRAFT)); return d && known(d.config) ? d : null; } catch { return null; } }
function fill_(config, survive, own) { filling = true; try { jobBox.forget(); jobBox.judge(own); choose(config); for (const [k, v] of Object.entries(survive ?? {})) jobBox.vary(k, v); } finally { filling = false; } }
function startOver() { try { localStorage.removeItem(DRAFT); } catch {} restored = brought = false; nothing("", "Not run yet", "/new"); filling = true; try { toStandard(); $("reset").onclick(); } finally { filling = false; } preview(); }
for (const t of ["input", "change"]) $("form").addEventListener(t, () => { if (!filling) queueMicrotask(keepDraft); });
// ---- which page ----
// Two pages that other files bring: each has show(host) and, if something has to stop when somebody leaves, leave().
// Without hall.js the page starts with the run, as it did before there was a hall.
const hall = await import("./hall.js").catch(() => null);
if (!hall) document.querySelector("nav [data-page=hall]").hidden = true;
// Which computers there are, asked again whenever somebody comes back to the form. With only this one there is nothing to choose.
// A new job: the form as it stands, and nothing run yet.
function begin() {      // from a run that was open: its settings go back to the usual ones. A draft nobody has run yet stays.
  const open = !!run;
  page("run"); front = player;
  brought = false; const mine = draft(); absent(""); nothing("", "Not run yet", "/new");
  if (mine) { fill_(mine.config, mine.survive, mine.own); restored = true; } else if (open) startOver();
  preview();
}
// A brain trained here comes with the part it was trained on: the first of its runs, and in the middle of what varied between them.
async function taught(q) {
  const [brain, body, task] = ["brain", "body", "task"].map((k) => q.get(k)), here = location.hash, t = /^trained-/.test(brain) ? await api("/api/trainings/" + brain.replace(/^trained-/, "")).catch(() => null) : null; if (location.hash !== here) return;
  const first = t?.runs?.[0] ?? {}, wide = catalog.brains[brain].ranges?.[`${task}-${body}`] ?? {}, values = { ...first.settings };
  for (const f of fields(task)) if (Array.isArray(wide[f.key])) { const [low, high] = wide[f.key]; values[f.key] = f.default >= low && f.default <= high ? f.default : +((low + high) / 2).toFixed(3); }
  restored = false; brought = !!t; nothing("", "Not run yet", "/new"); fill_({ ...first, body, brain, task, settings: values, seed: undefined, told: undefined }, null, t?.own); keepDraft(); preview();
}
// From the hall: the robot or the job somebody had picked there, or both, with the usual settings.
function asked_(body, task) {
  const now = chosen(), can = (b, t) => (catalog.bodies[b].hands ?? 1) >= (catalog.tasks[t].hands ?? 1) && !catalog.bodies[b].lacks?.includes(t);
  task = catalog.tasks[task] ? task : body && !can(body, now.task) ? passes(Object.keys(catalog.tasks).filter((t) => can(body, t)), (t) => ({ body, task: t })) : now.task;
  body = catalog.bodies[body] ? body : can(now.body, task) ? now.body : passes(Object.keys(catalog.bodies).filter((b) => can(b, task)), (b) => ({ body: b, task })); if (!body || !task || !can(body, task)) return;
  if (body === now.body && task === now.task) return;
  restored = false; nothing("", "Not run yet", "/new"); const brain = unable(catalog.brains[now.brain] ?? {}, task, body) ? "watch" : now.brain;
  fill_({ body, task, brain, settings: { ...catalog.tasks[task].presets[0]?.settings } }); $("preset").value = "0"; keepDraft(); check();
}
const toStandard = () => { if (!catalog.sims || $("sim").value === standard()) return; $("sim").value = standard(); $("sim").dispatchEvent(new Event("change", { bubbles: true })); };
addEventListener("jig-sim", toStandard);      // chosen on the Simulators page just now
let last = "runs";      // the tab somebody came from: a run opened from there still belongs to it
function page(name, tab = { pair: "runs", film: "runs" }[name] ?? name) {
  delete document.documentElement.dataset.start; document.documentElement.dataset.page = name; if (name !== "run") document.title = "Jig";
  if (name !== "run") last = tab === "hall" ? "runs" : tab;      // the hall shows runs, so one opened from it stands under Runs
  if ($(name).hidden) scrollTo(0, 0);      // a new page starts at its top
  for (const p of ["hall", "run", "runs", "pair", "film", "batch", "training", "sims", "missing"]) $(p).hidden = p !== name;
  document.querySelectorAll("nav a").forEach((a) => { if (a.dataset.page === tab) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current"); });
  const nav = document.querySelector("nav"), on = nav.querySelector("[aria-current]");      // on a phone the row of tabs is wider than the screen: the open one stands in it whole
  if (on && nav.scrollWidth > nav.clientWidth) nav.scrollLeft = on.offsetLeft - nav.offsetLeft - (nav.clientWidth - on.offsetWidth) / 2;
  if (name !== "run") player.playing = false;
  batch.leave(); versus.leave(); if (name !== "film") film?.leave(); if (name !== "hall") hall?.leave?.(); if (name !== "training") training?.leave();
}
let film;      // the page for somebody who was sent a link, fetched when it is asked for
let training;      // the page of brains trained here (train.js), fetched when it is asked for
async function route() {
  const [where, query] = location.hash.slice(1).replace(/^\/$/, "").replace(/^\/runs?\/(?=\d{8}-)/, "").replace(/^\/batches\/(?=[^/])/, "/batch/").split("?"), two = where.match(/^\/compare\/([^/]+)\/([^/]+)$/);
  if (where === "/runs") { page("runs"); front = null; table.show(runs, query); refresh().catch(() => {}); return; }
  if (two) { page("pair"); front = null; front = await pair.show($("pair"), two[1], two[2]); const t = +new URLSearchParams(query).get("t"); if (t > 0 && front) { front.playing = false; front.seek(t); } return; }      // from the two films: at the picture somebody stopped at
  const sent = where.match(/^\/film\/([^/]+)(?:\/([^/]+))?$/);
  if (sent) { page("film"); front = null; film ??= await import("./film.js"); front = await film.show($("film"), sent[1], sent[2]); return; }
  if (where === "/batches" || where.startsWith("/batch/")) {
    page("batch"); front = null;
    const one = where.match(/^\/batch\/([^/]+)\/(\d+)$/);
    const duel = where.match(/^\/batch\/([^/]+)\/with\/([^/]+)$/);
    if (duel) return versus.show($("batch"), duel[1], duel[2], play);
    if (one) return batch.replay($("batch"), one[1], +one[2]);
    return where === "/batches" ? batch.index($("batch")) : batch.show($("batch"), where.slice(7));
  }
  if (where === "/training" || where.startsWith("/training/")) { page("training"); front = null; training ??= await import("./train.js"); return training.show($("training"), where.slice(10)); }
  if (where === "/simulators") { page("sims"); front = null; await simTab; sims.show($("sims")); return; }
  if (where === "/new") { begin(); const q = new URLSearchParams(query); if (q.get("add") === "object") { if (!hasPart($("task").value)) { $("task").value = "tray"; $("task").dispatchEvent(new Event("change", { bubbles: true })); } return objects.add?.(); } if (q.get("add") === "robot") return ownRobot(); if (catalog.brains[q.get("brain")]) await taught(q); else if (catalog.bodies[q.get("body")] || catalog.tasks[q.get("task")]) asked_(q.get("body"), q.get("task")); return; }      // "Use it in a new job" on a trained brain
  if (!where && hall) { page("hall"); front = null; hall.show($("hall")); return; }
  page("run", hall ? last : "run"); front = player;
  const id = where || run?.id || latest();
  const requested = location.hash;
  if (where) remember(id);
  if (!id) return $("form").requestSubmit();
  if (where && id === run?.id && !differs()) { player.now = 0; player.playing = true; }      // picked again from a list: play it from the start
  else if (id !== run?.id || where) await busy("Loading", () => open(id).catch((e) => {
    if (e.status !== 404) throw e;
    if (location.hash === requested) { page("missing", "runs"); front = null; }
  }));
  // Somebody who comes back starts in the usual simulator, whatever the last run was in. That run is one click away.
  if (!where && (run?.config.sim ?? "mujoco") !== standard()) toStandard();
}
addEventListener("hashchange", route);
addEventListener("keydown", (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || e.target.closest("input,select,textarea") || !front) return;
  if (e.key === " " && !e.target.closest("button,a")) front.toggle();
  else if (e.key === "ArrowRight") front.seek(front.now + (e.shiftKey ? 1 : 0.04));
  else if (e.key === "ArrowLeft") front.seek(front.now - (e.shiftKey ? 1 : 0.04));
  else if (e.key === "r" && front === player && !$("go").disabled) $("form").requestSubmit();
  else return;
  e.preventDefault();
});

// Robots in two groups, by how many hands they have. Those whose model isn't downloaded come last and can't be picked.
const allRobots = () => Object.fromEntries(Object.entries(catalog.bodies).sort(([, x], [, y]) => (x.hands ?? 1) - (y.hands ?? 1)).map(([k, v]) => [k, { group: v.yours ? "Yours" : (v.hands ?? 1) > 1 ? "Two arms" : "One arm", ...v }]));
// Somebody's own robot (robot.js). The line stands there only once the engine says it can take one: catalog.add_robot.
const ROBOT = "\n";
function fillRobots() {
  fill("body", allRobots());
  const away = Object.entries(catalog.away ?? {});
  if (away.length) $("body").append(el("optgroup", { label: "Not downloaded" }, ...away.map(([value, textContent]) => el("option", { value, textContent, disabled: true }))));
  if (!catalog.add_robot) return;
  const all = $("body"), yours = all.querySelector("optgroup[label=Yours]") ?? el("optgroup", { label: "Yours" }); yours.prepend(el("option", { value: ROBOT, textContent: "Add your robot" })); all.prepend(yours);
}
$("body").addEventListener("change", (e) => {
  if ($("body").value !== ROBOT) return;
  e.stopImmediatePropagation(); $("body").value = $("force").dataset.body;      // the robot that stood there stays until there is another
  ownRobot();
}, true);
async function ownRobot() {      // from the menu, or by #/new?add=robot from the page with the guides
  if (!catalog.add_robot) { location.href = "add-your-own.html#robot"; return; }
  const { addRobot } = await import("./robot.js"); addRobot(async (key) => {
    if (!key) return;
    Object.assign(catalog, await api("/api/catalog")); const was = $("body").value; fillRobots(); $("body").value = catalog.bodies[key] ? key : was; $("body").dispatchEvent(new Event("change", { bubbles: true }));
  });
}
for (const k of kinds) if (k === "body") fillRobots(); else fill(k, catalog[LISTS[k]]);
// The form is often longer than what stands left of it. The picture and the result stay in view then: at the top, or, when they are taller than the window, with their end.
const left = document.querySelector("#run > section"), stay = () => { left.style.top = `${Math.min(12, innerHeight - left.offsetHeight - 12)}px`; };
new ResizeObserver(stay).observe(left); addEventListener("resize", stay);
const field = (id, node) => $(id).closest(".field").append(node);
// A robot that passed a job from none of 20 starts reads the same everywhere. never: with none of the three scripts; none: counted with Script, live tracking.
// With another brain chosen the line says what was counted, since that one may do better.
const fails = (b, task) => { const now = $("brain").value, never = b.never?.includes(task); return never || b.none?.includes(task) ? `0 of 20 ${now === "watch" || never && ["routine", "glance"].includes(now) ? "passed" : never ? "with any script" : "with live tracking"}` : ""; };
const OWN = (what) => ({ text: "Add your own", href: `add-your-own.html#${what}` });      // the page with the guides
showTask = picker($("task"), catalog.tasks, (task) => {
  const b = catalog.bodies[$("body").value];
  return b.lacks?.includes(task) ? catalog.tasks[task].why_not?.[$("body").value] ? `${b.name}: ${catalog.tasks[task].why_not[$("body").value].toLowerCase()}` : `The ${b.name} can't do this yet` : (b.hands ?? 1) >= (catalog.tasks[task].hands ?? 1) && fails(b, task) ? `${b.name}: ${fails(b, task)}` : "";
}, (task) => `tasks/${task}.png`, OWN("job"));
const SIGN = { "Robot model": "model", "Small network": "network", "Language model": "chat", "Your own": "own" };      // which drawing stands for which kind of brain
// Each line in a menu: the name and a few words. No scores: they come from different tests and would read as a ranking.
const line = (kind, hand = false) => (o) => {      // hand: a line in the gripper menu
  if (o.value === ROBOT) return { name: o.textContent, note: "From its MuJoCo file" };
  if (catalog.away?.[o.value]) return { name: o.textContent, note: "Not downloaded: run python -m engine.get_models", why: "Its model isn't on this computer" };
  const item = kind === "brain" ? brain(o.value) : catalog[LISTS[kind]][o.value], why = o.dataset.why, [about] = item.about.split(/ (?=Passed \d)/);
  const hands = kind === "body" && !hand && pairs(o.value).length > 1 ? pairs(o.value).map((k) => catalog.bodies[k].gripper) : [];
  const note = kind === "brain" && knows(o.value, $("task").value) || (kind === "body" && fails(item, $("task").value) ? fails(item, $("task").value) : hands.length ? `With ${hands.slice(0, -1).join(", ")} or ${hands.at(-1)}` : about);
  return { name: kind === "body" && item.arm || item.name, note: why ? why[0].toUpperCase() + why.slice(1) : note, picture: kind === "body" ? `bodies/${o.value}.png` : kind === "brain" ? `logos/brain-${o.value === "camera" ? "camera" : SIGN[item.group] ?? "script"}.svg` : "", why: why && `${item.name}: ${why}` };
};
menu($("body"), { foot: OWN("robot"), label: "Body", width: 380, row: line("body"), over: "Robot", skip: (o) => o.value !== ROBOT && !catalog.away?.[o.value] && stands(o.value) !== o.value,
  kin: (o) => o.value === ROBOT || catalog.away?.[o.value] ? [] : pairs(o.value).map((k) => ({ o: [...$("body").options].find((x) => x.value === k), name: catalog.bodies[k].gripper ?? "" })) });
menu($("gripper"), { label: "Gripper", width: 380, over: "Gripper", row: (o) => { const { name: _, ...r } = line("body", true)([...$("body").options].find((x) => x.value === o.value)); return { name: o.textContent, ...r }; } });
menu($("brain"), { foot: OWN("brain"), label: "Brain", width: 440, row: line("brain"), over: "Brain" });
if (catalog.sims) tiles($("sim"), { label: "Simulator", row: line("sim"), told: (why) => { $("sim-why").hidden = !why; $("sim-why").textContent = why ? first(why) + "." : ""; } });
menu($("preset"), { label: "Situation", over: "Situation", width: 320, row: (o) => { const p = o.value === "" ? null : catalog.tasks[$("task").value].presets[o.value]; return { name: o.textContent, note: p && brings(p) ? part({ task: $("task").value, settings: p.settings }) + (p.settings.mass ? `, ${amount(p.settings.mass, "g")}` : "") : "" }; } });
field("brain", info("this brain", aboutBrain));
$("where").hidden = !catalog.sims;
if (catalog.sims) $("where").querySelector("h2").append(info("the simulators", () => el("div", {}, el("p", { textContent: "Each works out contact and friction in its own way. If a job passes in one and fails in another, don't trust either result yet. On a busy Mac, Drake and PyBullet took about ten times as long as MuJoCo." }))));
if (catalog.sims) $("sim").value = standard();
if (catalog.brains.watch) $("brain").value = "watch";      // open with a quick brain, not with the first in the list, which may think for half a minute
carries = sensors.setup($("sensors"), () => { check(); keepDraft(); });
mount($("look")); presets(); settings(); ask(); hold(); check(); look();
jobBox = mountJob($("job"), { api, chosen, choose, fresh: async () => { mine = await api("/api/objects"); objects.changed?.(); }, draws: true, grades: true, told: () => { lock(); ranges.sync(); hush(); check(); } });
ranges.setup(() => jobBox.survive, (key, range) => jobBox.vary(key, range)); ranges.sync();
table.setup($("runs"), refresh);
runs = readable(await need("/api/runs")); count(); recent();
await route();
