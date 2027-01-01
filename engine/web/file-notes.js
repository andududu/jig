// Put reproducibility details into the MP4 comment without exposing server addresses or private notes.
export function filmNote(runs) {
  return JSON.stringify({ simulated: true, runs: runs.map((r) => {
    const c = r.config, sim = c.sim ?? "mujoco";
    return { run: r.id, simulator: sim, simulator_version: r.made_with?.[sim] ?? "not recorded",
      jig_version: r.made_with?.jig ?? "not recorded", seed: c.seed, robot: c.body, brain: c.brain, task: c.task,
      settings: c.settings, scan: c.scan, sensors: c.sensors, passed: r.passed, cause: r.cause };
  }) });
}

// Include the batch id so two trials with the same settings do not overwrite one another.
export function reportName(task, setups) {
  const safe = (s, limit) => String(s).normalize("NFKD").replace(/[\u0300-\u036f]/g, "")
    .replace(/[^a-zA-Z0-9.]+/g, "-").slice(0, limit).replace(/^[-.]+|[-.]+$/g, "");
  const fields = ["object", "arm", "hand", "force", "sim", "brain"];
  const values = fields.map((key) => [...new Set(setups.map((s) => s[key]).filter(Boolean))]
    .map((v) => safe(v, key === "object" && setups.length === 1 ? 40 : 24)).join("-vs-"));
  const ids = setups.map((s) => safe(s.id, 24)).join("-");
  return [safe(task, 18), ...values].filter(Boolean).join("-").slice(0, 187) + "-" + ids + ".html";
}
export function differences(setups) {
  return setups.map((s, i) => {
    const other = setups[1 - i];
    const names = ["object", "arm", "hand", "force", "sim", "brain"]
      .filter((k) => s[k] && s[k] !== other[k]).map((k) => s[k]);
    if (names.length) return names.join(" · ");
    // Same hardware and controller. Prefer the actual test setting to a storage id.
    const changed = Object.keys(s.inputs ?? {}).filter((k) => s.inputs[k] !== other.inputs?.[k]);
    return changed.slice(0, 2).map((k) => s.inputs[k]).join(" · ") || s.id;
  });
}
