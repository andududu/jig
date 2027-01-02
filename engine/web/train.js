// The Training page: brains trained here from runs that passed. One training filling in while it learns and is tested, and the list of all.
import { api, catalog, download, el, fields } from "./ui.js";
import { bones } from "./skeleton.js";
import { info } from "./info.js";

document.head.append(el("link", { rel: "stylesheet", href: "train.css" }));
let timer, here = "";
export function leave() { clearTimeout(timer); here = ""; }
export const show = (host, id) => id ? one(host, id) : index(host);

const LIVE = ["waiting", "looking", "recording", "learning", "testing"], going = (t) => LIVE.includes(t.state);
// Who stands in a row. The brain from half the runs is called what its own record calls it: how the half was chosen has changed once.
const who = (t, r) => ({ new: "This brain", before: r.name, draw: "The same runs trained a second time, another draw", half: r.name, teacher: `${t.teacher}, the script it copied`, blind: "Script, blind: told nothing about where the part is" })[r.who] ?? r.name;
const left = (t) => t.left == null || t.state === "waiting" ? "" : `${t.left < 50 ? "under a minute" : `about ${Math.round(t.left / 60) || 1} min`} ${t.ready ? "left" : "until its score"}`;
const doing = (t) => t.resting ? "Waiting for a free place on this computer" : ({
  waiting: "Waiting for a free place on this computer",
  looking: `Trying the brain of round ${(t.round ?? 2) - 1} on practice starts to find what it fails, ${t.done ?? 0} of ${t.total ?? 0}`,
  recording: `Doing the runs again to read every move, ${t.done ?? 0} of ${t.total ?? t.count}`,
  learning: "Learning",
  testing: t.ready ? `Now the brains it is compared with, ${t.done ?? 0} of ${t.total} test runs` : `Testing on starts it never trained on, ${t.done ?? 0} of ${t.total} test runs`,
})[t.state];
const day = new Intl.DateTimeFormat("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit", hourCycle: "h23" });
const under = (t) => `${t.job} · ${t.robot} · ${t.learned != null ? `learned from ${t.learned}` : `from ${t.count}`} runs of ${t.teacher} · ${day.format(t.at * 1000)}`;
// "Use it in a new job": the page learned its list of brains when it opened, so for a brain made since it has to be opened again.
function use(t) {
  const to = `#/new?brain=${t.key}&task=${t.task}&body=${t.body}`;
  return el("a", { className: "btn main", href: to, textContent: "Use it in a new job", onclick: (e) => { if (!catalog.brains[t.key]) { e.preventDefault(); location.hash = to; location.reload(); } } });
}

// How far the network's aim is from the script's, step by step. It falls from a hand's width to under a millimetre, so each line up is ten
// times more, and what is under a millimetre stands on the bottom line: below that the differences mean nothing for the job.
function curve(points) {
  const W = matchMedia("(max-width:700px)").matches ? 300 : 560, H = 150, L = 92, B = 22, T = 8, low = 1, high = 1000, steps = Math.max(1800, points.at(-1)?.[0] ?? 0);
  const x = (s) => L + (W - L - 8) * s / steps, y = (mm) => T + (H - T - B) * (1 - Math.log10(Math.min(high, Math.max(low, mm)) / low) / Math.log10(high / low));
  const svg = (tag, a = {}, text) => { const e = document.createElementNS("http://www.w3.org/2000/svg", tag); for (const [k, v] of Object.entries(a)) e.setAttribute(k, v); if (text != null) e.textContent = text; return e; };
  const s = svg("svg", { viewBox: `0 0 ${W} ${H}`, class: "curve", role: "img", "aria-label": points.length ? `From ${points[0][1]} mm at the start to ${points.at(-1)[1]} mm after ${points.at(-1)[0]} steps` : "No points yet" });
  for (const [mm, label] of [[1000, "1 m"], [100, "100 mm"], [10, "10 mm"], [1, "1 mm or less"]]) s.append(svg("line", { x1: L, x2: W - 8, y1: y(mm), y2: y(mm), class: "rule" }), svg("text", { x: L - 6, y: y(mm) + 4, class: "tick", "text-anchor": "end" }, label));
  s.append(svg("text", { x: L, y: H - 4, class: "tick" }, "start"), svg("text", { x: W - 8, y: H - 4, class: "tick", "text-anchor": "end" }, `${steps} steps`));
  if (points.length) s.append(svg("polyline", { points: points.map(([n, mm]) => `${x(n).toFixed(1)},${y(mm).toFixed(1)}`).join(" "), class: "line" }), svg("circle", { cx: x(points.at(-1)[0]), cy: y(points.at(-1)[1]), r: 3.5, class: "now" }));
  return s;
}

// One list of test starts. First how hard it was, then the count, then every brain on the same starts with a bead for each.
const lower = (text) => text[0].toLowerCase() + text.slice(1), tally = (r) => `${r.passed} of ${r.done}${r.clean < r.passed ? `, ${r.clean} cleanly` : ""}`;
// A list whose cases come in kinds ("heavy 3", "tall 12"): a row per kind, a column for this brain, the round before if there is one,
// and the script it copied. One count for the whole list hides that a brain can do one kind completely and another not at all.
function kinds(list, columns) {
  const kind = (label) => label.replace(/[\s_-]*\d+$/, ""), names = [...new Set((list.cases ?? []).map(kind))];
  if (names.length < 2 || names.length > 12 || names.some((n) => !n || /\d/.test(n))) return null;
  const count = (row, name) => { const mine = list.cases.map((c, i) => kind(c) === name ? row.results[i] : null).filter((r) => r != null); return `${mine.filter((r) => r > 0).length} of ${mine.length}`; };
  return el("table", { className: "kinds" }, el("tr", {}, el("th", { textContent: "By kind of case" }), ...columns.map(([name]) => el("th", { textContent: name }))),
    ...names.map((n) => el("tr", {}, el("th", { scope: "row", textContent: n[0].toUpperCase() + n.slice(1) }), ...columns.map(([, row]) => el("td", { textContent: count(row, n) })))));
}

// How far the runs it learned from went in one setting: "(-60 to 60 mm there)", or the one value they all had.
function practised(t, key) {
  const f = fields(t.task).find((x) => x.key === key), all = (t.runs ?? []).map((r) => r.settings?.[key] ?? f?.default).filter((v) => typeof v === "number"); if (!f || !all.length || f.options) return "";
  const low = Math.min(...all), high = Math.max(...all), unit = f.unit ? " " + f.unit : ""; return low < high ? ` (${low} to ${high}${unit} there)` : ` (always ${low}${unit} there)`;
}

function scores(t, list) {
  const find = (w) => list.rows.find((r) => r.who === w), full = (r) => !!r && r.done === r.total, me = find("new"), blind = find("blind"), teacher = find("teacher");
  const rows = list.rows.filter((r) => r.done || r.who === "new"), middle = list.gaps ? [...list.gaps].sort((a, b) => a - b)[list.gaps.length >> 1] : null;
  const label = (key) => lower(fields(t.task).find((f) => f.key === key)?.label ?? key), never = list.outside?.keys?.map((k, i, all) => label(k) + (all.length > 3 ? "" : practised(t, k))) ?? list.outside?.settings?.map(lower) ?? [];      // the settings as the page calls them
  // Where only the place differs and the training went equally far to both sides, "farther" says it all.
  const ends = list.outside?.keys?.join() === "shift" ? (t.runs ?? []).map((r) => r.settings?.shift ?? 0) : [], far = ends.length ? Math.max(...ends.map(Math.abs)) : 0, even = ends.length && (list.cases ?? []).map(parseFloat).filter((x) => x > Math.max(...ends) || x < Math.min(...ends)).every((x) => Math.abs(x) > far);
  const trayHard = t.task === "tray" && t.body === "panda" && list.title === "Hard list";
  const hard = [
    list.flat ? "Every brain trained here and the script passed every start, so this list can't tell them apart." : "",
    list.easy ? `${blind.name} passed ${blind.passed} of ${blind.total} here without being told where the part is, so this list was easy.` : !list.flat && full(blind) ? `${blind.name}, told nothing about where the part is, passed ${blind.passed} of ${blind.total} here.` : "",
    !list.outside ? "" : list.outside.cases && even ? `${list.outside.cases === me.total ? `All ${me.total}` : `${list.outside.cases} of ${me.total}`} were moved farther than anything it learned from${far ? ` (at most ${far} mm)` : ""}.` : list.outside.cases ? `${list.outside.cases === me.total ? `All ${me.total} cases` : `${list.outside.cases} of ${me.total} cases`} go beyond what its training runs had: ${never.join(", ")}.` : "These starts lie between the ones it learned from, so a pass here says it fills in between starts it has seen.",
  ].filter(Boolean);
  const before = find("before"), earlier = full(me) && full(before) ? ` Round ${(t.round ?? 2) - 1} passed ${before.passed}.` : "";
  const draw = find("draw"), luck = full(me) && full(draw) ? `Trained a second time on the same runs it passed ${draw.passed}${draw.passed === me.passed ? " again" : `: that difference of ${Math.abs(draw.passed - me.passed)} is the luck in one training`}.` : "";
  const beside = !full(me) || !full(teacher) || list.level == null ? "" : (list.level ? `As good as the script it copied, which ${teacher.passed === me.passed ? "also " : ""}passed ${teacher.passed}.` : `Behind the script it copied, which passed ${teacher.passed}.`) + (list.everyone && full(find("half")) ? ` Trained on half as many runs it passed ${find("half").passed}.` : "");
  // Whether part of the score is memory: said in the open only if the starts nearer to what it learned from did better.
  const memory = full(me) && me.near && middle != null && list.memory != null ? `Of the half of these test starts that lie nearer, sideways, to a start it learned from, ${me.near[0]} of ${me.near[1]} passed. Of the farther half, ${me.far[0]} of ${me.far[1]}.` : "";
  const nearer = memory && list.memory;
  return el("section", { className: "tests" },
    el("h2", {}, list.title, info(list.title.toLowerCase(), () => [el("p", { textContent: list.about }),
      trayHard ? el("p", { textContent: "No block starts in the same spot as in the 50 sideways tests or the 50 mixed tests." }) : null, memory && !nearer ? el("p", { textContent: memory + " Had the nearer half passed 1 in 10 more, that would be a sign that it remembers its training starts." }) : null].filter(Boolean))),
    hard.length ? el("p", { className: "hardness", textContent: hard.join(" ") }) : null,
    full(me) ? el("div", { className: "score" }, el("div", { className: "verdict", textContent: `${me.passed} of ${me.total} passed` }),
      el("p", { textContent: [me.clean < me.passed ? `${me.clean} of them cleanly: at the first try, nothing dropped, at most ${catalog.slide ?? 5} mm slid in the hand.` : "", beside, earlier.trim(), luck].filter(Boolean).join(" ") })) : null,
    el("table", {}, ...rows.map((r) => el("tr", { className: r.who },
      el("th", { scope: "row", textContent: who(t, r) }),
      el("td", { className: "tally", textContent: r.done ? tally(r) : "" }),
      el("td", {}, el("div", { className: "beads" }, ...Array.from({ length: r.total }, (_, i) => { const className = `bead ${["bad", "rough", "good"][r.results[i]] ?? "none"}`, title = list.cases?.[i] ?? "";
        return r === me && teacher?.results?.[i] != null && r.results[i] != null ? el("i", { className: className + " plays", title: `${title}. Click to see it beside the script.`, onclick: (e) => beside_script(t, list, i, e.target.closest("section").querySelector(".watch")) }) : el("i", { className, title }); })))))),
    me.results && teacher?.results ? watch(t, list, me, teacher) : null,
    full(me) ? kinds(list, [[t.before ? `Round ${t.round}` : "This brain", me], ...full(before) ? [[`Round ${t.round - 1}`, before]] : [], ...full(teacher) ? [["The script it copied", teacher]] : []]) : null,
    nearer ? el("p", { textContent: memory + " The nearer half did clearly better. That is what remembering its training starts would look like; it can also mean those starts are easier." }) : null);
}

// Why did it fail where the script passed? A start of the list is run again with both and shown side by side. The dots of this brain's row do the
// same; they are too small for a finger, so the starts it missed and the script passed stand under the table too: a button each, a menu when there are many.
function watch(t, list, me, teacher) {
  const all = list.cases.map((label, i) => [label, i]), missed = all.filter(([, i]) => !me.results[i] && teacher.results[i]), box = el("div", { className: "watch" }), go = (i) => beside_script(t, list, i, box);
  const waits = all.some(([, i]) => i < me.results.length && !me.results[i] && teacher.results[i] == null);
  if (missed.length > 6) { const pick = el("select", { ariaLabel: "See a miss beside the script", onchange: () => pick.value && go(+pick.value) }, el("option", { value: "", textContent: "See a miss beside the script" }), ...missed.map(([label, i]) => el("option", { value: i, textContent: label }))); box.append(pick); }
  else if (missed.length) box.append(el("span", { textContent: "See a miss beside the script:" }), ...missed.map(([label, i]) => el("button", { type: "button", textContent: label.replace(/(\.\d*?)0+(?= )/, "$1").replace(". ", " "), onclick: () => go(i) })));
  box.append(el("span", { role: "status", textContent: waits && !missed.length ? "You can see a miss beside the script once the script has run that start too." : "" }));
  return box;
}
let playing = false;
async function beside_script(t, list, i, box) {
  if (playing) return;
  const say = box.querySelector("[role=status]"), ways = [...box.querySelectorAll("select,button")], at = location.hash; playing = true; for (const w of ways) w.disabled = true;
  say.replaceChildren(`Running “${list.cases[i]}” again, with this brain and with the script.`);
  try {
    const start = await api(`/api/trainings/${t.id}/${list.list}/${i}`), ran = await Promise.all(start.runs.map((r) => api("/api/run", { ...r.config, own: start.own })));
    if (location.hash !== at) return;      // they went elsewhere meanwhile; both runs are in Runs
    const href = `#/compare/${ran[0].id}/${ran[1].id}`, other = ran.map((r, k) => !!r.passed !== start.runs[k].passed);
    if (!other.some(Boolean)) { location.hash = href; return; }
    // Jig may have changed since the count: said before the films, or they would seem to contradict the score.
    say.replaceChildren(`Run again today, ${other.map((o, k) => o ? `${["this brain", "the script"][k]} ${ran[k].passed ? "passed" : "failed"}` : "").filter(Boolean).join(" and ")}. In the count it was the other way round. `, el("a", { href, textContent: "See both" }));
  } catch (e) { say.replaceChildren(e.message); }
  finally { playing = false; for (const w of ways) { w.disabled = false; if (w.matches("select")) w.value = ""; } }
}

// What the runs it learned from covered, in a sentence: the settings that differed among them, each from its lowest to its highest.
function covered(t) {
  const runs = t.runs ?? [], said = fields(t.task).map((f) => { const all = runs.map((r) => r.settings?.[f.key]).filter((v) => v != null), low = Math.min(...all), high = Math.max(...all); return all.length && low < high ? `${lower(f.label)} ${low} to ${high}${f.unit ? " " + f.unit : ""}` : ""; }).filter(Boolean);
  return runs.length ? said.length ? `Among them: ${said.join("; ")}. Everything else was the same in all of them.` : "They were all the same start." : "";
}

// The name somebody gives it is the one the Brain menu shows.
function named(host, t) {
  const h = el("h1", { textContent: t.name }), edit = el("button", { type: "button", className: "link", textContent: "Rename" });
  edit.onclick = () => {
    const box = el("input", { type: "text", value: t.name, maxLength: 40, ariaLabel: "Name of this brain" });
    let saved = false;
    const save = async (keep) => { if (saved) return; saved = true; const name = box.value.trim(); if (keep && name && name !== t.name) { await api("/api/trainings/name", { id: t.id, name }).catch(() => {}); if (catalog.brains[t.key]) catalog.brains[t.key].name = name; } one(host, t.id); };
    box.onkeydown = (e) => { if (e.key === "Enter") save(true); else if (e.key === "Escape") save(false); };
    box.onblur = () => save(true);
    h.replaceWith(box); edit.remove(); box.focus(); box.select();
  };
  return el("div", { className: "name" }, h, going(t) ? null : edit);
}

// A later round: the same runs and what the script showed where the round before failed. Starts the next one from a finished training.
function round(t) {
  const error = el("p", { className: "bad train-error", role: "alert" });
  const button = el("button", { type: "button", textContent: "Train again on what it failed", title: "Tries this brain on practice starts, lets the script show the ones it fails, and trains a new brain on all of them" });
  button.onclick = async () => {
    button.disabled = true; error.remove();
    try { location.hash = "#/training/" + (await api("/api/train", { round: t.id })).id; }
    catch (e) { error.textContent = e.message; button.closest(".top").after(error); button.disabled = false; }
  };
  return button;
}
function rounds(t) {
  if (!t.before) return "";
  const p = t.practice, n = t.round - 1;
  return p ? `Round ${t.round}: the ${t.count - t.added} runs of round ${n}, and ${t.added} more in which the script does what round ${n} failed. Round ${n} was tried on ${p.tried} practice starts, none of them a test start, and failed ${p.failed}; at ${p.failed - p.shown} of those the script fails too. `
    : `Round ${t.round}: the runs of round ${n}, and the script at every practice start that round fails. `;
}

function draw(host, t) {
  const live = going(t), busy = el("button", { type: "button", textContent: "Stop", onclick: (e) => { e.target.disabled = true; api("/api/trainings/stop", { id: t.id }).catch(() => {}); } });
  const remove = el("button", { type: "button", className: "danger", textContent: "Delete", onclick: async (e) => { e.target.disabled = true; try { await api("/api/trainings/delete", { id: t.id }); gone = t; location.hash = "#/training"; } catch (x) { e.target.disabled = false; } } });
  const from = t.source?.batch ? el("a", { href: "#/batch/" + t.source.batch, textContent: t.source.title || "a batch" }) : t.source?.round ? el("a", { href: "#/training/" + t.source.round, textContent: t.source.title }) : "runs picked one by one";
  const v = t.versus, against = v ? `Against round ${t.round - 1} it gained ${v.gains} of the ${v.of} test starts and lost ${v.losses}, so it ${v.better ? "is better" : "isn't shown to be better"}.` : "";
  const left_out = [t.same_as_test ? `${t.same_as_test} left out because they are test starts.` : "", t.changed?.length ? `${t.changed.length} left out because they came out differently when done again.` : ""].filter(Boolean).join(" ");
  host.replaceChildren(el("div", { className: "box open-training" },
    el("div", { className: "top" }, el("div", {}, named(host, t), el("div", { className: "dim", textContent: under(t) })),
      el("div", { className: "files" }, t.ready ? use(t) : null, t.can_round ? round(t) : null,
        t.ready ? download("Download brain", `/api/trainings/${t.id}.zip`, "Weights, training record and a Python example") : null, live ? busy : remove)),
    t.ready ? el("p", { className: "dim" }, "The ZIP includes the weights, the training record and a Python example that needs only NumPy.", info("taking it to another robot", () => el("p", { textContent: "It also learned the timing of its runs. In our test on five jobs, brains trained this way mostly failed when the arm moved at about half its pace." }))) : null,
    live ? el("p", { className: "dim", role: "status", textContent: [doing(t), left(t)].filter(Boolean).join(" · ") }) : null,
    live && t.total ? el("progress", { max: t.total, value: t.done ?? 0 }) : null,
    !live && t.state !== "done" ? el("p", { className: t.ready ? "dim" : "bad", role: "alert", textContent: t.why || "It ended before it was done." }) : null,
    against ? el("p", { className: "against-round" }, against, info("how a round is judged", () => el("p", { textContent: "A round is better if it gains at least five more test starts than it loses, over all the lists together. One training is one draw, so a smaller difference says nothing." }))) : null,
    (live || t.ready) && t.tests?.length && t.still ? el("p", { className: "still", textContent: t.still }) : null,
    (live || t.ready) && t.tests?.length ? el("p", { className: "dim tested", textContent: "Tested on starts it never trained on, fixed before it existed and the same for every brain. A green dot passed cleanly, a ringed one passed with trouble, a red one failed." }) : null,
    ...(live || t.ready ? t.tests ?? [] : []).map((list) => scores(t, list)),
    // Once there is a score it stands on top, and how the brain got there folds away under it.
    el("details", { className: "how learned", open: host.querySelector("details.learned")?.open ?? !t.tests?.length }, el("summary", { textContent: "How it learned" }),
      el("p", { className: "from" }, rounds(t), `${t.learned ?? t.count} runs that passed, from `, from, ".", left_out ? " " + left_out : "",
        " The runs are done again here to read every position and every move of the script, 50 times a second. The network sees positions from the simulator, no pictures."),
      t.curve?.length ? el("div", {}, el("h2", { textContent: "How far its moves are from the script's" }), curve(t.curve),
        el("p", { className: "dim", textContent: `On ${t.readings} readings from the runs it learned from. This says how well it copies them, not whether it does the job.` })) : null,
      el("p", { className: "from", textContent: covered(t) }),
      el("p", { className: "dim" }, `Made with Jig ${t.made_with?.jig ?? ""}, MuJoCo ${t.made_with?.mujoco ?? ""}. The runs are kept with the brain, so deleting them from the page changes nothing here. `,
        el("a", { href: "/api/trainings/" + t.id, download: `${t.id}.json`, textContent: "The whole record" }), ": every run with its settings, the curve and every test result.")),
    t.camera ? el("details", { className: "how camera", open: !!host.querySelector("details.camera")?.open }, el("summary", { textContent: "A model that works from camera pictures" }),
      el("p", { textContent: "Not trained from this page: it needs a strong graphics card. What it would take for this job:" }),
      ...t.camera.plans.map((m) => el("div", {}, el("b", { textContent: m.name }), el("ul", {}, ...m.lines.map((textContent) => el("li", { textContent }))))),
      t.camera.unknown ? el("p", { className: "dim", textContent: t.camera.unknown }) : null) : null));
}

async function one(host, id) {
  leave(); here = id;
  if (!host.querySelector(".open-training")) host.replaceChildren(bones("lines", 6));
  const step = async () => {
    let t;
    try { t = await api("/api/trainings/" + id); }
    catch (e) { if (here === id) host.replaceChildren(el("p", { className: "empty", textContent: e.status === 404 ? "This training is gone." : e.message })); return; }
    if (here !== id) return;
    if (!playing && !host.querySelector(".watch select:focus")) draw(host, t); else if (!going(t)) { timer = setTimeout(step, 1000); return; }
    if (going(t)) timer = setTimeout(step, 1000);
  };
  await step();
}

let gone;      // the training deleted just now, so it can be brought back
// On a card each number has its word beside it: on its own, 50 of 50 reads like more than it is.
function counted(list) {
  const row = (w) => list.rows.find((r) => r.who === w), full = (r) => !!r && r.done === r.total && r.total > 0, me = row("new"), teacher = row("teacher");
  if (!full(me)) return null;
  const blind = row("blind"), before = row("before"), draw = row("draw"), word = [full(before) ? `the round before ${before.passed}` : "", full(draw) && draw.passed !== me.passed ? `a second draw of the same runs ${draw.passed}` : "", !full(teacher) ? "" : list.everyone && full(row("half")) ? `trained on half as many runs ${row("half").passed}` : `the script it learned from gets ${teacher.passed}`, full(blind) && !list.everyone ? `Script, blind ${blind.passed}` : ""].filter(Boolean).join(", ");
  return el("div", { className: "counted" }, el("b", { textContent: `${list.title} ${me.passed} of ${me.total}` }), word ? `, ${word}` : "");
}
function card(t) {
  const live = going(t), good = t.ready || t.state === "done";
  return el("article", { className: "train-card" }, el("a", { className: "card", href: "#/training/" + t.id },
    el("div", { className: "card-line" }, el("b", { textContent: t.name })),
    el("div", { className: "dim", textContent: under(t) }),
    ...(good ? (t.tests ?? []).map(counted) : []),
    live ? el("div", { className: "dim", textContent: [doing(t), left(t)].filter(Boolean).join(" · ") }) : good ? null : el("div", { className: "dim", textContent: t.why })));
}

// Which jobs a brain can be trained for, as measured: so nobody waits for a training that can't work. One table for the robot most jobs
// were tried on, job by job; then, for a job tried on other robots too, one for those robots. What works comes first.
let unfolded;      // the page draws itself anew while a training runs: what somebody folded stays folded
function tried(rows) {
  if (!rows?.length) return null;
  const per = (key) => rows.reduce((m, r) => m.set(r[key], [...m.get(r[key]) ?? [], r]), new Map()), main = [...per("robot")].sort((x, y) => y[1].length - x[1].length)[0][0];
  const kind = (r) => r.works ? 0 : r.waits ? 1 : r.network != null ? 2 : 3;
  const says = [["good", "Works"], ["wait", "Worked once, a second count is due"], ["bad", "Not good enough"], ["none", "Can't be trained"]];
  // Both counts, because now and then the second comes out clearly differently, and either number alone would mislead.
  const count = (r, n, script, last) => el("td", { className: "can-n" }, n == null ? "" : `${n} of 20`, last && r.missed ? info("the failures", () => r.missed[0].toUpperCase() + r.missed.slice(1).replace(/\.?$/, ".")) : null, last && r.closed ? info("why it isn't offered", () => r.why) : null,
    n != null && r.script < 18 && script != null ? el("small", { className: "dim", textContent: `script ${script}` }) : null);
  const passed = (r) => r.network == null ? [el("td", { colSpan: 2 }, el("span", { className: "dim", textContent: r.reason.replace(/\.$/, "") }))] : [count(r, r.network, r.script, r.again?.network == null), count(r, r.again?.network, r.again?.script, r.again?.network != null)];
  const moved = (r) => r.network == null ? "" : r.moved ?? "", whole = (r) => moved(r) === "The whole thing";      // what lay elsewhere at a new start, read from the simulator (train.py)
  // Which MuJoCo a count is from: the usual one once under the table, another one beside its count.
  const counts = (list) => list.filter((r) => r.network != null && r.mujoco).map((r) => r.mujoco), usual = (list) => { const all = counts(list); return [...new Set(all)].sort((x, y) => all.filter((v) => v === y).length - all.filter((v) => v === x).length)[0]; };
  const version = (list) => { const most = usual(list); return most ? el("p", { className: "dim", textContent: `Counted in MuJoCo ${most}${counts(list).some((v) => v !== most) ? ", unless it says otherwise" : ""}.` }) : null; };
  // Which kind of runs a count learned from, said in the same way: most rows once under the table, the others in their row.
  const wide = (list) => { const all = list.filter((r) => r.network != null); return all.filter((r) => r.spread).length > all.length / 2; };
  const learned = (list) => wide(list) ? el("p", { className: "dim", textContent: `Learned from runs spread over the whole width${list.some((r) => r.network != null && !r.spread) ? ", unless it says otherwise" : ""}.` }) : null;
  // Where a brain can be trained, the line leads to a new job with that robot and that task: the runs to learn from are made there.
  const to = (r, text) => { const [task, ...body] = r.pair.split("-"); return r.works ? el("a", { href: `#/new?body=${body.join("-")}&task=${task}`, textContent: text }) : text; };
  const table = (list, head, name) => { const most = usual(list), kinds = new Set(list.map(moved).filter(Boolean)), where = kinds.size > 1, fresh = list.some((r) => r.again?.fresh); return el("table", { className: "can" }, el("thead", {}, el("tr", {}, el("th", { textContent: head }), el("th", {}, "1st count", info("the counts", () => `A network learned from 20 runs of the script, then did 20 new starts. That is the first number. The second comes from doing it again. ${fresh ? "The second time with other runs, other starts and other starting weights. A job is offered if the network and the script both passed at least 18 the first time, and the second time the network at least 15 and at most 3 fewer or more than the script." : "A job is offered if the network and the script passed at least 18 both times."}${list.some((r) => r.held?.[1] > 2) ? " Jobs that pass are trained a third and a fourth time by the rule of the second, and all four have to work." : ""}`)), el("th", { textContent: "2nd count" }),
    where ? el("th", { className: "can-where" }, "What moved", info("what moved", () => "What lay somewhere else at each new start. Where only the target moved, the count doesn't say whether the brain finds the thing it takes elsewhere. Where only what it takes moved, it doesn't say whether it finds the target elsewhere.")) : null)),
    el("tbody", {}, ...[...list].sort((x, y) => kind(x) - kind(y)).map((r) => { const [sign, word] = says[kind(r)]; return el("tr", {}, el("th", { scope: "row" }, el("i", { className: "can-" + sign, title: word, role: "img", ariaLabel: word }), el("span", {}, name(r), where && moved(r) && !whole(r) ? el("small", { className: "dim can-moved", textContent: `${moved(r)} moved` }) : null, r.closed ? el("small", { className: "dim", textContent: r.closed }) : null, r.held?.[1] > 2 && r.held[0] < r.held[1] ? el("small", { className: "dim", textContent: `Worked in ${r.held[0]} of ${r.held[1]} trainings` }) : null, r.network != null && !!r.spread !== wide(list) ? el("small", { className: "dim", textContent: r.spread ? "Learned from runs spread over the whole width" : "Learned from runs that leave out the edges" }) : null, r.network != null && r.mujoco && r.mujoco !== most ? el("small", { className: "dim", textContent: `Counted in MuJoCo ${r.mujoco}` }) : null)), ...passed(r), where ? el("td", { className: whole(r) ? "dim can-where" : "can-where", textContent: moved(r) }) : null); }))); };
  const same = (list) => { const [one, ...more] = new Set(list.map(moved).filter(Boolean)); return one && !more.length ? el("p", { className: "dim", textContent: `On every robot ${one[0].toLowerCase()}${one.slice(1)} moved. The rest always lay in the same spot.` }) : null; };
  const others = [...per("job")].map(([job, list]) => [job, list.filter((r) => r.robot !== main)]).filter(([, list]) => list.length), mine = rows.filter((r) => r.robot === main);
  return el("details", { className: "box tried", open: unfolded ?? innerWidth >= 700, ontoggle: (e) => { unfolded = e.target.open; } }, el("summary", {}, el("h2", { textContent: "What a brain can be trained for" }), el("span", { className: "dim", textContent: `${mine.filter((r) => r.works).length} jobs on the ${main}` })),
    el("div", { className: "can-key" }, ...[...new Set(rows.map(kind))].sort().map((k) => el("span", {}, el("i", { className: "can-" + says[k][0] }), says[k][1]))),
    el("div", { className: "can-two" }, el("section", {}, el("h3", { textContent: `On the ${main}` }), table(mine, "Job", (r) => to(r, r.job)), learned(mine), version(mine)),
      ...others.map(([job, list]) => el("section", {}, el("h3", { textContent: `${job}, on other robots` }), table(list, "Robot", (r) => to(r, r.robot)), same(list), learned(list), version(list)))));
}

// Does it get better with more runs? What was counted, each size trained twice, and what the rule fixed before the count says.
function more(m) {
  if (!m?.curves?.length) return null;
  const sizes = [...new Set(m.curves.flatMap((c) => c.points.map((p) => p.runs)))].sort((a, b) => a - b).reduce((l, n) => { const last = l.at(-1); if (last && n < last[0] * 1.1) last.push(n); else l.push([n]); return l; }, []), near = (c, l) => c.points.find((p) => l.includes(p.runs));      // 196 runs and 200 are one column
  const tidy = (x) => String(Math.round(x * 10) / 10);
  return el("section", { className: "box tried more-runs" }, el("h2", { textContent: "Does it get better with more runs?" }),
    el("p", { className: "dim", textContent: `Putting the block in the tray with the Franka Panda, on ${m.of} hard cases with a heavy, slippery, wide, tall or narrow part. Each size was trained twice, so there are two numbers. Counted on 2 January 2027, after the grip was corrected. The brains had learned from runs made before that.` }),
    el("div", { className: "scroll" }, el("table", {}, el("tr", {}, el("th", { textContent: "Runs it learned from" }), ...m.curves.map((c) => el("th", { textContent: c.name }))),
      ...sizes.map((l) => el("tr", {}, el("th", { scope: "row", textContent: l.join(" or ") }), ...m.curves.map((c) => el("td", { textContent: near(c, l) ? near(c, l).passed.join(" and ") : "Not counted" })))))),
    ...m.curves.map((c) => el("p", {}, el("b", { textContent: `${c.name}: ${c.helps ? "yes" : "no clear gain"}. ` }),
      `On average ${tidy(c.first)} with the fewest runs and ${tidy(c.last)} with the most. Two trainings of one size differ by up to ${c.spread}${c.spread > c.step ? `, more than any step between sizes (${tidy(c.step)} at most)` : ""}.`)),
    el("p", { className: "dim", textContent: "A gain means at least 10 more passes on average with the most runs than with the fewest, and no step that loses more than 5. The network reads positions only, not a part's weight or friction." }));
}

async function index(host) {
  leave(); here = "all";
  if (!host.querySelector(".train-cards")) host.replaceChildren(bones("cards", 4));
  const step = async () => {
    let all;
    try { all = await api("/api/trainings"); }
    catch (e) { if (here === "all") host.replaceChildren(el("p", { className: "empty", role: "alert", textContent: e.message })); return; }
    if (here !== "all") return;
    const undo = gone ? el("div", { className: "undo" }, el("span", { textContent: `Deleted ${gone.name}` }), el("button", { type: "button", className: "link", textContent: "Undo", onclick: async () => { await api("/api/trainings/restore", { id: gone.id }).catch(() => {}); gone = null; index(host); } })) : null;
    const kept = all.trainings.filter((t) => going(t) || t.ready || t.state === "done"), ended = all.trainings.filter((t) => !kept.includes(t)), open = !!host.querySelector("details.ended")?.open;
    host.replaceChildren(...[undo, el("p", { className: "begin" }, "Open a ", el("a", { href: "#/batches", textContent: "batch" }), " of runs that passed and press Train."),
      kept.length ? el("div", { className: "cards train-cards" }, ...kept.map(card)) : null,
      tried(all.tried), more(all.more),
      ended.length ? el("details", { className: "ended", open }, el("summary", { textContent: `${ended.length} that ${ended.length === 1 ? "was" : "were"} stopped or broke off` }), el("div", { className: "cards train-cards" }, ...ended.map(card))) : null].filter(Boolean));
    if (all.trainings.some(going)) timer = setTimeout(step, 2000);
  };
  await step();
}

// Train a brain from runs that passed: a whole batch, or runs picked one by one on the Runs page. The button is there only where
// that can work (one job, one robot, one script, enough passes, a job the network was measured to learn), and says how many runs it takes.
let works;
// What these runs don't show the brain, each only where it is true: test starts farther out than any of them, with a button that runs 20 over the full
// width, and a thing that always lies in the same spot. The button needs one clear setup: nothing may differ between the runs but the place, and no lines of somebody's own.
function reach(good, plan, own) {
  const at = good.map((r) => r.config.settings?.shift ?? 0), low = Math.min(...at), high = Math.max(...at), out = (plan.starts ?? []).filter((x) => x < low || x > high).length, said = [];
  if (out) {
    const rest = ({ seed, settings: { shift, ...settings }, ...config }) => JSON.stringify([config, settings]), same = !own && good.every((r) => !r.own && rest(r.config) === rest(good[0].config));
    const wide = plan.wide, there = low <= 11 - wide && high >= wide - 11;      // 20 starts over the full width lie 10 to 11 mm apart: a batch like that, with its outermost run failed, isn't offered again
    const where = low === high ? "These runs all start in the same spot." : low === -high ? `These runs start between ${high} mm left and ${high} mm right.` : `These runs start between ${low} and ${high} mm from the usual spot.`;
    const go = el("button", { type: "button", textContent: `Run 20 from ${wide} mm left to ${wide} mm right`, onclick: async () => {
      go.disabled = true;
      try { const { seed, ...config } = good[0].config; location.hash = "#/batch/" + (await api("/api/batch", { ...config, settings: { ...config.settings, shift: wide }, count: 20 })).id; }
      catch (e) { go.disabled = false; go.textContent = e.message; }
    } });
    const all = plan.starts.length, count = out === all ? `All ${all} test starts lie` : out === 1 ? `One of the ${all} test starts lies` : `${out} of the ${all} test starts lie`;
    said.push(el("div", { className: "reach" }, el("p", { textContent: `${where} ${count} ${low === high ? "elsewhere" : "farther out"}.` }), same && wide && !there ? go : null));
  }
  if (plan.spot && good.every((r) => (r.config.settings?.taken ?? 0) === (good[0].config.settings?.taken ?? 0))) said.push(el("p", { textContent: plan.spot }));
  return said;
}
function trainOn(good, ask, fits, where, own) {
  const pair = good.length ? `${good[0].config.task}-${good[0].config.body}` : "", one = (k) => good.every((r) => r.config[k] === good[0].config[k]);
  const button = el("button", { type: "button", textContent: `Train on ${good.length} runs`, hidden: true, title: "A small network learns to copy the runs that passed" });
  const error = el("p", { className: "bad train-error", role: "alert" });
  (works ??= api("/api/trainings").catch(() => null)).then((all) => {
    const could = all && fits && good.length >= all.least && ["task", "body", "brain"].every(one) && !good.some((r) => r.config.sim);
    button.hidden = !could || !all.works[pair];
    // Where everything fits but the job: say in one line why there is no button.
    const why = could && all.tried?.find((r) => r.pair === pair)?.why, beside = button.closest(where) ?? button;
    beside.parentElement?.querySelectorAll(":scope > .train-closed").forEach((e) => e.remove());
    if (why) beside.after(el("p", { className: "dim train-closed", textContent: why }));
  });
  // What a press sets going, said before it goes: a visitor got 250 test runs without a word. The times are the quickest it has gone here, not a guess
  // of how long the wait for a free place will be (train.py: ahead). Without numbers it starts at once, as before.
  const min = (s) => { const m = Math.floor(s / 60); return m ? `${m} minute${m === 1 ? "" : "s"}` : `${Math.max(10, Math.floor(s / 10) * 10)} seconds`; };      // "at least" is rounded down
  button.onclick = async () => {
    const plan = (await works)?.ahead?.[pair], more = (plan?.each ?? 0) * (good.length - 20); error.remove();
    if (!plan?.tests) return start();
    const follow = `Up to ${plan.tests} test runs follow: ${plan.cases} for its own score, the rest to compare it with other brains.`;
    const say = el("div", { className: "train-ahead", role: "group", ariaLabel: "What training sets going" }, plan.note ? el("p", { textContent: plan.note }) : null, ...reach(good, plan, own),
      el("p", {}, ...plan.first == null ? [follow] : [`The score takes at least ${min(plan.first + more)}, everything together at least ${min(plan.all + more)}, longer when the computer is busy.`, info("the test runs", () => el("p", { textContent: follow }))]));
    const yes = el("button", { type: "button", className: "main", textContent: "Start training", onclick: () => { say.remove(); start(); } });
    say.append(el("div", {}, yes, el("button", { type: "button", className: "link", textContent: "Not now", onclick: () => { say.remove(); button.disabled = false; button.focus(); } })));
    button.disabled = true; (button.closest(where) ?? button).after(say); yes.focus();
  };
  const start = async () => {
    button.disabled = true;
    try { location.hash = "#/training/" + (await api("/api/train", ask)).id; }
    catch (e) { error.textContent = e.message; (button.closest(where) ?? button).after(error); button.disabled = false; }
  };
  return button;
}
export const trainButton = (b, done) => trainOn(done.filter((r) => r.passed), { batch: b.id }, b.kind === "many", ".top", b.config.own);
export const trainRuns = (picked) => trainOn(picked, { runs: picked.map((r) => r.id) }, picked.every((r) => r.passed), "div");
