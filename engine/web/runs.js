// The Runs page: every saved run in a table.
import { exportRow, ago, api, catalog, changed, corrected, download, el, gone as left, keep, LISTS, named, older, ruled, sheet, trouble, when, word } from "./ui.js";
import { portraits } from "./chart.js";
import { menu } from "./menu.js";
import "./dots.js";

if (!document.querySelector('link[href="cards.css"]')) document.head.append(el("link", { rel: "stylesheet", href: "cards.css" }));

const title = (r) => r.title || named(r.config, "task");
const COLUMNS = [["title", "Run", title], ["result", "Result", (r) => +r.passed], ["task", "Task", (r) => named(r.config, "task")], ["body", "Robot", (r) => named(r.config, "body")],
  ["brain", "Brain", (r) => named(r.config, "brain")], ["settings", "Settings", (r) => changed(r.config).length], ["seconds", "Length", (r) => r.seconds], ["at", "When", (r) => r.id]];
const AWAY = "Not on Jig right now";      // the robot
const picked = new Set();
let runs = [], sort = "at", down = true, shown = 100, reload, gone = [];
const at = (r) => r.at ? new Date(r.at * 1000) : when(r.id);
const text = (r) => [title(r), ...["task", "body", "brain", "sim"].map((k) => named(r.config, k)), ...changed(r.config), ...ruled(r), r.why, r.id, older(r)?.short ?? ""].join(" ").toLowerCase();

const search = el("input", { type: "search", placeholder: "Search", ariaLabel: "Search runs" });
const menus = Object.fromEntries([["result", "Any result"], ["task", "Any task"], ["body", "Any robot"], ["brain", "Any brain"], ["sim", "Any simulator"]].map(([k, any]) => [k, el("select", { ariaLabel: any }, el("option", { value: "", textContent: any }))]));
menus.result.append(el("option", { value: "passed", textContent: "Passed" }), el("option", { value: "failed", textContent: "Failed" }));
for (const k of ["task", "body", "brain", "sim"]) for (const [key, v] of Object.entries(catalog[LISTS[k]] ?? {})) menus[k].append(el("option", { value: key, textContent: v.name }));
menus.sim.hidden = !catalog.sims;
const tools = el("div", { className: "tools" }), body = el("tbody"), all = el("input", { type: "checkbox", ariaLabel: "Select all" });
const mobileSort = el("select", { ariaLabel: "Sort runs" }, ...COLUMNS.map(([value, label]) => el("option", { value, textContent: "Sort by " + label.toLowerCase() })));
const direction = el("button", { type: "button", onclick: () => order(sort) });
const mobileAll = el("input", { type: "checkbox", onchange: () => all.click() });
function order(key) {
  down = sort === key ? !down : key === "at";
  sort = key; draw();
}
const heads = COLUMNS.map(([key, label]) => el("th", { className: "c-" + key }, el("button", { type: "button", textContent: label, onclick: () => order(key) })));
const table = el("table", { id: "table" }, el("thead", {}, el("tr", {}, el("th", { className: "c-pick" }, all), el("th", { className: "c-face" }), ...heads)), body);
const more = el("button", { type: "button", hidden: true, onclick: () => { shown += 200; draw(); } }), empty = el("p", { className: "empty", hidden: true });
const undo = el("p", { className: "undo", role: "status", hidden: true });

export function setup(host, refresh) {
  reload = refresh;
  host.replaceChildren(el("div", { className: "filters" }, search, ...Object.values(menus)), tools, undo,
    el("div", { className: "phone-sort" }, el("label", {}, mobileAll, "All"), mobileSort, direction), table, empty, more);
  // Keep the real filters and headings in place during the first runs request.
  // Later refreshes leave the old rows visible until the replacement is ready.
  if (!host.hidden) {
    host.inert = true;
    host.setAttribute("aria-busy", "true");
    toolbar([]);
    mobileSort.value = sort;
    direction.textContent = "↓";
    const bar = () => el("i", { className: "bone" });
    body.replaceChildren(...Array.from({ length: 18 }, () =>
      el("tr", { className: "pending-row", ariaHidden: "true" },
        el("td", { className: "c-pick" }, bar()), el("td", { className: "c-face" }, el("span", { className: "portraits" }, bar(), bar())),
        ...COLUMNS.map(([key]) => el("td", { className: "c-" + key }, bar())))));
  }
  menu(mobileSort);
  mobileSort.onchange = () => order(mobileSort.value);
  for (const m of Object.values(menus)) menu(m, { skip: (o) => o.hidden });
  search.oninput = () => { shown = 100; address(); draw(); };
  for (const m of Object.values(menus)) m.onchange = search.oninput;
  all.onchange = () => { for (const r of matching()) all.checked ? picked.add(r.id) : picked.delete(r.id); draw(); };
}
// Filters live in the address, so a filtered list can be bookmarked or sent on.
function address() {
  const q = new URLSearchParams(Object.entries({ q: search.value.trim(), ...Object.fromEntries(Object.entries(menus).map(([k, m]) => [k, m.value])) }).filter(([, v]) => v));
  history.replaceState(null, "", "#/runs" + (q.size ? "?" + q : ""));
}
export function show(list, query = "") {
  const host = table.closest("main");
  host.inert = false;
  host.removeAttribute("aria-busy");
  runs = list;
  for (const k of ["task", "body", "brain"]) for (const r of runs) if (![...menus[k].options].some((o) => o.value === r.config[k])) menus[k].append(el("option", { value: r.config[k], textContent: named(r.config, k) }));
  const q = new URLSearchParams(query);
  search.value = q.get("q") ?? ""; for (const k in menus) menus[k].value = q.get(k) ?? "";
  for (const id of picked) if (!runs.some((r) => r.id === id)) picked.delete(id);
  draw();
}
function matching() {
  const words = search.value.toLowerCase().split(/\s+/).filter(Boolean), value = COLUMNS.find(([k]) => k === sort)[2];
  return runs.filter((r) => (!menus.result.value || r.passed === (menus.result.value === "passed"))
    && ["task", "body", "brain"].every((k) => !menus[k].value || r.config[k] === menus[k].value)
    && (!menus.sim.value || (r.config.sim ?? "mujoco") === menus.sim.value)
    && (!words.length || words.every((w) => text(r).includes(w))))
    .sort((a, b) => { const x = value(a), y = value(b); return (x < y ? -1 : x > y ? 1 : a.id < b.id ? -1 : 1) * (down ? -1 : 1); });
}
const chosen = () => runs.filter((r) => picked.has(r.id));
// Why it failed, on one line. A click shows the rest.
function oneLine(text) {
  const b = el("button", { type: "button", className: "why1", textContent: text, ariaExpanded: "false" });
  b.onclick = () => b.setAttribute("aria-expanded", b.getAttribute("aria-expanded") !== "true");
  return b;
}
async function wholeRuns(list, button, csv = false) {
  const out = [], label = button.lastChild;
  button.disabled = true;
  try {
    for (let i = 0; i < list.length; i += 4) {
      label.textContent = `${i} of ${list.length}`;
      out.push(...await Promise.all(list.slice(i, i + 4).map((r) => csv ? exportRow(r) : api("/api/runs/" + r.id))));
    }
    if (csv) return keep("runs.csv", sheet(out), "text/csv");
    keep("runs.json", JSON.stringify(out), "application/json");
  } catch (e) { say(e.message); } finally { button.disabled = false; label.textContent = csv ? "CSV" : "JSON"; }
}
function say(message, ...extra) { undo.replaceChildren(message, ...extra); undo.hidden = !message; }
async function remove(list) {
  try {
    gone = await api("/api/runs/delete", { ids: list.map((r) => r.id) });
    picked.clear(); await reload();
    say(`${gone.length} ${gone.length === 1 ? "run" : "runs"} deleted. `, el("button", { type: "button", className: "link", textContent: "Undo", onclick: async () => {
      try { await api("/api/runs/restore", { ids: gone }); await reload(); say(""); } catch (e) { say(e.message); } } }));
  } catch (e) { say(e.message); }
}
// Train a brain from the picked runs, where they all passed and are one job (train.js, fetched when runs are picked).
const train = (picked) => { const slot = el("span", { hidden: true }); import("./train.js").then((m) => slot.replaceWith(m.trainRuns(picked))); return slot; };
let choice = "";
function toolbar(list) {
  // What stands below the buttons about training is about the runs picked then: another choice takes it away.
  if (choice !== (choice = [...picked].join())) tools.parentElement?.querySelectorAll(":scope > :is(.train-closed, .train-ahead, .train-error)").forEach((e) => e.remove());
  const n = picked.size, from = n ? chosen() : list, off = from.filter((r) => !list.includes(r)).length, sourceTotal = runs.length;
  const pair = el("button", { type: "button", textContent: "Compare", disabled: n !== 2, title: n === 2 ? "" : "Select two runs", onclick: () => { location.hash = "#/compare/" + [...picked].join("/"); } });
  const csv = download("CSV", () => wholeRuns(from, csv, true), "One row per run");
  const json = download("JSON", () => wholeRuns(from, json), "Whole runs, with every reading");
  tools.replaceChildren(el("span", { className: "tally", textContent: n ? `${n} selected${off ? `, ${off} not in this list` : ""}` : list.length === sourceTotal ? `${sourceTotal} run${sourceTotal === 1 ? "" : "s"}` : `${list.length} of ${sourceTotal} runs` }, n ? el("button", { type: "button", className: "link", textContent: "×", ariaLabel: "Clear the selection", title: "Clear the selection", onclick: () => { picked.clear(); draw(); } }) : null), pair, ...n > 3 ? [train(from)] : [],
    csv, json,
    el("button", { type: "button", className: "danger", textContent: "Delete", disabled: !n, onclick: () => remove(from) }));
  for (const b of tools.querySelectorAll(".btn")) b.disabled = !from.length;
}
function draw() {
  const list = matching();
  toolbar(list);
  mobileSort.value = sort;
  direction.textContent = down ? "↓" : "↑";
  direction.ariaLabel = down ? "Sort ascending" : "Sort descending";
  heads.forEach((h, i) => { if (COLUMNS[i][0] === sort) h.setAttribute("aria-sort", down ? "descending" : "ascending"); else h.removeAttribute("aria-sort"); });
  const lines = sort === "at" && down ? corrected(list) : [];      // one line across the list instead of the same words in every row below it
  body.replaceChildren(...list.slice(0, shown).flatMap((r, i) => {
    const c = r.config, brain = [named(c, "brain"), c.sim && named(c, "sim")].filter(Boolean).join(", ");
    const settings = [...changed(c), ...ruled(r)].join(" · ");
    const was = older(r), said = lines.some((l) => l.of === was && i >= l.at), here = lines.filter((l) => l.at === i);
    const note = () => [was && !said ? el("div", { className: "dim", textContent: was.short }) : null, left(r) ? el("div", { className: "silent", textContent: AWAY }) : null];
    const box = el("input", { type: "checkbox", checked: picked.has(r.id), ariaLabel: "Select this run" }), made = at(r);
    box.onchange = () => { box.checked ? picked.add(r.id) : picked.delete(r.id); tr.classList.toggle("on", box.checked); toolbar(list); tick(list); };
    const tr = el("tr", { className: picked.has(r.id) ? "on" : "" }, el("td", { className: "c-pick" }, box), el("td", { className: "c-face" }, portraits(r.config)),
      el("td", { className: "c-title" }, el("a", { href: "#" + r.id, textContent: title(r) }), r.why || trouble(r) ? oneLine(r.why || trouble(r)) : null,
        el("div", { className: "dim short" }, `${named(c, "body")}, ${brain}`, settings ? el("span", { className: "says", textContent: settings }) : null, ...note())),
      el("td", { className: "c-result" }, word(r)), el("td", { className: "c-task", textContent: named(c, "task") }),
      el("td", { className: "c-body", textContent: named(c, "body") }), el("td", { className: "c-brain", textContent: brain }),
      el("td", { className: "c-settings" }, settings.length > 40 ? oneLine(settings) : settings, ...note()), el("td", { className: "c-seconds", textContent: `${r.seconds.toFixed(1)} s` }),
      el("td", { className: "c-at", textContent: ago(made), title: made.toLocaleString() }));
    tr.onclick = (e) => { if (!e.target.closest("a,input,button,.c-pick") && !String(getSelection())) location.hash = "#" + r.id; };
    return [...here.map((l) => el("tr", { className: "since" }, el("td", { colSpan: COLUMNS.length + 2, textContent: l.line }))), tr];
  }));
  tick(list);
  table.hidden = !list.length; empty.hidden = !!list.length;
  empty.textContent = runs.length ? "No runs match." : "No runs yet.";
  more.hidden = list.length <= shown; more.textContent = `Show ${Math.min(200, list.length - shown)} more`;
}
function tick(list) {
  const n = list.filter((r) => picked.has(r.id)).length;
  all.checked = mobileAll.checked = !!n && n === list.length;
  all.indeterminate = mobileAll.indeterminate = !!n && n < list.length;
  mobileAll.disabled = !list.length;
}
