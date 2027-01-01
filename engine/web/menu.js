// Our own drop-down menu. The select stays, out of sight: it holds the value and fires "change".
import { el } from "./ui.js";

// A picture that isn't there leaves no hole.
export const picture = (src, size) => { if (!src) return null; const i = el("img", { loading: "lazy", src, alt: "", width: size, height: size, onload: () => i.classList.remove("bone"), onerror: () => { i.hidden = true; } }); if (!i.complete) i.classList.add("bone"); return i; };

const VALUE = Object.getOwnPropertyDescriptor(HTMLSelectElement.prototype, "value"), sheet = matchMedia("(max-width:600px)");
let made = 0;

// foot: { text, href }, a way on that stays at the lower edge while the list scrolls: a visitor didn't find what stood at its end.
export const way = (foot, close) => foot ? el("a", { className: "menu-foot", href: foot.href, textContent: foot.text, onclick: close }) : null;
// row(option) says how a line looks: { name, note, picture }. Only the name is needed.
export function menu(select, { row = () => ({}), label = select.ariaLabel, width = 0, over = "", foot = null, skip = () => false, kin = () => [] } = {}) {      // skip(option): not a line of its own. kin(option): the options that hide behind a line; typing their name turns the line into them.      // over: a small word above the name, which makes it a taller field with a picture
  const id = `menu-${++made}`, name = el("span"), face = over ? el("span", { className: "face" }) : null, button = el("button", { type: "button", className: over ? "pick tall" : "pick" }, face, over ? el("span", { className: "words" }, el("small", { textContent: over }), name) : name);
  const list = el("div", { className: "menu", id, role: "listbox", ariaLabel: label }), back = el("div", { className: "menu-back", onclick: () => close() });
  let lines = [], at = -1, typed = "", typing, spot = "";
  // A list that opens or scrolls under a mouse that lies still says nothing about what somebody wants.
  const moving = (e) => { const was = spot; spot = `${e.clientX} ${e.clientY}`; return !!was && was !== spot; };
  const show = (o) => ({ name: o.textContent, ...row(o) }), isOpen = () => list.isConnected;
  for (const [k, v] of Object.entries({ role: "combobox", "aria-haspopup": "listbox", "aria-expanded": "false", "aria-controls": id })) button.setAttribute(k, v);

  function sync() {      // the closed menu shows what the select holds
    const o = select.selectedOptions[0];
    const r = o ? show(o) : {}; name.textContent = r.name ?? ""; if (face && face.dataset.of !== (r.picture || "")) { face.dataset.of = r.picture || ""; face.replaceChildren(...[picture(r.picture, 40)].filter(Boolean)); } button.hidden = select.hidden; button.disabled = select.disabled;
    button.setAttribute("aria-label", `${label}: ${name.textContent}`);
  }
  function draw() {
    lines = [];
    const line = (o, i = lines.length) => {
      const r = show(o);
      const e = el("div", { className: "opt", id: `${id}-${i}`, role: "option", onclick: () => choose(i), onpointermove: (x) => { if (moving(x) && at !== i) mark(i, false); } },
        picture(r.picture, 52),
        el("span", { className: "words" }, el("strong", { textContent: r.name }), r.note ? el("small", { textContent: r.note }) : null));
      e.setAttribute("aria-selected", o.selected); if (o.disabled) e.setAttribute("aria-disabled", "true");
      lines[i] = { o, e, word: r.name.toLowerCase(), kin: kin(o), turn: (k) => { const was = lines[i].e; was.replaceWith(line(k, i)); } };
      return e;
    };
    list.replaceChildren(...[...select.children].flatMap((c) => { const some = (c.tagName === "OPTGROUP" ? [...c.children] : [c]).filter((o) => !skip(o)); return c.tagName === "OPTGROUP" && some.length ? [el("h3", { textContent: c.label }), ...some.map((o) => line(o))] : some.map((o) => line(o)); }), ...[way(foot, () => close())].filter(Boolean));
  }
  function mark(i, scroll = true) {
    lines[at]?.e.classList.remove("at"); at = i;
    const e = lines[i]?.e; e?.classList.add("at");
    if (e) button.setAttribute("aria-activedescendant", e.id); else button.removeAttribute("aria-activedescendant");
    if (scroll) e?.scrollIntoView({ block: "nearest" });
  }
  function place() {      // under the button, or above it where there is more room; on a phone along the bottom
    list.style.cssText = "";
    list.classList.toggle("sheet", sheet.matches); back.hidden = !sheet.matches;
    if (sheet.matches) return;
    const r = button.getBoundingClientRect(), below = innerHeight - r.bottom - 16, above = r.top - 16, wide = Math.min(Math.max(r.width, width), innerWidth - 24);
    if (r.bottom < 0 || r.top > innerHeight) return close();
    const up = below < Math.min(list.scrollHeight, 280) && above > below;
    Object.assign(list.style, { minWidth: `${wide}px`, maxHeight: `${Math.min(up ? above : below, 700)}px`, [up ? "bottom" : "top"]: `${up ? innerHeight - r.top + 4 : r.bottom + 4}px` });
    const over = r.left + list.offsetWidth > innerWidth - 12;      // too wide to start at the button: end with it instead
    list.style.left = `${Math.max(12, over ? r.right - list.offsetWidth : r.left)}px`;
  }
  const outside = (e) => { if (!list.contains(e.target) && !button.contains(e.target) && e.target !== back) close(); };
  const moved = (e) => { if (!list.contains(e.target)) place(); };
  function open() {
    // A modal makes everything outside it inert, including a menu appended to the page.
    draw(); (button.closest("dialog[open]") ?? document.body).append(back, list); place(); button.setAttribute("aria-expanded", "true"); button.focus();
    mark(lines.findIndex((l) => l.o.selected), false); lines[at]?.e.scrollIntoView({ block: "center" });
    addEventListener("pointerdown", outside, true); addEventListener("scroll", moved, true); addEventListener("resize", place);
  }
  function close() {
    list.remove(); back.remove(); button.setAttribute("aria-expanded", "false"); button.removeAttribute("aria-activedescendant"); at = -1; typed = spot = "";
    removeEventListener("pointerdown", outside, true); removeEventListener("scroll", moved, true); removeEventListener("resize", place);
  }
  function choose(i) {
    const o = lines[i]?.o;
    if (!o || o.disabled) return;
    close();
    if (o.selected) return;
    o.selected = true; sync();
    select.dispatchEvent(new Event("change", { bubbles: true }));
  }
  function step(from, by) { for (let i = from; lines[i]; i += by) if (!lines[i].o.disabled) return mark(i); }
  function type(key) {      // the first line that starts with what was typed; the same letter again goes to the next one
    clearTimeout(typing); typing = setTimeout(() => { typed = ""; }, 700);
    typed += key.toLowerCase();
    const again = [...typed].every((c) => c === typed[0]), word = again ? typed[0] : typed, from = again ? at + 1 : Math.max(at, 0);
    const keys = [...lines.keys()].map((k) => (k + from) % lines.length), find = (has) => keys.find((k) => !lines[k].o.disabled && has(lines[k])), inside = (t) => ` ${t.toLowerCase()}`.includes(` ${word}`);
    let i = find((l) => l.word.startsWith(word)) ?? find((l) => inside(l.word)), k;
    if (i == null) { i = find((l) => (k = l.kin.find((x) => !x.o.disabled && inside(x.name)))); if (i != null) lines[i].turn(k.o); }
    if (i != null) mark(i);
  }
  button.onclick = () => isOpen() ? close() : open();
  button.onkeydown = (e) => {
    if (e.metaKey || e.ctrlKey || e.altKey) return;
    const letter = e.key.length === 1 && (e.key !== " " || typed), was = isOpen();
    if (e.key === "Tab") return was ? close() : undefined;
    if (e.key === "Escape" && !was) return;
    if (!letter && !["ArrowDown", "ArrowUp", "Home", "End", "Enter", " ", "Escape"].includes(e.key)) return;
    e.preventDefault(); e.stopPropagation();      // the page has keys of its own: space, arrows, r
    if (!was) { open(); if (letter) type(e.key); return; }
    if (letter) type(e.key);
    else if (e.key === "ArrowDown") step(at + 1, 1);
    else if (e.key === "ArrowUp") step(at < 0 ? lines.length - 1 : at - 1, -1);
    else if (e.key === "Home") step(0, 1);
    else if (e.key === "End") step(lines.length - 1, -1);
    else if (e.key === "Escape") close();
    else choose(at);
  };
  button.onkeyup = (e) => { if (e.key === " ") e.preventDefault(); };      // Firefox would click the button as well
  button.onblur = () => { if (isOpen()) close(); };
  list.onmousedown = (e) => e.preventDefault();      // the button keeps the focus

  // Set from the page's own code, by the browser going back, or by a test: the button follows.
  Object.defineProperty(select, "value", { configurable: true, get() { return VALUE.get.call(this); }, set(v) { VALUE.set.call(this, v); sync(); } });
  new MutationObserver(sync).observe(select, { childList: true, subtree: true, characterData: true, attributes: true, attributeFilter: ["hidden", "disabled"] });
  select.addEventListener("change", sync);
  select.classList.add("held"); select.tabIndex = -1; select.setAttribute("aria-hidden", "true");
  select.after(button); sync();
}

// A short choice as buttons side by side, each with its sign. The select stays out of sight and holds the value, as with menu().
// row(option) gives { name, why }: why a button can't be used now. A click on such a button says it through told(why).
export function tiles(select, { row = () => ({}), label = select.ariaLabel, told = () => {} } = {}) {
  const box = el("div", { className: "tiles", role: "radiogroup", ariaLabel: label });
  function sync() {
    const list = [...select.options].map((o) => ({ o, ...{ name: o.textContent, ...row(o) } }));
    if (box.children.length !== list.length) box.replaceChildren(...list.map((r, i) => el("button", { type: "button", role: "radio", onclick: () => {
      const o = select.options[i], why = row(o).why; told(why ?? "");
      if (o.disabled || o.selected) return;
      o.selected = true; sync(); select.dispatchEvent(new Event("change", { bubbles: true }));
    } }, el("span", { textContent: r.name }))));
    list.forEach(({ o, why }, i) => { const b = box.children[i]; b.setAttribute("aria-checked", o.selected); b.tabIndex = o.selected ? 0 : -1; if (o.disabled) b.setAttribute("aria-disabled", "true"); else b.removeAttribute("aria-disabled"); b.title = why || list[i].name; });
  }
  box.onkeydown = (e) => {      // arrows go to the next one that can be used
    const by = { ArrowRight: 1, ArrowDown: 1, ArrowLeft: -1, ArrowUp: -1 }[e.key], all = [...box.children]; if (!by) return;
    e.preventDefault(); e.stopPropagation();
    for (let i = all.indexOf(document.activeElement) + by; all[i]; i += by) if (!select.options[i].disabled) { all[i].click(); all[i].focus(); return; }
  };
  Object.defineProperty(select, "value", { configurable: true, get() { return VALUE.get.call(this); }, set(v) { VALUE.set.call(this, v); told(""); sync(); } });
  new MutationObserver(sync).observe(select, { childList: true, subtree: true, attributes: true, attributeFilter: ["disabled"] });
  select.addEventListener("change", sync); select.classList.add("held"); select.tabIndex = -1; select.setAttribute("aria-hidden", "true");
  select.after(box); sync();
}
