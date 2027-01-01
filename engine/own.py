"""A job file's own lines under done: and never:, for runs started from the page.

    done:
      off <= 20 mm        # replaces the job's usual idea of done
    never:
      drop                # comes on top of what the job itself forbids

lines(job) gives them as the page carries them: dict(done=[[key, op, limit], ...] or None, never=[[key, op, limit], ...]).
done is None when the file leaves the job's usual checks in place. run(config, own) is the engine's run judged by
them, with every line in `checks` in the same form as the usual ones (label, need, got, passed), so a table of checks,
a batch and a CSV need no special case. Each own line carries own=True, and the result says which lines judged it.
"""
from . import job as jobfile
from .run import ASIDE, REFUSED, TASKS, fields, run as engine_run, shown

KEEP = ("config", "grippers", "passed", "why", "cause", "miss_mm", "checks", "seconds", "tries", "drops", "slid", "notes", "own", "made_with", "products", "unused_settings", "unused_cameras", *ASIDE)      # what a run without its recording has


def lines(spec):
    """From a job file that was read: its own lines, or None if it has none."""
    if spec.done is None and not spec.never:
        return None
    return dict(done=None if spec.done is None else [[k, op, limit] for k, op, limit, _ in spec.done],
                never=[[k, op, limit] for k, op, limit, _ in spec.never])


def checked(task, own):
    """The lines the page sent, checked against what a run of this job records. Raises ValueError in words.
    Gives dict(done, never) with tuples, or None if there is nothing in it."""
    if not own:
        return None
    if not isinstance(own, dict):
        raise ValueError("The job's own lines have to come as done and never")
    can = jobfile.columns(task)
    out = dict(done=None, never=[])
    for part, ops in (("done", ("<=", ">=")), ("never", ("<", ">"))):
        rows = own.get(part)
        if rows is None:
            continue
        if not isinstance(rows, list):
            raise ValueError(f"The lines under {part} have to be a list")
        kept = []
        for row in rows:
            if not isinstance(row, (list, tuple)) or len(row) < 3:
                raise ValueError(f"A line under {part} needs what is read, the sign and the limit")
            key, op, limit = row[:3]
            if key not in can:
                raise ValueError(f"A run of this job doesn't record anything called {key}")
            if op not in ops:
                raise ValueError(f"Under {part} use {ops[0]} or {ops[1]}")
            if isinstance(limit, bool) or not isinstance(limit, (int, float)):
                raise ValueError(f"The limit for {key} has to be a number")
            kept.append((key, op, float(limit)))
        out[part] = kept if kept or part == "never" else None        # an empty done: means the usual checks, not none at all
    if out["done"] is None and not out["never"]:
        return None
    return out


def _label(task, settings, key):
    usual = {k: label for label, k, *_ in jobfile.usual(task, settings)}
    return usual.get(key) or jobfile.NOTE.get(key) or key


def for_file(task, settings, own):
    """The same lines as job.write wants them (with units and labels), so the file keeps them when the form changes."""
    own = checked(task, own)
    if not own:
        return None, ()
    can = jobfile.columns(task)
    row = lambda key, op, limit: (key, op, limit, can[key], _label(task, settings, key))
    return (None if own["done"] is None else [row(*r) for r in own["done"]]), [row(*r) for r in own["never"]]


def judge(result, own):
    """A finished run with its recording, judged by the file's own lines. Lines under done replace the job's usual
    checks of the end; lines under never come on top of what the job itself forbids."""
    config = result["config"]
    task = TASKS[config["task"]](config["settings"])
    own = checked(config["task"], own)
    if not own:
        return result
    can = jobfile.columns(config["task"])
    index = {key: i for i, key in enumerate(result["columns"])}
    rows = result["rows"]
    last = [r for r in rows if r[index["t"]] >= rows[-1][index["t"]] - task.HOLD]
    usual = result["checks"]
    gave_up = result.get("cause") in REFUSED        # then no line can make it a pass, and the refusal stays the reason
    # the usual checks come in the order the job lists them; of those, what it forbids at any time always stays
    kept = usual if own["done"] is None else [c for c, (_, _, op, *_) in zip(usual, task.checks()) if op == "never >"]
    mine = []
    for part in ("done", "never"):
        for key, op, limit in own[part] or []:
            unit = can[key]
            u = f" {unit}" if unit else ""
            some = rows if part == "never" else last
            values = [r[index[key]] for r in some]
            if op in ("<=", ">"):       # nothing may be above the limit
                got, good = max(values), max(values) <= limit
                need = f"at most {limit:g}{u}" + (" in any reading" if part == "never" else "")
            else:
                got, good = min(values), min(values) >= limit
                need = f"at least {limit:g}{u}" + (" in any reading" if part == "never" else "")
            if key == "drops" and part == "never" and limit == 0:
                need = "never"
            mine.append(dict(label=_label(config["task"], config["settings"], key), key=key, passed=bool(good), got=shown(got, limit, good),
                             limit=limit, need=need, unit=unit, own=True, part=part))
    checks = kept + mine
    passed = all(c["passed"] for c in checks) and not gave_up
    why, cause = result["why"], result.get("cause", "")
    bad = [c for c in mine if not c["passed"]]
    if gave_up:
        pass
    elif passed:
        why = cause = ""
    elif bad and (result["passed"] or all(c["passed"] for c in kept)):
        times = lambda n: "once" if n == 1 else "twice" if n == 2 else f"{n:g} times"
        said = lambda c: (f"it dropped what it was holding {times(c['got'])}, and the file says never" if c["need"] == "never" else
                          f"{c['label'][0].lower()}{c['label'][1:]}, measured {c['got']:g}{' ' + c['unit'] if c['unit'] else ''}, needed {c['need']}")
        why = ("Your own line failed: " if len(bad) == 1 else f"{len(bad)} of your own lines failed: ") + "; ".join(said(c) for c in bad) + "."
        cause = "own_rule"
    elif not why:
        cause = "checks"
        left = [c for c in checks if not c["passed"]]
        why = ("One check failed: " if len(left) == 1 else f"{len(left)} checks failed: ") + "; ".join(
            f"{c['label'][0].lower()}{c['label'][1:]}, measured {c['got']:g} {c['unit']}, needed {c['need']}".replace("  ", " ") for c in left) + "."
    return dict(result, checks=checks, passed=passed, why=why, cause=cause,
                own=dict(done=None if own["done"] is None else [list(r) for r in own["done"]], never=[list(r) for r in own["never"]]))


def run(config, own=None, record=True):
    """The engine's run, judged by the job file's own lines if there are any. The lines are read off the whole
    recording, so the run is always recorded and the recording dropped again where it wasn't asked for."""
    if not checked(config["task"], own):
        return engine_run(config, record)
    result = judge(engine_run(config, True), own)
    return result if record else {k: result[k] for k in KEEP if k in result}
