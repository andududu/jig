// Two runs next to each other, playing in step.
import { download, keep, sheet, api, el, forceOf, hasPart, PART, part, trouble, fields, GONE, gone, got, happened, idle, known, named, robotBeside, old, older, setTo, unknocked, word } from "./ui.js";
import { filmButton, Player } from "./player.js";
import { chart, lines } from "./chart.js";

let host, player, heads, facts, curves, open = "";
export async function show(place, a, b) {
  host = place;
  if (!player) {
    const box = el("div"); heads = el("div", { className: "heads" }); facts = el("div", { className: "box wide" }); curves = el("div", { className: "box curves" });
    host.replaceChildren(heads, box, curves, facts);      // the placeholders go
    player = new Player(box, 2);
    player.ontime = (now) => { for (const f of curves.children) f.at(now); };
  }
  if (open === a + b) return player;
  open = ""; player.busy.textContent = "Loading"; player.busy.hidden = false;
  try {
    const two = await Promise.all([a, b].map((id) => api("/api/runs/" + id)));
    if (two.some(gone)) throw new Error(GONE);
    player.root.hidden = facts.hidden = false;
    heads.replaceChildren(...two.map((r, i) => el("div", {}, el("span", { className: "tag", textContent: "AB"[i] }), " ", word(r), " ", el("a", { href: "#" + r.id, textContent: named(r.config, "task") }), el("div", { className: "dim", textContent: (r.why && !r.passed ? happened(r).say : r.why) || trouble(r) || `${robotBeside(r.config, two[1 - i].config)}, ${named(r.config, "brain").toLowerCase()}` }), older(two[0]) !== older(two[1]) && old(r) ? el("div", { className: "dim", textContent: older(r).short }) : null)));
    facts.replaceChildren(el("p", { className: "files" }, el("a", { className: "btn", href: `#/film/${a}/${b}`, textContent: "Show big", title: "The two films alone, to send to somebody" }), " ", filmButton(player, two, `${named(two[0].config, "task")}, two runs`, two.map((r, i) => { const [x, y] = [r, two[1 - i]].map((q) => named(q.config, "brain")); return x !== y ? x : r.title ?? x; })),
      download("CSV", () => keep("comparison.csv", sheet(two), "text/csv"), "One row per run"),
      download("JSON", () => keep("comparison.json", JSON.stringify(two), "application/json"), "Whole runs, with every reading")), table(two));
    curves.hidden = true;
    await player.load(...two);      // curves only once the robots are there, or an early click on them is lost
    const list = two[0].config.task === two[1].config.task ? lines(two) : [];
    curves.hidden = !list.length; curves.replaceChildren(...list.map((c) => chart(c, two, (t) => player.seek(t))));
    open = a + b;
  } catch (e) { heads.replaceChildren(el("p", { className: "bad", textContent: e.status === 404 ? "One of these runs is gone." : e.message })); facts.replaceChildren(); curves.replaceChildren(); player.root.hidden = facts.hidden = curves.hidden = true; }
  finally { player.busy.hidden = true; }
  return player;
}
export function table(two) {
  const row = (label, cells) => el("tr", { className: String(cells[0]) !== String(cells[1]) ? "differs" : "" }, el("th", { textContent: label, scope: "row" }), ...cells.map((c) => el("td", { textContent: c })));
  const head = (label) => el("tr", { className: "part" }, el("th", { textContent: label, colSpan: 3 }));
  const keyed = (list) => { const m = new Map(); two.forEach((r, i) => list(r).forEach(([label, value]) => m.set(label, Object.assign(m.get(label) ?? ["", ""], { [i]: value })))); return [...m].map(([k, v]) => row(k, v)); };
  return el("table", { className: "facts" }, el("tr", {}, el("th"), ...["A", "B"].map((t) => el("td", {}, el("span", { className: "tag", textContent: t })))),
    row("Robot", two.map((r, i) => robotBeside(r.config, two[1 - i].config))), row("Brain", two.map((r) => named(r.config, "brain"))), row("Task", two.map((r) => named(r.config, "task"))),
    ...two.some((r) => r.config.sim) ? [row("Simulator", two.map((r) => named({ sim: r.config.sim ?? "mujoco" }, "sim")))] : [],
    ...two.some((r) => r.config.force) ? [row("Grip force", two.map((r) => forceOf(r.config) ? `${forceOf(r.config)} N` : ""))] : [],
    head("Settings"), ...keyed((r) => known(r.config) ? [...hasPart(r.config.task) ? [["Part", part(r.config)]] : [], ...fields(r.config.task).filter((f) => !idle(f.key, r.config.settings) && !(hasPart(r.config.task) && PART.includes(f.key))).map((f) => [f.label, setTo(f, r.config.settings[f.key] ?? f.default)])] : Object.entries(r.config.settings)),
    head("Measured"), ...keyed((r) => r.checks.map((c) => [c.own ? `${c.label}, own rule: ${c.need}` : c.label, `${got(c)}${c.passed ? "" : ", failed"}`])), row("Length", two.map((r) => `${r.seconds} s`)), row("Tries", two.map((r) => r.cause === "gave_up" && r.seconds < 1.5 ? "none, stopped before the start" : r.tries)), ...two.some((r) => r.drops != null) ? [row("Dropped it", two.map((r) => r.drops == null ? "" : r.drops ? `${r.drops}×` : "no"))] : [],
    ...[["table", "Pressed on the table"], ["itself", "Pressed against its own body"]].filter(([k]) => two.some((r) => r.pressed?.[k])).map(([k, label]) => row(label, two.map((r) => r.pressed ? `${r.pressed[k]} N` : ""))),
    ...two.some((r) => r.knocked !== undefined) ? [row("Knock came", two.map((r) => r.knocked === undefined ? "" : unknocked(r) ? "never, the run was over first" : `at ${r.knocked} s`))] : []);
}
