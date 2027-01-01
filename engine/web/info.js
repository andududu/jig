// The small "i": what explains something waits behind it. Whatever warns stays on the page.
import { icon } from "./icons.js";
import { el, productFacts, productName } from "./ui.js";

const card = el("div", { className: "tip", id: "tip", hidden: true }); let owner = null, held = false, soon;
card.setAttribute("role", "tooltip"); document.body.append(card);
function place(at) {
  // Beside the box it belongs to if there is room, else below or above its own line: never on top of what it explains.
  card.style.maxHeight = "";
  const w = card.offsetWidth, r = at.getBoundingClientRect(), line = (at.closest(".set,.field,.names,summary,tr,li") ?? at).getBoundingClientRect(), box = (at.closest(".box,.card,article,table") ?? at).getBoundingClientRect();
  const left = box.left - w - 10 >= 12, right = box.right + w + 10 <= innerWidth - 12, under = innerHeight - line.bottom - 20, over = line.top - 20, below = under >= Math.min(card.offsetHeight, over);
  if (!left && !right) card.style.maxHeight = `${Math.min(innerHeight * 0.6, below ? under : over)}px`;      // longer than the room there is: it scrolls
  const h = card.offsetHeight, top = Math.max(12, Math.min(innerHeight - h - 12, r.top - 10)), across = Math.max(12, Math.min(innerWidth - w - 12, r.left + r.width / 2 - w / 2));
  const [x, y] = left ? [box.left - w - 10, top] : right ? [box.right + 10, top] : [across, below ? line.bottom + 8 : line.top - h - 8];
  card.style.left = `${x}px`; card.style.top = `${y}px`;
}
function open(at, say, keep) {
  clearTimeout(soon);      // a finger leaves the "i" before its click arrives: that must not close what the click opens
  const said = say(); if (!said) return;
  if (owner && owner !== at) owner.setAttribute("aria-expanded", "false");
  owner = at; held = keep; card.replaceChildren(...[said].flat()); card.hidden = false; at.setAttribute("aria-expanded", "true"); place(at);
}
export function shut() { clearTimeout(soon); if (!owner) return; owner.setAttribute("aria-expanded", "false"); owner = null; held = false; card.hidden = true; }
addEventListener("pointerdown", (e) => { if (owner && !card.contains(e.target) && !owner.contains(e.target)) shut(); }, true);
addEventListener("keydown", (e) => { if (e.key === "Escape" && owner) { e.stopPropagation(); shut(); } }, true);
// A tap often scrolls the page by a hair: the card goes along, and closes only when its line has left the window.
addEventListener("scroll", (e) => { if (!owner || card.contains(e.target)) return; const r = owner.getBoundingClientRect(); if (!owner.isConnected || r.bottom < 0 || r.top > innerHeight) shut(); else place(owner); }, true);
// In a list the card lies over the next lines. A finger on it closes it, and if there is another "i" below, that one opens.
card.addEventListener("click", (e) => { if (!matchMedia("(pointer:coarse)").matches || e.target.closest("a,button")) return; shut(); document.elementsFromPoint(e.clientX, e.clientY).map((x) => x.closest?.(".i")).find(Boolean)?.click(); });

// what: whose explanation it is, for people who can't see the page. say(): a text, an element or a list of them; nothing means there is nothing to say.
export function info(what, say) {
  let spot = ""; const b = el("button", { type: "button", className: "i", ariaLabel: `About ${what}` }, icon("info", 15));
  b.setAttribute("aria-expanded", "false"); b.setAttribute("aria-describedby", "tip");
  b.onclick = (e) => { e.preventDefault(); e.stopPropagation(); if (owner === b && held) shut(); else open(b, say, true); };      // a click keeps it open
  // Only a mouse that moves onto it: one that lies still while a menu closes above it hasn't asked for anything.
  b.onpointermove = (e) => { const was = spot; spot = `${e.clientX} ${e.clientY}`; if (e.pointerType !== "mouse" || held || owner === b || !was || was === spot) return; clearTimeout(soon); soon = setTimeout(() => open(b, say, false), 120); };
  b.onpointerleave = () => { spot = ""; clearTimeout(soon); if (!held) soon = setTimeout(shut, 120); };
  return b;
}
card.onpointerenter = () => clearTimeout(soon); card.onpointerleave = () => { if (!held) soon = setTimeout(shut, 120); };

// A real product in one line; what isn't measured, the shape, the credit and the licence wait behind its "i". A credit's addresses can be followed.
const linked = (t) => t.split(/(https:\/\/[^\s,]+)/).map((x, i) => i % 2 ? el("a", { href: x, target: "_blank", rel: "noopener noreferrer", textContent: x.replace(/^https:\/\/(www\.)?|\/$/g, "") }) : x);
export const products = (cards) => (cards ?? []).map((p) => { const facts = productFacts(p); return el("p", { className: "dim product" }, el("span", {}, ...productName(p)), facts.length ? info(`the ${p.thing}`, () => el("dl", {}, ...facts.flatMap(([k, t]) => [el("dt", { textContent: k }), el("dd", {}, ...linked(t))]))) : null); });
