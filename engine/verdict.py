"""The run itself: take a job file through its variations and give one plain verdict.

    python -m engine.verdict engine/jobs/tray.job             about 150 runs
    python -m engine.verdict engine/jobs/*.job --quick        about 45 runs each

It says whether the job HOLDS, the score, the worst case, and the smallest change that breaks it.
A job with a line `one at a time: grip, mass by 10 20 30 percent` under survive gets a table instead: each setting
changed alone, each step on the same starts as the job as written.
A job the check says will fail is not run unless you add --anyway. Everything is simulated.
"""
import argparse
import json
import os
import random
import runpy
import sys
from concurrent.futures import ProcessPoolExecutor

from .share import worker
from contextlib import nullcontext
from functools import cache
from pathlib import Path

from . import inside, job, run


NEEDS = dict(knock_at="knock", knock_high="knock")      # a setting that does nothing while another is zero: not worth runs to see that it breaks nothing


def _live(fields, base):
    """The settings worth trying. A part's shape is only varied when the job gives it one: 0 means it follows the width."""
    return [f for f in fields if not (f[0] in NEEDS and not base[NEEDS[f[0]]]) and f[0] != "knock_push"      # which kind of knock is the job's own choice, not trouble to add
            and not (f[0] in ("shape", "depth", "height", "offset") and not base[f[0]])]


def _amount(value, unit):
    return f"{value:.10g} {unit}".strip()


def _grade(spec, config, recording):
    """Use the job's own limits, including for probes outside the requested ranges."""
    task = run.TASKS[spec.task](config["settings"])
    units = job.columns(spec.task)
    rules = []
    for _, key, op, limit, _ in task.checks():
        if spec.done is None or op.startswith("never "):       # own lines under done replace the checks of the end; what the job forbids stays, as on the page (own.py)
            rules.append(("never" if op.startswith("never ") else "done", key, op.split()[-1], limit, None))
    for part, lines in (("done", spec.done or []), ("never", spec.never)):
        for i, (key, op, limit, _) in enumerate(lines):
            rules.append((part, key, op, limit, spec.line(f"{part}.{i}")))

    index = {key: i for i, key in enumerate(recording["columns"])}
    rows = recording["rows"]
    last = [row for row in rows if row[index["t"]] >= rows[-1][index["t"]] - task.HOLD]
    checks = []
    for part, key, op, limit, line in rules:
        upper = op in ("<=", ">")
        sample = rows if part == "never" else last
        got = (max if upper else min)(row[index[key]] for row in sample)
        margin = limit - got if upper else got - limit
        checks.append(dict(part=part, line=line, key=key, op=op, limit=limit, unit=units[key],
                           got=got, margin=round(margin, 9), passed=margin >= 0))
    return checks


@cache
def _slot(path):
    return runpy.run_path(path)["slot"] if path else nullcontext


def _attempt(args):
    spec, config = args
    slot = _slot(os.environ.get("ENGINE_SLOTS"))
    with slot():
        recording = run.run(config, True)
    checks = _grade(spec, config, recording)
    closest = min(checks, key=lambda c: (c["passed"], c["margin"]))
    done = recording.get("cause") not in run.REFUSED        # a run that never started passes no job, whatever its lines say
    return dict(config=config, passed=done and all(c["passed"] for c in checks), checks=checks, closest=closest, why=recording.get("why", ""),
                unknocked="knocked" in recording and recording["knocked"] is None)      # a knock was asked for and never came


def _variants(spec, base):
    """One setting at a time, then up to sixteen evenly spaced corner indices."""
    ranges = spec.survive
    yield base
    if not ranges:
        return
    for key, ends in ranges.items():
        for value in ends:
            yield base | {key: value}
    count = 2 ** len(ranges)
    for i in range(min(count, 16)):
        mask = i if count <= 16 else i * (count - 1) // 15
        yield base | {k: pair[(mask >> j) & 1] for j, (k, pair) in enumerate(ranges.items())}


def _search(fields, config, runs, batch, remaining, quick):
    # Compare changes as fractions of each setting's full range, so g and mm can compete.
    base = config["settings"]
    paths = []
    for k, label, _, low, high, step, unit in fields:
        for end in (low, high):
            if end == base[k]:
                continue
            # A scored case may already fail closer than the end, even if the end passes.
            stop = end
            for result in runs:
                c = result["config"]
                value = c["settings"][k]
                if (not result["passed"] and c["seed"] == config["seed"]
                        and c["settings"] == base | {k: value}
                        and 0 < (value - base[k]) / (stop - base[k]) < 1):
                    stop = value
            paths.append(dict(key=k, label=label, unit=unit, written=base[k], good=base[k],
                              bad=None, span=high-low, step=step, stop=stop))
    # Leave room for halving when many settings and seeds were requested.
    steps = 1 if quick else max(1, min(4, remaining() // max(1, len(paths)) - 1))
    for i in range(1, steps + 1):
        # a setting that is on or off has no steps between: it is tried once, at its other end
        pending = [(p, p["stop"] if p["key"] in job.ONOFF else round(p["written"] + (p["stop"] - p["written"]) * i / steps, 4))
                   for p in paths if p["bad"] is None and not (p["key"] in job.ONOFF and i > 1)]
        for (p, value), result in zip(pending, batch(pending)):
            p["good" if result["passed"] else "bad"] = value

    breaks = [p for p in paths if p["bad"] is not None]
    while remaining() > 0:
        pending = []
        for p in breaks:
            mid = round((p["bad"] + p["good"]) / 2, 4)
            if abs(p["bad"] - p["good"]) > p["step"] / 2 and mid not in (p["good"], p["bad"]) and p["key"] not in job.ONOFF:
                pending.append((p, mid))
        if not pending:
            break
        pending.sort(key=lambda pair: abs(pair[0]["good"] - pair[0]["written"]) / pair[0]["span"])
        pending = pending[:remaining()]
        for (p, value), result in zip(pending, batch(pending)):
            p["good" if result["passed"] else "bad"] = value
    for p in breaks:
        p["fraction"] = abs(p["bad"] - p["written"]) / p["span"]
    return sorted(breaks, key=lambda p: p["fraction"])


MOST = 600      # runs for a table of one setting at a time


def _single(spec, config, out, quick, progress):
    """One setting at a time, each step on the same starts as the job as written (the control).
    The starts are the job's seeds, and the places drawn from its ranges if it has any."""
    base, fields = config["settings"], {f[0]: f for f in run.fields(spec.task)}
    count = min(spec.seeds, 2) if quick else spec.seeds
    if spec.survive:
        from . import ranges        # it asks the check which corners come first
        starts = ranges.draw(config, {k: list(v) for k, v in spec.survive.items()}, count)
    else:
        starts = [run.clean(config | dict(seed=(spec.seed + i) % 10 ** 6)) for i in range(count)]
    rows = [dict(key=None, label="as written", percent=0, value=None, unit="")]
    for key in spec.single["keys"]:
        _, label, _, low, high, _, unit = fields[key]
        for percent in spec.single["steps"]:
            value = round(base[key] * (1 + percent / 100), 6)
            rows.append(dict(key=key, label=label, percent=percent, value=value, unit=unit, low=low, high=high, outside=not low <= value <= high))
    todo = [r for r in rows if not r.get("outside")]
    if len(todo) * len(starts) > MOST:
        out["problems"].append(dict(level="error", kind="budget", line=spec.line("single"), short=f"{len(todo) * len(starts)} runs asked for, {MOST} at most.",
                                    text=f"{len(todo) - 1} steps and the job as written, on {len(starts)} starts each, are {len(todo) * len(starts)} runs. A table takes {MOST} at most.",
                                    fix="Use fewer settings, steps or seeds."))
        return out
    # unknown to the brain: the world gets the step, and the brain goes on with the job's own value for that setting
    blind = lambda r: dict(believed=dict(config.get("believed", {}), **{r["key"]: base[r["key"]]})) if r["key"] and spec.single.get("unknown") else {}
    cases = [(spec, run.clean(dict(start, settings=dict(start["settings"], **({r["key"]: r["value"]} if r["key"] else {})), **blind(r)))) for r in todo for start in starts]
    workers = max(1, int(os.environ.get("ENGINE_WORKERS", 1)))
    with (ProcessPoolExecutor(workers, initializer=worker) if workers > 1 else nullcontext()) as pool:
        for result in (pool.map if pool else map)(_attempt, cases):
            result["phase"] = "job"
            out["runs"].append(result)
            if progress:
                progress("job", len(out["runs"]))
    runs, n = out["runs"], len(starts)
    control = [r["passed"] for r in runs[:n]]
    for i, r in enumerate(todo):
        got = [x["passed"] for x in runs[i * n:(i + 1) * n]]
        # against the control start by start: a count alone hides a step that loses two starts and wins two others
        r.update(passed=sum(got), total=n, lost=sum(c and not g for c, g in zip(control, got)), won=sum(g and not c for c, g in zip(control, got)))
    same = lambda r: (r["passed"], [(c["key"], round(c["got"], 6)) for c in r["checks"]])
    missed = sum(r["unknocked"] for r in runs)
    out.update(holds=all(r["passed"] for r in runs) and not missed, unknocked=missed, total=len(runs), passed=sum(r["passed"] for r in runs), worst=min(runs, key=lambda r: (r["passed"], sorted(c["margin"] for c in r["checks"]))),
               name=spec.name or spec.task, survive=list(spec.survive), simulated=True, seeds=count, requested_seeds=spec.seeds,
               table=rows, starts=n, unknown=bool(spec.single.get("unknown")), alike=n > 1 and all(same(r) == same(runs[0]) for r in runs[:n]))
    return out


def table(out, name="job"):
    """The table of one setting at a time, as text."""
    rows, n = out["table"], out["starts"]
    lines = [f"{name}: one setting at a time  (simulated, {out['total']} runs: {n} start{'s' * (n > 1)} for the job as written and for each step)",
             "  percent of the job's own value. The same starts in every row; \"lost\" are starts that pass as written and fail here."]
    if out.get("unknocked"):
        lines.append(f"  In {out['unknocked']} of these runs the knock never came, so they say nothing about surviving one.")
    if out.get("unknown"):
        lines.append("  The brain is not told: in each row the world has the new value and the brain goes on with the job's own.")
    wide = max(len(r["label"]) for r in rows) + 2
    lines.append(f"  {'setting':<{wide}}{'step':>7}  {'value':>12}  {'passed':>9}  against the job as written")
    for r in rows:
        if r["key"] is None:
            lines.append(f"  {'as written':<{wide}}{'':>7}  {'':>12}  {r['passed']:>3} of {n:<3}  the control")
        elif r.get("outside"):
            lines.append(f"  {r['label'].lower():<{wide}}{r['percent']:>+5g} %  {_amount(r['value'], r['unit']):>12}  {'not run':>9}  outside what the job takes ({_amount(r['low'], '')} to {_amount(r['high'], r['unit'])})")
        else:
            versus = ", ".join([f"lost {r['lost']}"] * bool(r["lost"]) + [f"won {r['won']}"] * bool(r["won"])) or "the same"
            lines.append(f"  {r['label'].lower():<{wide}}{r['percent']:>+5g} %  {_amount(r['value'], r['unit']):>12}  {r['passed']:>3} of {n:<3}  {versus}")
    if out["seeds"] < out["requested_seeds"]:
        lines.append(f"  {out['seeds']} of the {out['requested_seeds']} seeds asked for; leave out --quick for all.")
    if out["alike"]:
        lines.append(f"  {'Both' if n == 2 else f'All {n}'} starts of the job as written came out exactly alike: nothing in it is left to chance. For starts that differ, add a range under survive, like `shift: -60 to 60 mm`.")
    return "\n".join(lines)


def verdict(text, quick=False, progress=None, anyway=False):
    """Score requested variations only. Break probes are separate, at the written seed."""
    spec = job.read(text)
    # A range for a camera out of place (`misplaced top right: 0 to 20 mm`) is run by the page's batch. Here it is left
    # out for now, and the verdict says so: it is then a verdict without that range.
    from .ranges import camera
    cameras = [k for k in spec.survive if camera(k)]
    spec.survive = {k: v for k, v in spec.survive.items() if k not in cameras}
    problems = [p.dict() for p in spec.problems]
    try:
        from .check_job import check_text
    except ModuleNotFoundError as exc:
        if exc.name != __package__ + ".check_job":
            raise
    else:
        for p in check_text(text)["problems"]:
            if p not in problems:
                problems.append(p)
    out = dict(holds=False, passed=0, total=0, worst=None, breaks=[], runs=[], problems=problems, **(dict(cameras=cameras) if cameras else {}))
    errors = [p for p in problems if p["level"] == "error"]
    if errors and (not anyway or spec.bad() or getattr(spec, "outside", None)
                   or any(p["kind"] in ("file", "range") for p in errors)):
        return out
    if spec.done == [] and not spec.never:
        problems.append(dict(level="error", kind="file", line=spec.line("done"),
                             text="There are no checks.", fix="Remove the empty done section to use the usual checks."))
        return out
    config = run.clean(spec.config())
    if spec.single:
        return _single(spec, config, out, quick, progress)
    base = config["settings"]
    fields = _live(run.fields(spec.task), base)
    limit = 45 if quick else 150
    known = {}
    runs = out["runs"]

    def remaining():
        return limit - len(runs)

    def identify(settings, seed):
        return seed, tuple(round(settings[k], 4) for k in base)

    ends = sum(base[k] != end for k, _, _, lo, hi, *_ in fields for end in (lo, hi))
    points = {identify(settings, spec.seed): settings for settings in _variants(spec, base)}
    if spec.survive:
        rng = random.Random(spec.seed)
        room = (limit - ends) // spec.seeds - len(points)
        for _ in range(1 if quick else max(1, min(4, room))):
            settings = base | {k: rng.uniform(*pair) for k, pair in spec.survive.items()}
            points[identify(settings, spec.seed)] = settings
    # A quick preview keeps all setting combinations and shortens repeated attempts equally.
    seeds = min(spec.seeds, (limit - ends) // len(points)) if quick else spec.seeds
    if seeds < 1 or len(points) * seeds + ends > limit:
        fix = "Try without --quick." if quick else "Use fewer seeds or ranges."
        problems.append(dict(level="error", kind="budget", line=spec.line("seeds"),
                             text=f"The requested variations and search need more than {limit} runs.", fix=fix))
        return out
    out.update(seeds=seeds, requested_seeds=spec.seeds)
    cases = {}
    for settings in points.values():
        for i in range(seeds):
            seed = (spec.seed + i) % 1000000
            cases[identify(settings, seed)] = run.clean(config | dict(settings=settings, seed=seed))

    workers = max(1, int(os.environ.get("ENGINE_WORKERS", 1)))
    with (ProcessPoolExecutor(workers, initializer=worker) if workers > 1 else nullcontext()) as pool:
        def evaluate(todo, phase):
            inputs = [(spec, c) for c in todo.values()]
            results = (pool.map if pool else map)(_attempt, inputs)
            for key, result in zip(todo, results):
                result["phase"] = phase
                known[key] = result
                runs.append(result)
                if progress:
                    progress(phase, len(runs))

        def batch(pending):
            todo, ids = {}, []
            for p, value in pending:
                settings = base | {p["key"]: value}
                key = identify(settings, spec.seed)
                ids.append(key)
                if key not in known:
                    todo[key] = config | dict(settings=settings)
            evaluate(todo, "search")
            return [known[key] for key in ids]

        evaluate(cases, "job")
        # Many successful jobs tie at zero contacts. Use the next tightest check to break ties.
        worst = min(runs, key=lambda r: (r["passed"], sorted(c["margin"] for c in r["checks"])))
        # A pass without the knock that was asked for says nothing about surviving one, so such a job isn't called holding.
        missed = sum(r["unknocked"] for r in runs)
        out.update(holds=all(r["passed"] for r in runs) and not missed, unknocked=missed, total=len(runs), worst=worst,
                   passed=sum(r["passed"] for r in runs), name=spec.name or spec.task,
                   survive=list(spec.survive), simulated=True)
        if spec.thing:      # the job names an object: does it pass anywhere inside what is known of it, and which number decides
            names = {f[0]: f[1].lower() for f in run.fields(spec.task)}
            found = inside.judge(spec.thing, spec.survive, [(r["config"]["settings"], r["passed"]) for r in runs],
                                 [names[k] for k in spec.survive if k not in spec.thing["fields"]], list(names))
            if found:
                out["inside"] = found
        if runs[0]["passed"]:
            out["breaks"] = _search(fields, config, runs, batch, remaining, quick)
    return out


def _num(value, unit=""):
    """A number as a person would say it: whole when it is big, one decimal when it is small."""
    text = f"{value:.0f}" if abs(value) >= 20 else f"{round(value, 1):g}" if abs(value) >= 1 else f"{value:.2g}"
    return f"{text} {unit}".strip()


def _differs(config, base, fields):
    """How this attempt differs from the job as written, in the settings' own words."""
    parts = [f"{fields[k][1].lower()} {_num(v, fields[k][6])}" for k, v in config["settings"].items() if abs(v - base["settings"][k]) > 1e-9]
    return ", ".join(parts + [f"seed {config['seed']}"]) if parts or config["seed"] != base["seed"] else "as written"


def describe(out, name="job"):
    """The verdict on one screen. The check's own messages are printed by the caller."""
    if not out["total"]:
        return f"{name}: not run."
    if out.get("table"):
        return table(out, name)
    runs, base = out["runs"], out["runs"][0]["config"]
    task = base["task"]
    fields = {f[0]: f for f in run.fields(task)}
    label = {key: text for text, key, *_ in job.usual(task, base["settings"])} | job.NOTE
    scored = runs[:out["total"]]
    missed = out.get("unknocked", 0)
    lines = [f"{name}: {'HOLDS' if out['holds'] else 'NOT TESTED' if missed and out['passed'] == out['total'] else 'DOES NOT HOLD'}  (simulated, {len(runs)} runs)",
             f"  score        {out['passed']} of {out['total']} attempts passed"
             + (f" ({out['seeds']} of the {out['requested_seeds']} seeds asked for; leave out --quick for all)" if out["seeds"] < out["requested_seeds"] else "")]
    if missed:
        lines.append(f"  no knock     in {missed} of {out['total']} attempts the knock never came, so they say nothing about surviving one")
    if out.get("cameras"):
        lines.append("  cameras      the range for a camera out of place was not run here: this verdict is without it. The page's batch runs it")
    if out["passed"] == out["total"]:
        # the attempt that came nearest to a limit, counted as a share of that limit; lines with no room by nature (nothing touching) don't count
        room = lambda c: c["margin"] / abs(c["limit"]) if c["limit"] else float("inf")
        worst = min(scored, key=lambda r: min(map(room, r["checks"])))
        c = min(worst["checks"], key=room)
        if c["limit"]:
            lines.append(f"  worst case   {_differs(worst['config'], base, fields)}: {label.get(c['key'], c['key']).lower()}, {_num(c['got'], c['unit'])} against a limit of {_num(c['limit'], c['unit'])}")
    else:
        failed, reasons = [r for r in scored if not r["passed"]], {}
        for r in failed:        # one line per reason, with how many attempts and the first of them
            c = min(r["checks"], key=lambda c: c["margin"])
            why = r["why"] or f"{label.get(c['key'], c['key'])}: {_num(c['got'], c['unit'])}, limit {_num(c['limit'], c['unit'])}."
            reasons.setdefault(why, []).append(r)
        for i, (why, group) in enumerate(sorted(reasons.items(), key=lambda kv: -len(kv[1]))[:4]):
            first = _differs(group[0]["config"], base, fields)
            lines.append(f"  {'fails' if i == 0 else '     '}        {len(group)} attempt{'s' * (len(group) > 1)}: {why} (first: {first})")
    if not runs[0]["passed"]:
        lines.append("  breaks when  it already fails as written")
    else:
        for i, p in enumerate(out["breaks"][:3]):
            way = "reaches" if p["bad"] > p["written"] else "drops to"
            lines.append(f"  {'breaks when' if i == 0 else '           '}  {p['label'].lower()} {way} about {_num(p['bad'], p['unit'])} (written: {_num(p['written'], p['unit'])}, still passes at {_num(p['good'], p['unit'])})")
        rest = len(fields) - len({p["key"] for p in out["breaks"]})
        if not out["breaks"]:
            lines.append("  breaks when  nothing inside the limits broke it, one setting at a time")
        elif rest:
            lines.append(f"               the other {rest} settings did not break it anywhere inside their limits")
    if out.get("inside"):
        lines.append(f"  the object   {out['inside']['line']}")
        lines += [f"               {said}" for said in out["inside"]["more"]]
    errors = [p for p in out["problems"] if p["level"] == "error"]
    warnings = [p for p in out["problems"] if p["level"] == "warning"]
    if errors and all(p["kind"] == "survive" for p in errors):
        lines.append(f"  the check    said it is fine as written but would not survive its ranges: {'right' if runs[0]['passed'] and not out['holds'] else 'WRONG'}")
    elif errors:
        lines.append(f"  the check    said it would fail as written: {'right' if not runs[0]['passed'] else 'WRONG, it passed'}")
    elif warnings:
        lines.append(f"  the check    could not call it; as written it {'passed' if runs[0]['passed'] else 'failed'}")
    elif any(p["kind"] == "unknown" for p in out["problems"]):
        lines.append("  the check    has no rules for this yet")
    else:
        lines.append(f"  the check    said nothing stops it: {'right' if runs[0]['passed'] else 'WRONG, it failed as written'}")
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path, nargs="+")
    parser.add_argument("--quick", action="store_true", help="About 45 runs instead of about 150.")
    parser.add_argument("--anyway", action="store_true", help="Run a job even if the check says it will fail.")
    parser.add_argument("--json", action="store_true")
    args = parser.parse_args()
    from .check_job import check_text, report
    show = sys.stderr.isatty()

    def progress(phase, n):
        if show:
            print(f"\r{'Trying the variations' if phase == 'job' else 'Looking for what breaks it'}: {n} runs", file=sys.stderr, end="", flush=True)

    bad = 0
    for i, path in enumerate(args.file):
        try:
            text = path.read_text()
        except (OSError, UnicodeError):
            parser.error(f"Can't read {path}. Check its name and that it is plain text.")
        if n := len(job.read(text).cases):
            print(f"{path}: the {n} runs under `cases:` are not part of this. For those: python -m engine.cases {path}", file=sys.stderr)
        result = verdict(text, args.quick, progress, args.anyway)
        if show and result["runs"]:
            print("\r" + " " * 60 + "\r", file=sys.stderr, end="")
        bad |= not result["holds"]
        if args.json:
            print(json.dumps(result))
            continue
        found = check_text(text)
        if i:
            print()
        if found["problems"]:
            print(report(str(path), found, sys.stdout.isatty()) + "\n")
        if result["runs"]:
            print(describe(result, str(path)))
        elif not found["ok"]:
            print(f"{path}: not run. Add --anyway to run it and see whether the check was right.")
        else:
            print("\n".join(p["text"] + " " + p.get("fix", "") for p in result["problems"] if p["level"] == "error"))
    sys.exit(bad)


if __name__ == "__main__":
    main()
