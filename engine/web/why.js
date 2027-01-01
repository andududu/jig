// Why runs failed, in as few rows as it takes. For the page and for the report.
// Runs that failed the same checks count together, whatever the numbers were.
// A check is named for what should be true, so its name stands in quotes: without them it reads as if that had happened.
// Dropping and sliding are the exception: those say what did happen.
const DID = { drops: "Dropped what it was holding", slid: "Slid too far in the hand" };
const quoted = (checks) => { const names = checks.filter((c) => !DID[c.key]).map((c) => `“${c.label}”`), did = checks.filter((c) => DID[c.key]).map((c) => DID[c.key]);
  return [names.length ? `Failed ${names.length === 1 ? "check" : "checks"}: ${names.join(", ")}` : "", ...did].filter(Boolean).map((t, i) => i ? t[0].toLowerCase() + t.slice(1) : t).join("; "); };
// Newer runs carry the cause in one word. Where that is only "a check failed" or "a rule of the file", the checks say more.
const CAUSE = { closed_on_nothing: "The gripper closed on nothing", never_touched: "It never touched anything", dropped: DID.drops, fell_off: "It fell off the table" };
// A lost grip and a part that tipped over keep what the engine knows about it (it was held too high), without how far off the
// brain was.
const lost = (r) => r.why.replace(/ The [\w ]+ was \d+ mm from where this brain .*$/, "").replace(/\.$/, "");
const base = (r) => ["lost_grip", "tipped_over"].includes(r.cause) ? lost(r) : CAUSE[r.cause] ?? (/^(One check|\d+ checks|Your own line|\d+ of your own lines) failed/.test(r.why) ? quoted(r.checks.filter((c) => !c.passed)) : r.why.split(". ")[0].replace(/\.$/, ""));
// A knock the brain couldn't have seen is the reason behind the reason, so it stays.
const whyShort = (r) => { const t = base(r), [knock] = r.why.match(/It was knocked at [\d.]+ s, after this brain's only look/) ?? []; return knock && !t.includes(knock) ? `${t}. ${knock}` : t; };
// Texts that differ only in their numbers become one, which says from where to where the numbers go: [[how many, text]], most first.
const NUMBER = /\d+(?:\.\d+)?/g;
export function merged(texts) {
  const rows = new Map();
  for (const t of texts) { const k = t.replace(NUMBER, "#"), row = rows.get(k) ?? { n: 0, seen: [] }; row.n++; (t.match(NUMBER) ?? []).forEach((x, i) => (row.seen[i] ??= []).push(+x)); rows.set(k, row); }
  return [...rows].sort((x, y) => y[1].n - x[1].n).map(([k, { n, seen }]) => { let i = 0; return [n, k.replace(/#/g, () => { const s = seen[i++], a = Math.min(...s), z = Math.max(...s); return a === z ? `${a}` : `${a} to ${z}`; })]; });
}
export const reasons = (runs) => merged(runs.filter((r) => "passed" in r && !r.passed).map(whyShort));
