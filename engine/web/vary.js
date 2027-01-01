// "Vary" beside a setting: one number becomes from and to, and "Run 20 variations" draws from that. The ranges themselves live
// in the job file (its lines under survive:), so typing them there or here is the same thing.
import { icon } from "./icons.js";
import { amount, el } from "./ui.js";

const all = new Map();      // what stands in the form now, by setting
let get = () => null, set = () => {};
export const setup = (read, write) => { get = read; set = write; };
export const clear = () => all.clear();

// f: the setting. num: its input, which a single run still uses. base: what an empty input stands for. hide: what a range replaces.
export function vary(f, num, { base = () => f.default, hide = [num], say = f.label, unit = f.unit } = {}) {
  const tidy = (v) => +Math.min(f.high, Math.max(f.low, v)).toFixed(6), step = (v) => tidy(Math.round(v / f.step) * f.step);
  const end = (word) => el("input", { type: "number", min: f.low, max: f.high, step: "any", ariaLabel: `${say}, ${word}` }), a = end("from"), z = end("to"), one = el("span", { className: "dim" }), limit = el("p", { className: "warns", role: "status", hidden: true });
  const box = el("div", { className: "fromto", hidden: true }, el("span", { textContent: "from" }), a, el("span", { textContent: "to" }), z, unit ? el("span", { textContent: unit }) : null, one, limit), link = el("button", { type: "button", className: "vary" }, icon("vary"));
  const now = () => +num.value || base(), inside = (v, low, high) => v >= low && v <= high;
  let own = +num.value, before = null;      // own: the one value it had. before: the range when somebody went into one of the fields
  function put(low, high) {      // a single run needs one value from the range too: its own if that lies in it, else the middle
    const mid = (low + high) / 2;
    num.value = own && inside(own, low, high) ? own : inside(step(mid), low, high) ? step(mid) : tidy(mid);
    set(f.key, [low, high]);
  }
  const typed = () => a.value !== "" && z.value !== "" && tidy(+a.value) <= tidy(+z.value);
  // Past what the setting takes: said right away and still there after the number was put right.
  const past = (v) => { const over = v > f.high ? `${say} goes up to ${amount(f.high, unit)}.` : v < f.low ? `${say} starts at ${amount(f.low, unit)}.` : ""; limit.textContent = over; limit.hidden = !over; };
  for (const [n, i] of [a, z].entries()) {
    i.onfocus = () => { before = get()?.[f.key] ?? null; };
    i.oninput = () => { past(+i.value); if (typed()) put(tidy(+a.value), tidy(+z.value)); };      // half a number is not a range yet
    i.onchange = () => {      // left empty or past what is possible: put right, never refused. If one end passes the other, that one moves along.
      const was = before ?? get()?.[f.key] ?? [f.low, f.high], wide = was[1] - was[0], v = i.value === "" ? was[n] : tidy(+i.value);
      const pair = n ? [Math.min(+a.value || was[0], v), v] : [v, Math.max(+z.value || was[1], v)];
      if (n && +a.value > v) pair[0] = tidy(v - wide); if (!n && +z.value < v) pair[1] = tidy(v + wide);
      put(...pair); sync(true);
    };
  }
  link.onclick = () => {
    if (get()?.[f.key]) { set(f.key, null); num.dispatchEvent(new Event("input", { bubbles: true })); return; }
    own = +num.value; const v = now(), wide = Math.max(1, Math.round(Math.abs(v) / 10 / f.step)) * f.step;      // a tenth to either side to start with
    if (v) put(step(v - wide), step(v + wide)); else put(0, step(f.high / 2));
    num.dispatchEvent(new Event("input", { bubbles: true })); a.focus(); a.select();
  };
  function sync(always) {
    const s = get()?.[f.key], on = !!s;
    box.hidden = !on; if (!on) limit.hidden = true; for (const h of hide) h.hidden = on;
    link.title = on ? "Back to one value" : "Try a range of values"; link.setAttribute("aria-pressed", on); link.ariaLabel = on ? `${say}: one value again` : `Vary ${say.toLowerCase()}`;
    if (on) { if (always || !box.contains(document.activeElement)) [a.value, z.value] = s; one.textContent = `a single run uses ${num.value || base()}`; }
  }
  // A single run's value that fell out of the range (a situation put everything back to its start) comes back into it.
  sync.pull = () => { const s = get()?.[f.key]; if (s && (s[0] < f.low || s[1] > f.high)) set(f.key, null); else if (s && !inside(now(), ...s)) { own = 0; put(...s); } };      // another task may not go that far
  all.set(f.key, sync); sync();
  return { box, link };
}
export const pull = () => { for (const s of [...all.values()]) s.pull(); };
// Somebody picked these values: a range that doesn't have them is over. values: by setting, a 0 for depth or height means as wide as it is.
export function picked(values) {
  for (const [key, [low, high]] of Object.entries(get() ?? {})) { const v = (key === "depth" || key === "height") && !values[key] ? values.size : values[key]; if (key.startsWith("misplaced.") || v != null && !(v >= low && v <= high)) set(key, null); }
}
export const sync = () => { for (const s of all.values()) s(); };
