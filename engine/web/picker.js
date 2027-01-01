// A long menu as a searchable, grouped list. The select stays the one that holds the choice.
import { picture, way } from "./menu.js";
import { info, products } from "./info.js";
import { el } from "./ui.js";

// Used for tasks the engine gives no group itself.
const GROUPS = {
  "Pick and place": ["tray", "stack", "push", "sort", "peg", "plug", "battery"],
  "Press, turn and open": ["button", "sequence", "switch", "knob", "lever", "drawer", "door", "bolt", "nut", "jar", "cap", "key", "pushturn", "crank"],
  Tools: ["scoop", "wipe", "clamp"],
  Kitchen: ["table", "mug", "cups", "lid", "pour", "rack"],
  "Two arms": ["handover", "loosejar", "carry"],
};
export function group(key, item) { return item.group ?? Object.keys(GROUPS).find((g) => GROUPS[g].includes(key)) ?? "Other"; }

export function picker(select, items, warn = () => "", drawing = () => "", foot = null) {      // drawing(key): its picture. warn(key) gives a few words about a task the chosen robot has trouble with
  const name = el("span"), kind = el("small"), face = el("span", { className: "face" }), button = el("button", { type: "button", className: "pick tall", ariaHasPopup: "dialog" }, face, el("span", { className: "words" }, kind, name));
  const search = el("input", { type: "search", placeholder: "Search tasks", ariaLabel: "Search tasks", autocomplete: "off" });
  const list = el("div", { className: "pick-list" }), none = el("p", { className: "dim", textContent: "No task matches.", hidden: true });
  const close = el("button", { type: "button", className: "link", textContent: "Close", onclick: () => box.close() });
  const box = el("dialog", { className: "pick-box", ariaLabel: "Choose a task" }, el("div", { className: "pick-top" }, search, close), list, none, way(foot, () => box.close()));
  const all = Object.entries(items).map(([key, item]) => ({ key, item, group: group(key, item), words: `${item.name} ${item.about} ${group(key, item)}`.toLowerCase() }));
  const names = [...new Set([...Object.keys(GROUPS), ...all.map((x) => x.group)])].filter((g) => all.some((x) => x.group === g)).sort((a, b) => (a === "Other") - (b === "Other"));
  const options = () => [...list.querySelectorAll("button")];

  function choose(key) {
    box.close();
    if (key === select.value) return;
    select.value = key;
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }
  function draw() {
    const words = search.value.toLowerCase().split(/\s+/).filter(Boolean), found = all.filter((x) => words.every((w) => x.words.includes(w)));
    list.replaceChildren(...names.filter((g) => found.some((x) => x.group === g)).map((g) => el("section", {}, el("h3", { textContent: g }), ...found.filter((x) => x.group === g).map((x) => {
      const b = el("button", { type: "button", onclick: () => choose(x.key) }, picture(drawing(x.key), 56), el("span", { className: "words" }, el("strong", { textContent: x.item.name }), el("small", { textContent: x.item.about }), ...[warn(x.key)].filter(Boolean).map((w) => el("small", { className: "warn", textContent: w }))));
      if (x.key === select.value) b.setAttribute("aria-current", "true");
      return b;
    }))));
    none.hidden = !!found.length;
  }
  search.oninput = draw;
  box.onkeydown = (e) => {
    const o = options(), at = o.indexOf(document.activeElement);
    if (e.key === "ArrowDown") o[Math.min(at + 1, o.length - 1)]?.focus();
    else if (e.key === "ArrowUp") (at > 0 ? o[at - 1] : search).focus();
    else if (e.key === "Enter" && document.activeElement === search) o[0]?.click();
    else return;
    e.preventDefault();
  };
  box.onclick = (e) => { if (e.target === box) box.close(); };      // a click next to it
  button.onclick = () => {
    search.value = ""; draw(); box.showModal();
    const now = list.querySelector("[aria-current]");
    now?.scrollIntoView({ block: "center" });
    if (matchMedia("(pointer:coarse)").matches) now?.focus(); else search.focus();      // no keyboard jumping up on a phone
  };
  select.classList.add("held"); select.tabIndex = -1; select.setAttribute("aria-hidden", "true");
  select.after(button); document.body.append(box);
  const limit = el("p", { className: "dim product limit" }), real = el("div", { id: "products" });      // the real things this job is built with
  return () => {
    const item = items[select.value];
    name.textContent = item?.name ?? "";
    kind.textContent = item ? group(select.value, item) : "";
    button.ariaLabel = `Task: ${name.textContent}`;
    if (face.dataset.of !== select.value) {
      face.dataset.of = select.value;
      face.replaceChildren(...[picture(drawing(select.value), 40)].filter(Boolean));
      if (item?.model_limit) {
        const [first, ...rest] = item.model_limit.split(/(?<=\.) (?=[A-Z])/);      // one line in the form, the rest behind its "i"
        limit.replaceChildren(el("span", {}, first), rest.length ? info("what this job leaves out", () => el("p", { textContent: rest.join(" ") })) : "");
        select.closest(".field").after(limit);
      } else limit.remove();
      real.replaceChildren(...products(item?.products)); if (real.childElementCount) select.closest(".field").after(real); else real.remove();
    }
  };
}
