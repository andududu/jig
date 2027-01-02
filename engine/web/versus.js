// Two batches of one job. With the same starts (two brains, two hands) one column is one start; otherwise each side keeps its own.
import { batchFiles, api, beside, catalog, changed, download, el, fields, gone, inSim, keep, named, neatly, old, olds, rules, saying, trouble, varying } from "./ui.js";
import { identify, loadingBatch, playDot, portraits, replayPanel } from "./chart.js";
import { outcome } from "./dots.js";
import { info } from "./info.js";
import { identity, jobTitle, reportButton, twoReport } from "./report.js";
import { differences } from "./file-notes.js";

let timer, here = "";
export const reused = new Set();      // batches that were there already when somebody asked for the comparison
export function leave() { clearTimeout(timer); here = ""; }
const going = (b) => ["waiting", "running"].includes(b.state), ran = (r) => r && "passed" in r;
// The same start: everything but the brain is equal.
const start = (c) => JSON.stringify([c.body, c.force ?? 0, c.task, c.sim ?? "mujoco", c.seed, fields(c.task).map((f) => c.settings[f.key] ?? f.default)]);
// The same start for whatever stands there: the hand, the grip force and the brain may differ.
const spot = (c) => JSON.stringify([c.task, c.seed, fields(c.task).map((f) => c.settings[f.key] ?? f.default)]);
const signed = (n) => (n > 0 ? "+" : n < 0 ? "−" : "") + Math.abs(n);
// How likely a split at least this uneven is if both brains were equally good (exact, both ways). Only used to say "could be chance":
// the starts lie next to each other, so they are not independent enough to claim the opposite.
function chance(a, b) {
  const n = a + b; let sum = 0, one = 0.5 ** n;
  for (let k = 0; k <= Math.min(a, b); k++) { sum += one; one *= (n - k) / (k + 1); }
  return Math.min(1, 2 * sum);
}

// A batch of another brain with the same starts, if somebody already ran one. Newest first. Not one from before drops were counted.
export async function match(b, brain) {
  const same = (c) => JSON.stringify(c.survive ?? 0) === JSON.stringify(b.config.survive ?? 0) && rules(c.own) === rules(b.config.own) && start({ ...c, seed: 0 }) === start({ ...b.config, seed: 0 });
  for (const x of await api("/api/batches")) {
    if (x.kind !== "many" || x.config.brain !== brain || x.total !== b.runs.length || !["done", "running", "waiting"].includes(x.state) || !same(x.config)) continue;
    const full = await api("/api/batches/" + x.id).catch(() => null), first = full?.runs.find(ran);
    if (full && (!first || !old(first) && (first.drops != null || b.runs.find(ran)?.drops == null)) && full.runs.every((r, i) => start(r.config) === start(b.runs[i].config))) return x.id;
  }
}

export async function show(host, a, b, watch) {
  leave(); const mine = here = a + " " + b;
  loadingBatch(host, "pair");
  const step = async () => {
    let two;
    try { two = await Promise.all([a, b].map((id) => api("/api/batches/" + id))); }
    catch (e) { if (here === mine) host.replaceChildren(el("p", { className: "empty", textContent: e.status === 404 ? "One of these batches is gone. It may have been cut off by a restart." : e.message })); return; }
    if (here !== mine) return;
    draw(host, two, watch);
    if (two.some(going)) timer = setTimeout(step, 1000);
  };
  await step();
}

// Starts the unfinished one again with the same runs and puts the new one in its place.
function redo(two, i) {
  const b = two[i], e = el("button", { type: "button", className: "link", textContent: `Run all ${b.runs.length} again` });
  e.onclick = async () => { e.disabled = true; try { const { told, ...config } = b.config, id = (await api("/api/batch", { ...config, count: b.runs.length, like: b.id })).id, ids = two.map((x) => x.id); ids[i] = id; location.hash = `#/batch/${ids[0]}/with/${ids[1]}`; } catch (x) { e.disabled = false; e.textContent = x.message; } };
  return e;
}
function draw(host, two, watch) {
  const [A, B] = two, apart = differences(two.map(identity)), names = two.map((b, i) => apart[i] === b.id ? new Date(b.at * 1000).toLocaleString("en-GB", { day: "numeric", month: "short", hour: "2-digit", minute: "2-digit" }) : apart[i]), other = new Map(B.runs.map((r) => [spot(r.config), r]));
  // What differs from start to start: the ranges it was drawn from, or else where the object lies.
  const moves = (b) => varying(b.config).filter((f) => b.config.survive ? b.config.survive[f.key] : f.key === "shift"), order = (vary) => (x, y) => { for (const f of vary) { const d = x.config.settings[f.key] - y.config.settings[f.key]; if (d) return d; } return 0; };
  const wide = A.config.survive, vary = moves(A), rows = A.runs.map((r) => [r, other.get(spot(r.config))]).filter(([, r]) => r).sort(([x], [y]) => order(vary)(x, y));
  if (!rows.length) return apartFrom(host, two, names, moves, order);
  const both = rows.filter((r) => r.every(ran)), only = [0, 1].map((i) => both.filter((r) => r[i].passed && !r[1 - i].passed).length), differ = only[0] + only[1];
  const label = wide ? vary.map((f) => f.label).join(", ") : "Moved";
  const value = (r) => wide ? vary.map((f) => saying(f, r.config.settings[f.key])).join(", ") : signed(r.config.settings.shift) + " mm";
  const guide = "Pick a dot to replay or repeat that run.";
  const hint = el("div", { className: "dim dot-read", textContent: guide });
  const row = (i) => {
    const all = rows.map((r) => r[i]).filter(ran), good = all.filter((r) => r.passed).length, left = rows.length - all.length;
    const facts = [A.config.brain === B.config.brain ? "" : catalog.brains[two[i].config.brain]?.about?.split(/ Passed \d/)[0], good ? neatly(all) : "",
      reused.has(two[i].id) ? "Saved " + new Date(two[i].at * 1000).toLocaleString() : ""]
      .filter(Boolean);
    return el("div", { className: "brain-row" },
      el("div", { className: "brain-label" }, el("a", { href: "#/batch/" + two[i].id, textContent: names[i] }), facts.length ? info(names[i], () => facts.map((textContent) => el("p", { textContent }))) : null,
        el("b", { textContent: all.length ? `${good}/${all.length}` : going(two[i]) ? "" : "No results" })),
      going(two[i]) ? el("div", { className: "dim", role: "status", textContent: two[i].state === "waiting" ? "Waiting for another batch to finish" : `Running, ${all.length} of ${rows.length} done` })
        : left ? el("div", { className: "silent", textContent: `${left} not run and not counted. ${{ late: "It ran out of time, the computer was busy.", stopped: "It was stopped.", broken: "It broke off." }[two[i].state] ?? ""} ` }, two[i].state === "done" ? null : redo(two, i)) : null,
      ...olds(all).map((o) => el("div", { className: "dim", textContent: o.short })),
      ...beside(all).map((textContent) => el("div", { className: "dim", textContent })),
      el("div", { className: "brain-strip" }, ...rows.map((pair, n) => {
        const r = pair[i], settings = vary.map((f) => f.label + " " + saying(f, r.config.settings[f.key])).join(" · ");
        const dot = el("button", { type: "button", disabled: !ran(r) || gone(r),
          onclick: () => playDot(two[i], r, names[i] + " · " + settings) }, el("i", { className: "bead " + outcome(r) }));
        identify(dot, two[i], r, settings, names[i]);
        dot.onfocus = dot.onpointerenter = () => highlight(n);
        dot.onblur = dot.onpointerleave = () => highlight(-1);
        return dot;
      })));
  };
  const strips = el("div", { className: "brain-pair" }, row(0), row(1));
  function highlight(n) {
    for (const strip of strips.querySelectorAll(".brain-strip")) {
      strip.querySelector(".over")?.classList.remove("over");
      strip.children[n]?.classList.add("over");
    }
  }
  const cell = (r) => {
    if (!ran(r)) return el("td", { className: "dim", textContent: r.unanswered ? "No answer" : r.error ? "Broke off" : "Not run yet" });
    return el("td", {}, el("button", { type: "button", className: `link ${r.passed ? "good" : "bad"}`, disabled: gone(r), textContent: r.passed ? "Passed" : "Failed", onclick: () => watch({ ...r, own: A.config.own }) }), r.why || trouble(r) ? el("span", { className: "dim", textContent: (r.why || trouble(r)).split(". ")[0].replace(/\.$/, "") }) : null);
  };
  const said = !both.length ? "" : differ === rows.length && only.includes(0) ? `Only “${names[only[0] ? 0 : 1]}” passed on every start.` : !differ ? `The same result on ${both.length === rows.length ? "every start" : `all ${both.length} starts so far`}.`
    : only.includes(0) ? `“${names[only[0] ? 0 : 1]}” passed on ${differ} ${differ === 1 ? "start" : "starts"} where “${names[only[0] ? 1 : 0]}” failed${both.length > differ ? `, never the other way round. On the other ${both.length - differ} both came out the same` : ""}.${two.some(going) || chance(...only) < 0.05 ? "" : " With this few, that could be chance."}`
    : `On ${differ} of ${both.length} starts only one of them passed: ${only[0]} times “${names[0]}”, ${only[1]} times “${names[1]}”. ${two.some(going) || chance(...only) < 0.05 ? "" : "With this few, that could be chance."}`;
  const under = [A.config.body === B.config.body ? named(A.config, "body") : "", ...changed(A.config, !!A.config.survive), ...A.config.own ? ["with the job file's own rules"] : []].filter(Boolean).join(" · ");
  const focus = document.activeElement?.dataset.run;
  const details = el("details", { open: !!host.querySelector(".all-starts[open]"), className: "all-starts" },
    el("summary", { textContent: "Every start" }),
    el("table", { className: "versus" }, el("thead", {}, el("tr", {}, ...[label, ...names].map((textContent) => el("th", { textContent })))),
      el("tbody", {}, ...rows.map(([x, y]) => el("tr", { className: ran(x) && ran(y) && x.passed !== y.passed ? "differs" : "" },
        el("th", { scope: "row", textContent: value(x) }), cell(x), cell(y))))));
  host.replaceChildren(el("div", { className: "box open-batch" },
    el("div", { className: "top" }, el("div", { className: "batch-title" }, portraits(A.config),
      el("div", {}, el("h1", { textContent: [...new Set(two.map((b) => jobTitle(b.config)))].join(" / ") + inSim(A.config) }), el("div", { className: "dim", textContent: under }))),
  el("div", { className: "files" }, ...batchFiles(two, A.config.task + "-two-batches"),
    both.length && !two.some(going) ? reportButton(() => twoReport(two, { rows, names, said, under, start: value, label })) : null)),
    el("div", { className: "batch-layout duel" },
      el("div", { className: "distribution" }, strips, hint,
        el("div", { className: "ends" }, el("span", { textContent: value(rows[0][0]) }),
          el("b", { textContent: label }), el("span", { textContent: value(rows.at(-1)[0]) }))),
      el("div", { className: "watch-run" }, replayPanel, el("div", { className: "results" },
        el("p", { textContent: said }), el("p", { className: "dim", textContent: "Each column is the same start for both." })))), details));
  if (focus) host.querySelector(`[data-run="${CSS.escape(focus)}"]`)?.focus({ preventScroll: true });
}
// Other starts on each side: nothing can be paired, so each keeps its own dots and only the totals stand beside each other.
function apartFrom(host, two, names, moves, order) {
  const side = (b, i) => {
    const vary = moves(b), runs = [...b.runs].sort(order(vary)), all = runs.filter(ran), good = all.filter((r) => r.passed).length, at = (r) => vary.map((f) => `${f.label} ${saying(f, r.config.settings[f.key])}`).join(" · ");
    return el("div", { className: "brain-row" }, el("div", { className: "brain-label" }, el("a", { href: "#/batch/" + b.id, textContent: names[i] }), el("b", { textContent: all.length ? `${good}/${all.length}` : going(b) ? "" : "No results" })),
      el("div", { className: "dim", textContent: changed(b.config, !!b.config.survive).join(" · ") }), going(b) ? el("div", { className: "dim", role: "status", textContent: `Running, ${all.length} of ${runs.length} done` }) : all.length < runs.length ? el("div", { className: "silent", textContent: `${runs.length - all.length} not run and not counted.` }) : null,
      el("div", { className: "brain-strip" }, ...runs.map((r) => { const dot = el("button", { type: "button", disabled: !ran(r) || gone(r), onclick: () => playDot(b, r, `${names[i]} · ${at(r)}`) }, el("i", { className: "bead " + outcome(r) })); identify(dot, b, r, at(r), names[i]); return dot; })),
      el("div", { className: "ends" }, el("span", { textContent: runs.length ? at(runs[0]) : "" }), el("span", { textContent: runs.length > 1 ? at(runs.at(-1)) : "" })));
  };
  host.replaceChildren(el("div", { className: "box open-batch" },
    el("div", { className: "top" }, el("div", { className: "batch-title" }, portraits(two[0].config), el("div", {}, el("h1", { textContent: [...new Set(two.map((b) => jobTitle(b.config)))].join(" / ") }), el("div", { className: "dim", textContent: "Each side had its own starts, so only the totals can be compared." }))),
      el("div", { className: "files" }, ...batchFiles(two, two[0].config.task + "-two-batches"), two.every((b) => b.runs.some(ran)) && !two.some(going) ? reportButton(() => twoReport(two)) : null)),
    el("div", { className: "batch-layout duel" }, el("div", { className: "distribution" }, el("div", { className: "brain-pair" }, ...two.map(side)), el("div", { className: "dim", textContent: "Pick a dot to replay or repeat that run." })), el("div", { className: "watch-run" }, replayPanel))));
}
