// Placeholders in the shape of what is coming, so nothing jumps when it arrives. bones("rows", 8) for a list, bones("cards", 6) for
// cards, bones("lines", 3) for text. Put them into the host while something loads; replaceChildren() takes them away again.
// The first ones, before any script has loaded, are drawn by the few lines at the end of index.html with the same classes.
import { el } from "./ui.js";
export const bones = (shape = "rows", n = 8) => { const e = el("div", { className: `bones ${shape}`, role: "status", ariaLabel: "Loading" }, ...Array.from({ length: n }, () => el("i", { className: "bone" }))); return e; };
