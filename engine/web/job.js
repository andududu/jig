// The main page owns the form and checks physical limits. This editor checks the file.
// draws: the page sends this box's `survive` along when it starts many runs (see the last line). Until it says so,
// a file with ranges is refused, because all its runs would use one value.
// told: called when `survive` may have changed, so the page can say so next to its button.
// grades: the page sends this box's `own` (the file's own lines under done: and never:) along with every run, so they
// are judged: api("/api/run", { ...chosen(), own }). Until it says so, a file with such lines is refused.
export function mountJob(host, { api, chosen, choose, draws = false, grades = false, told = () => {}, fresh = () => {} }) {      // fresh(): the saved objects may be others now
  const panel = document.createElement("details");
  panel.className = "job-file box";
  panel.innerHTML = `
    <summary>Job file</summary>
    <div class="job-tools">
      <button type="button" class="job-save">Save job</button>
      <button type="button" class="job-open">Open job</button>
      <input type="file" accept=".job" hidden>
      <span class="dim">Drop a .job file here or edit the text. Valid changes update the settings.</span>
    </div>
    <textarea rows="19" aria-label="Job file text" spellcheck="false" wrap="off" autocapitalize="off" autocomplete="off"></textarea>
    <div class="job-messages" role="status" aria-live="polite"></div>`;
  host.classList.add("job-host");
  host.replaceChildren(panel);
  const find = selector => panel.querySelector(selector);
  const text = find("textarea"), messages = find(".job-messages"), picker = find("input");
  const save = find(".job-save");
  const form = document.getElementById("form"), settings = document.getElementById("settings");
  let version = 0, timer, seed = 0, dirty = false, reading = null, kept = false, loose = false;      // loose: the text names an object the engine wasn't asked to keep, because somebody was still typing
  // What the file says the job has to survive: { mass: [600, 900] }. "Run 20 variations" draws from these.
  let survive = null, seeds = 1, over = "";
  // The file's own lines: { done: [["off", "<=", 20]] or null, never: [["drops", ">", 0]] }, or null if it has none.
  let own = null;
  const some = ranges => ranges && Object.keys(ranges).length ? ranges : null;

  // While the file has an error nothing may run: a run would use the last good settings and look like an answer to the file.
  const run = ["go", "many", "compare"].map(id => document.getElementById(id)).filter(Boolean);
  const why = document.createElement("p");
  why.className = "job-blocks";
  why.hidden = true;
  run[0]?.before(why);
  let blocked = false;
  function block(on) {
    blocked = on;
    why.hidden = !on;
    if (on) why.textContent = "The job file has an error, so nothing runs. Fix the red line in it, or press Reset.";
    for (const button of run) button.setAttribute("aria-disabled", String(on));
  }

  function change() {
    clearTimeout(timer);
    messages.replaceChildren();
    reading = null;
    return ++version;
  }

  function explain(problems) {
    const lines = text.value.split("\n");
    messages.replaceChildren();
    if (survive && !problems.some(p => p.level === "error")) {
      const row = document.createElement("div");
      row.className = "job-note";
      row.textContent = "Run 20 variations draws from these ranges: " + over + ".";
      messages.append(row);
    }
    for (const p of problems) {
      const row = document.createElement("div");
      row.className = "job-" + p.level;
      if (p.line) {
        const line = document.createElement("code");
        line.textContent = "Line " + p.line + "  " + lines[p.line - 1];
        row.append(line);
      }
      row.append([p.text, p.fix].filter(Boolean).join(" ").replaceAll("`", ""));
      messages.append(row);
    }
    const first = problems.find(p => p.line);
    if (first) {
      text.scrollTop = (first.line - 3) * parseFloat(getComputedStyle(text).lineHeight);
      text.scrollLeft = 0;
    }
  }

  function refresh() {
    const at = change();
    block(false);
    dirty = loose = false;
    save.disabled = true;
    text.readOnly = true;
    timer = setTimeout(async () => {
      try {
        const config = chosen();
        seed = config.seed ?? seed;
        // The ranges stay while the settings change. The ones the job no longer has come back dropped.
        const result = await api("/api/job/write", { ...config, seed, ...(survive ? { survive, seeds } : {}), ...(own ? { own } : {}) });
        if (at !== version) return;
        text.value = result.text;
        survive = some(result.survive); over = result.over ?? ""; own = result.own ?? null; told();
        text.readOnly = save.disabled = false;
        if (survive) explain([]);
      } catch (error) {
        if (at !== version) return;
        text.value = "";
        messages.textContent = error.message;
      }
    }, 80);
  }

  // Both reset and opening a past run rebuild the settings without an input event.
  const observer = new MutationObserver(refresh);
  if (settings) observer.observe(settings, { childList: true });
  form?.addEventListener("input", refresh);
  form?.addEventListener("change", refresh);

  async function apply(at, keep) {
    try {
      const result = await api("/api/job/read", { text: text.value, draws, grades, ...keep ? { keep } : {} });
      if (keep && result.config?.object) await fresh();
      if (at !== version) return false;
      const problems = result.problems.filter(p => p.kind === "file" || p.kind === "range" || p.kind === "survive");
      const fine = result.config && !problems.some(p => p.level === "error" && p.kind !== "survive");
      survive = fine ? some(result.survive) : null; seeds = result.seeds ?? 1; over = result.over ?? ""; own = fine ? result.own ?? null : null; told();
      explain(problems);
      block(!fine);
      if (!fine) return false;
      seed = result.config.seed ?? 0;
      choose(result.config);
      // Keep names, comments and custom conditions in the file just read.
      observer.takeRecords();
      dirty = false; loose = !keep && !!result.config.object;
      return true;
    } catch (error) {
      if (at === version) { messages.textContent = error.message; block(true); }
      return false;
    }
  }

  function read(keep = false) {
    clearTimeout(timer);
    if (reading && (kept || !keep)) return reading;
    kept = keep;
    return reading = apply(version, keep);
  }
  text.oninput = () => {
    change();
    dirty = true;
    timer = setTimeout(read, 250);
  };
  // A click immediately after typing must not run the previous settings.
  form?.addEventListener("submit", async event => {
    if (!dirty && !loose) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const at = version;
    if (await read(true) && at === version) form.requestSubmit(event.submitter ?? undefined);
    else if (at === version) {
      panel.open = true;
      messages.scrollIntoView({ block: "nearest" });
    }
  }, true);

  // The same for the buttons that start many runs: they must draw from the ranges just typed, and not run at all on a file with an error.
  document.addEventListener("click", async event => {
    const button = event.target.closest?.("#many, #compare");
    if (!button || (!dirty && !blocked && !loose)) return;
    event.preventDefault();
    event.stopImmediatePropagation();
    const at = version;
    if (await read(true) && at === version) button.click();
    else if (at === version) {
      panel.open = true;
      messages.scrollIntoView({ block: "nearest" });
    }
  }, true);

  save.onclick = () => {
    const name = text.value.match(/^(?:name|job):[ \t]*([^#\n]+)/im)?.[1].trim()
      || text.value.match(/^task:[ \t]*([a-z0-9_-]+)/im)?.[1] || chosen().task;
    const link = document.createElement("a");
    link.download = name.replace(/[^a-z0-9_-]+/gi, "-") + ".job";
    link.href = URL.createObjectURL(new Blob([text.value], { type: "text/plain;charset=utf-8" }));
    link.click();
    setTimeout(() => URL.revokeObjectURL(link.href), 1000);
  };

  async function openFile(file) {
    if (!file) return;
    panel.open = true;
    if (!/\.job$/i.test(file.name) || file.size > 65536) {
      messages.textContent = "Choose a .job file up to 64 KB.";
      return;
    }
    const at = change();
    try {
      const source = await file.text();
      if (at !== version) return;
      text.value = source;
      text.readOnly = save.disabled = false;
      dirty = true;
      await read(true);
    } catch (error) {
      if (at === version) messages.textContent = error.message;
    }
  }
  find(".job-open").onclick = () => picker.click();
  picker.onchange = () => { openFile(picker.files[0]); picker.value = ""; };
  panel.ondragover = event => {
    if (!event.dataTransfer.types.includes("Files")) return;
    event.preventDefault();
    panel.classList.add("dropping");
  };
  panel.ondragleave = event => {
    if (!panel.contains(event.relatedTarget)) panel.classList.remove("dropping");
  };
  panel.ondrop = event => {
    panel.classList.remove("dropping");
    if (!event.dataTransfer.files.length) return;
    event.preventDefault();
    openFile(event.dataTransfer.files[0]);
  };
  refresh();
  // survive: null, or the ranges to send along when many runs are started: api("/api/batch", { ...chosen(), count, survive })
  // forget: starting over also drops the ranges.
  // own: null, or the file's own lines to send along with every run and batch
  // vary: a range typed in the form, [low, high], or null for one value again. It becomes a line of the file.
  return { refresh, vary(key, range) { const { [key]: _, ...rest } = survive ?? {}; survive = some(range ? { ...rest, [key]: range } : rest); if (!survive) over = ""; refresh(); told(); },
    forget() { survive = null; over = ""; own = null; told(); },
    // judge: a run was opened that had these lines (or none), so the file says them too
    judge(lines) { own = lines ?? null; }, get seed() { return seed; }, get survive() { return survive; }, get over() { return over; }, get own() { return own; } };
}
