// The line in the header that says how busy the computer is.
import { $, api, el } from "./ui.js";

const cell = (label, value) => el("span", { className: label.toLowerCase() }, el("small", { textContent: label }), ` ${value}%`);
let timer;
export async function look() {
  clearTimeout(timer);
  if (document.hidden) return;
  try {
    const l = await api("/api/load"), parts = [];
    const full = l.cpu >= 90, free = l.ready && !full && !l.waiting;      // the dot shows whether a single run can start
    parts.push(el("span", { className: free ? "ready" : "ready no", textContent: free ? "Ready" : "Busy", title: !l.ready || l.waiting ? "A run waits for the ones before it" : full ? "The computer is busy with other work, so a run takes longer" : "A single run can start now" }));
    if (l.running) parts.push(el("span", { className: "going" }, `${l.running} running`, l.waiting ? el("span", { className: "queue", textContent: `, ${l.waiting} waiting` }) : null));
    if (l.low) parts.push(el("span", { className: "hot", title: "The computer is short of memory because of other work" }, el("span", { className: "cause", textContent: "Memory low: runs " }), "may be slow"));
    if (l.cpu != null) parts.push(cell("CPU", l.cpu));
    $("load").replaceChildren(...parts); $("load").hidden = !parts.length;
    $("load").title = `${l.cores} cores${l.memory != null ? `, memory ${l.memory}% in use` : ""}`;
  } catch { $("load").hidden = true; }
  timer = setTimeout(look, 4000);
}
document.addEventListener("visibilitychange", look);
