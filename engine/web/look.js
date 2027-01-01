// Light or dark. The page follows the computer until somebody picks the other one; picking what the computer has follows it again.
import { icon } from "./icons.js";

const KEY = "jig-look", root = document.documentElement, night = matchMedia("(prefers-color-scheme:dark)");
// A colour from style.css as it is right now, for a canvas or 3D where var() doesn't work: colour("floor") gives "rgb(223, 228, 228)".
export function colour(name) {
  const probe = document.createElement("i"); probe.style.color = `var(--${name})`; root.append(probe);
  try { return getComputedStyle(probe).color; } finally { probe.remove(); }
}
export const dark = () => (root.dataset.look ?? (night.matches ? "dark" : "light")) === "dark";
function say(button) {
  const words = dark() ? "Switch to light" : "Switch to dark";
  button.replaceChildren(icon(dark() ? "sun" : "moon", 17)); button.title = button.ariaLabel = words;
  dispatchEvent(new Event("look"));      // for whatever paints on a canvas and has to paint again
}
export function mount(button) {
  button.onclick = () => {
    const next = dark() ? "light" : "dark", own = next !== (night.matches ? "dark" : "light");
    if (own) root.dataset.look = next; else delete root.dataset.look;
    try { if (own) localStorage.setItem(KEY, next); else localStorage.removeItem(KEY); } catch {}
    say(button);
  };
  night.addEventListener("change", () => say(button));
  say(button);
}
