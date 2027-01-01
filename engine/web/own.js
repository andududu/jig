// The form for an object of one's own: a name, a shape, and for each number where it is from. The engine checks it and keeps it
// (engine/objects.py); a saved one never changes, so old runs go on meaning the same numbers.
import { api, el } from "./ui.js";

const ROWS = [["size", "Width", "mm"], ["depth", "Depth", "mm"], ["height", "Height", "mm"], ["mass", "Weight", "g"], ["grip", "Friction", ""]];
const FROM = [["measured", "Measured", "With what, and when"], ["published", "Published", "Data sheet, drawing or link"], ["guessed", "Guessed", ""]];
const first = (t) => t[0].toUpperCase() + t.slice(1), num = (i) => i.value.trim() === "" ? "" : +i.value;
const sizes = (t) => ["size", "depth", "height"].map((k) => t.fields[k]?.value).filter(Boolean).join(" × ") + ` mm, ${t.fields.mass.value} g`;

// changed(answer): the list is another one now; answer.thing is the new object, if there is one. Gives open(start, things).
export function ownForm(changed) {
  let shape = 0, touched = false, things = [], scan = "";      // scan: the key of a scanned shape, whose sizes stand fixed
  const known = el("datalist", { id: "own-from" }), name = el("input", { type: "text", maxLength: 40, autocomplete: "off", id: "own-name" }), wrong = {}, wrongName = el("p", { className: "bad", role: "alert", hidden: true });
  const both = ["Box", "Cylinder"].map((t, v) => el("button", { type: "button", role: "radio", textContent: t, onclick: () => { shape = v; scan = ""; reading.hidden = true; touched = true; draw(); } }));
  // A scan: its own form (scan.js) reads the file and gives back the sizes; weight and friction are still asked here.
  const reading = el("div", { hidden: true }), third = el("button", { type: "button", role: "radio", textContent: "Scan", onclick: async () => {
    if (!reading.childElementCount) reading.append((await import("./scan.js")).scanForm(taken));
    shape = 2; scan = ""; reading.hidden = false; draw();
  } });
  function taken(s) {
    scan = s.scan ?? s.key; shape = 2; touched = true; reading.hidden = true; name.value = s.name || name.value;
    for (const k of ["size", "depth", "height"]) { const r = rows[k]; r.value.value = s.size_mm[k]; r.low.value = r.high.value = ""; r.basis = "measured"; r.source.value = `From its scan${s.source ? `: ${s.source}` : ""}`.slice(0, 200); r.set(); }
    rows.mass.value.value = ""; draw(); rows.mass.value.focus();      // a scan doesn't know what it weighs, and the block's 100 g would be wrong
  }
  const rows = Object.fromEntries(ROWS.map(([key, label, unit]) => {
    const field = (say, long = "") => el("input", { type: "number", step: "any", min: 0, ariaLabel: `${label}${long ? `, ${long}` : ""}`, title: long ? first(long) : "", placeholder: say }), value = field(""), low = field("from", "lowest it could be"), high = field("to", "highest it could be");
    const source = el("input", { type: "text", autocomplete: "off", maxLength: 200, ariaLabel: `${label}, where it is from` }); source.setAttribute("list", "own-from");
    const what = el("span", { className: "what", textContent: label }), bad = el("p", { className: "bad", role: "alert", hidden: true }), row = { key, label, value, low, high, source, what, basis: "guessed" };
    const from = FROM.map(([word, text]) => el("button", { type: "button", role: "radio", textContent: text, onclick: () => { row.basis = word; touched = true; set(); clear(); if (word !== "guessed") source.focus(); } }));
    const clear = () => { bad.hidden = true; }, set = () => { FROM.forEach(([word, , hint], i) => { from[i].setAttribute("aria-checked", word === row.basis); if (word === row.basis) source.placeholder = hint; }); source.hidden = row.basis === "guessed"; };
    row.set = set; row.e = el("div", { className: "own-row", oninput: clear }, what, el("span", { className: "own-value" }, value, el("span", { className: "unit", textContent: unit })), el("span", { className: "own-ends" }, low, high),
      el("div", { className: "seg", role: "radiogroup", ariaLabel: `${label}: where the number is from` }, ...from), source, bad);
    wrong[key] = bad; set(); return [key, row];
  }));
  const error = el("p", { className: "bad", role: "alert", hidden: true }), save = el("button", { type: "submit", className: "main", textContent: "Save" }), list = el("ul"), saved = el("section", { className: "own-saved" }, el("h3", { textContent: "Saved" }), list), undo = el("p", { className: "undo", role: "status", hidden: true });
  const form = el("form", { noValidate: true, oninput: () => { touched = true; error.hidden = true; } },
    el("label", { className: "own-name", htmlFor: "own-name", textContent: "Name" }), name, wrongName, el("div", { className: "seg", role: "radiogroup", ariaLabel: "Shape" }, ...both, third), reading, ...ROWS.map(([k]) => rows[k].e), known, error);
  const box = el("dialog", { className: "pick-box own", ariaLabel: "Your own object" }, el("div", { className: "pick-top" }, el("h2", { textContent: "Your own object" }), el("button", { type: "button", className: "link", textContent: "Close", onclick: () => box.close() })), el("div", { className: "pick-list" }, form, undo, saved), el("div", { className: "own-foot" }, save));
  name.oninput = () => { wrongName.hidden = true; };
  form.id = "own-form"; save.setAttribute("form", form.id);
  box.addEventListener("keydown", (e) => e.stopPropagation());      // the page has keys of its own
  form.addEventListener("focusin", () => known.replaceChildren(...[...new Set(ROWS.map(([k]) => rows[k].source.value.trim()).filter(Boolean))].map((value) => el("option", { value }))));

  function draw() {
    [...both, third].forEach((b, v) => b.setAttribute("aria-checked", v === shape)); const wait = shape === 2 && !scan, round = shape === 1;
    for (const [k] of ROWS) { const r = rows[k], fixed = shape === 2 && k !== "mass" && k !== "grip"; r.e.hidden = wait || round && k === "depth"; r.e.classList.toggle("fixed", fixed); r.e.inert = fixed; }
    rows.size.what.textContent = round ? "Diameter" : "Width"; save.disabled = wait; form.classList.toggle("reading", wait);      // the scan's own form asks for the name
  }
  function fill(start) {      // from the numbers that stand in the form
    shape = start.shape ? 1 : 0; scan = ""; reading.hidden = true; name.value = ""; touched = false;
    for (const [k] of ROWS) { const r = rows[k]; r.value.value = start[k] || (k === "depth" || k === "height" ? start.size : "") || ""; r.low.value = r.high.value = r.source.value = ""; r.basis = "guessed"; r.set(); }
    draw();
  }
  const clean = () => { for (const p of [wrongName, error, ...Object.values(wrong)]) p.hidden = true; };
  function held() {
    list.replaceChildren(...things.map((t) => el("li", {}, el("span", {}, t.name, el("small", { className: "dim", textContent: ` ${sizes(t)}` })), el("button", { type: "button", className: "link", textContent: "Delete", ariaLabel: `Delete ${t.name}`, onclick: () => remove(t) }))));
    saved.hidden = !things.length;
  }
  const say = (text, ...more) => { undo.replaceChildren(text, ...more); undo.hidden = !text; };
  async function reload() { const r = await api("/api/objects"); things = r.things; held(); changed(r); }
  async function remove(t) {
    try {
      const gone = await api("/api/objects/delete", { ids: [t.key] }); await reload();
      say(`${t.name} deleted. `, el("button", { type: "button", className: "link", textContent: "Undo", onclick: async () => { try { await api("/api/objects/restore", { ids: gone }); await reload(); say(""); } catch (e) { say(e.message); } } }));
    } catch (e) { say(e.message); }
  }
  form.onsubmit = async (e) => {
    e.preventDefault(); clean(); save.disabled = true;
    const fields = Object.fromEntries(ROWS.filter(([k]) => k !== "depth" || shape !== 1).map(([k]) => { const r = rows[k]; return [k, { value: num(r.value), low: num(r.low), high: num(r.high), basis: r.basis, source: r.basis === "guessed" ? "" : r.source.value }]; }));
    try { const r = await api("/api/objects", { name: name.value, shape: shape === 1 ? "cylinder" : "box", fields, ...scan ? { scan } : {} }); touched = false; things = r.things; box.close(); changed(r); }
    catch (x) {
      const all = Object.entries(x.fields ?? {}); if (!all.length) { error.textContent = x.message; error.hidden = false; }
      for (const [k, text] of all) { const p = k === "name" ? wrongName : wrong[k] ?? error; p.textContent = shape === 1 ? text.replace("width", "diameter") : text; p.hidden = false; }
      const top = x.fields && (x.fields.name ? name : ROWS.map(([k]) => x.fields[k] && rows[k].value).find(Boolean)); top?.focus(); top?.scrollIntoView({ block: "nearest" });
    } finally { save.disabled = false; }
  };
  document.body.append(box);
  return (start, now) => { things = now; if (!touched) { fill(start); clean(); } say(""); held(); box.showModal(); if (!matchMedia("(pointer:coarse)").matches) name.focus(); };      // closed by mistake: what was typed is still there
}
