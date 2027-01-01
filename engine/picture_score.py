"""Score a brain on the starts held back for one job and arm.

    python -m engine.picture_score act watch camera        passes out of 50
    python -m engine.picture_score diffusion --seeds 3     three goes at the 50, each with its own seed, for a model that rolls dice
    python -m engine.picture_score act --check             do the pictures matter? black ones, then ones from another start
    python -m engine.picture_score act --check-far         the stricter second half: pictures from the start furthest away sideways
    python -m engine.picture_score diffusion --task drawer --told-other   does it use what it is told? it is told another opening than the job asks
    python -m engine.picture_score act --watch             a quick look on 12 other starts, for choosing a checkpoint

    python -m engine.picture_score diffusion --task stack --body panda --dataset stack-panda
    python -m engine.picture_score diffusion --task tray --body panda --knocks
"""
import argparse
import json
import time
from pathlib import Path

import numpy as np

from . import brains
from .brains.base import NoAnswer
from .picture_eval import MODELS, cameras_for, options, starts_for
from .picture_starts import config
from .picture_told import mirrored
from .views import DEFAULT
from .record import episode
from .run import run

SCORES = Path(__file__).resolve().parent / "pictures"


def blinded(key, how, other=None):
    """The same brain with its pictures replaced: all black, or filmed at another start."""
    kind = brains.KINDS[key]

    def pictures(self, now):
        real = kind.pictures(self, now)
        if how == "black":
            return {c: np.zeros_like(p) for c, p in real.items()}
        i = min(round(now.t * 10), len(next(iter(other.values()))) - 1)
        return {c: other[c][i] for c in real}

    name = f"{key}_{how}"
    brains.KINDS[name] = type(name, (kind,), dict(pictures=pictures, key=key))    # same key: it asks for the same weights
    brains.BRAINS[name] = brains.BRAINS[key]
    return name


def mistold(key):
    """The same brain, told the wrong number: asked for 130 mm it hears 70. A model that uses the number follows it."""
    kind = brains.KINDS[key]
    name = f"{key}_mistold"
    brains.KINDS[name] = type(name, (kind,), dict(asked=lambda self: mirrored(self.job, self.task.s), key=key))
    brains.BRAINS[name] = brains.BRAINS[key]
    return name


def closings(grips, times=None, held=0.0):
    """How often the gripper was told to close in one run, counted from the commands alone.

    A yardstick beside the run's own count of tries: it needs no contact. One closing is an ordinary grip; two means
    the brain opened the hand and closed it again. A trained model sometimes flips the grip for a single command at
    the seam between two looks, which no finger follows; with times and held (seconds), a closing counts only if the
    hand was told to stay open at least that long before it."""
    if not grips or max(grips) - min(grips) < 0.05:
        return 0
    middle = (max(grips) + min(grips)) / 2
    closed = [g > middle for g in grips]
    count, opened_at = int(closed[0]), None if closed[0] else (times[0] if times else 0)
    for i in range(1, len(closed)):
        if closed[i] and not closed[i - 1]:
            first = count == 0 and opened_at == (times[0] if times else 0)
            if not held or not times or first or times[i] - opened_at >= held - 1e-9:
                count += 1
        elif not closed[i] and closed[i - 1]:
            opened_at = times[i] if times else i
    return count


def attempt(config):
    """One run. A model that answered too late or not at all is asked again; a busy computer is not a miss.

    The run itself says where the hand was when the knock came (at_knock: above_mm over the knocked part, touched).
    Added here from the last moment at or before a knock set by the clock: t, hand_z (mm above the table) and touch
    (how many places the arm touched an object), so rows scored before the run reported it can be read the same way:
    above_mm is hand_z less the part's centre height, touched is touch of 1 or more."""
    settings = config.get("settings", {})
    knock_at = settings.get("knock_at") if settings.get("knock") else None
    for go in range(4):
        grips, times, before = [], [], {}

        def watch(now, move, done):
            grips.append(float(move.grip))
            times.append(float(now.t))
            if knock_at is not None and now.t <= knock_at + 1e-9:
                before.update(t=round(float(now.t), 3), hand_z=round(float(now.hand[2]) * 1000, 1), touch=int(now.touch))

        try:
            r = run(config, False, watch)
            r["closings"], r["closings_held"] = closings(grips), closings(grips, times, 0.3)
            r["at_knock"] = {**before, **(r.get("at_knock") or {})} or None       # the run's own two numbers (above_mm, touched) stay; t, hand_z and touch are added
            return r
        except NoAnswer as e:
            print(f"   no answer ({e}); trying this start again", flush=True)
            time.sleep(10)
    raise SystemExit("The model server did not answer four times in a row. Nothing was counted for this start.")


def own(seed, index):
    """Each start gets a run seed of its own. The run's seed also draws the changed light, colours and cameras, so one
    seed for a whole pass would give every start the same look."""
    return seed * 1000 + index


def kind_of(name):
    """'early-negative 7' is case 7 of the kind 'early-negative'."""
    words = name.rsplit(" ", 1)
    return words[0] if len(words) == 2 and words[1].isdigit() else name


def tally(rows):
    """Passes by run and by case. A model throws dice, so a case counts as held only if every draw of it passed."""
    cases = {}
    for r in rows:
        cases.setdefault(r["number"], []).append(bool(r["passed"]))
    count = lambda rule: sum(rule(v) for v in cases.values())
    return dict(passed=sum(bool(r["passed"]) for r in rows), of=len(rows), cases=len(cases),
                every_draw=count(all), some_draws=count(lambda v: any(v) and not all(v)), no_draw=count(lambda v: not any(v)))


def numbered(key, file, draws=3, sim="mujoco", *, draw_index=None, case_slice=None):
    """Score one brain on a job file's fixed, numbered cases (engine/hard/*.job).

    A script runs each case once, with the case's own seed. A model that samples runs each case `draws` times, with the
    case's seed times 1000 plus the draw; each of those runs also gets its own light, colours and camera mounts.
    Pass draw_index to run just that zero-based draw. Use a separate output file for each part.
    A slice of 50:100 scores cases 51 through 100, keeping their original numbers and seeds."""
    from .job import read
    job = read(Path(file).read_text())
    if job.bad() or not job.cases:
        raise SystemExit(f"{file}: " + ("; ".join(p.text for p in job.bad()) or "there is no `cases:` part in it"))
    first, stop = 0, len(job.cases)
    if case_slice is not None:
        try:
            first, stop = map(int, case_slice.split(":"))
        except ValueError:
            raise SystemExit("Expected --slice A:B with two integer indices.") from None
        if not 0 <= first < stop <= len(job.cases):
            raise SystemExit(f"Choose a nonempty slice within 0:{len(job.cases)}.")
    model = key in MODELS
    if model:
        brains.KINDS.setdefault(key, MODELS[key])
        brains.BRAINS.setdefault(key, dict(name=MODELS[key].name))
    rows = []
    draw_numbers = [draw_index] if model and draw_index is not None else range(draws if model else 1)
    for draw in draw_numbers:
        for n, (case, config) in enumerate(zip(job.cases, job.configs()), 1):
            if not first < n <= stop:
                continue
            seed = config["seed"] * 1000 + draw if model else config["seed"]
            r = attempt(dict(config, brain=key, seed=seed, **({} if sim == "mujoco" else dict(sim=sim))))
            rows.append(dict(number=n, name=case["name"], kind=kind_of(case["name"]), draw=draw, run_seed=seed, passed=r["passed"], why=r["why"],
                             tries=r.get("tries", 1), drops=r.get("drops", 0), closings=r.get("closings"), closings_held=r.get("closings_held"), at_knock=r.get("at_knock"),
                             got={c["key"]: c["got"] for c in r.get("checks", []) if isinstance(c, dict) and "key" in c}))
            print(f"{key} {Path(file).stem} draw {draw} case {n}/{len(job.cases)} ({case['name']}) {'passed' if r['passed'] else 'failed'} {r['why']}", flush=True)
    kinds = list(dict.fromkeys(r["kind"] for r in rows))
    return dict(tally(rows), by_kind={k: tally([r for r in rows if r["kind"] == k]) for k in kinds}, draws=len(draw_numbers), rows=rows)


def score(key, starts, how=None, seed=0, *, task="tray", body="panda", first=0, sim="mujoco"):
    passed, rows = 0, []
    if key in MODELS:
        cameras = cameras_for(key, task, body) or DEFAULT
        # A checkpoint can be scored before it has a record for the public menu.
        brains.KINDS.setdefault(key, MODELS[key])
        brains.BRAINS.setdefault(key, dict(name=MODELS[key].name))
    elif how:
        raise ValueError("Picture checks need a picture model.")
    for i, s in enumerate(starts):
        brain = key
        if how == "told other":
            brain = mistold(key)
        elif how == "black":
            brain = blinded(key, "black")
        elif how in ("other", "far"):
            j = (i + len(starts) // 2) % len(starts)        # another start from the same list
            if how == "far":    # the one furthest away sideways: two starts a few millimetres apart show nearly the same pictures
                j = max(range(len(starts)), key=lambda k: abs(starts[k]["shift"] - s["shift"]))
            film = episode(config(starts[j], seed=own(seed, first + j), task=task, body=body), cameras=cameras)["photos"]
            brain = blinded(key, how, film)
        r = attempt(dict(config(s, brain, own(seed, first + i), task, body), **({} if sim == "mujoco" else dict(sim=sim))))
        passed += r["passed"]
        # cleanly: passed at the first try without dropping what it held
        rows.append(dict(start=s, seed=seed, run_seed=own(seed, first + i), passed=r["passed"], why=r["why"], tries=r.get("tries", 1), drops=r.get("drops", 0),
                         cleanly=bool(r["passed"] and r.get("tries", 1) == 1 and not r.get("drops", 0)),
                         closings=r.get("closings"),     # how often the gripper was told to close: a count from the commands alone
                         closings_held=r.get("closings_held"),     # the same, ignoring a closing after less than 0.3 s of "open"
                         at_knock=r.get("at_knock"),     # the hand's height and touch at the last moment before the knock
                         got={c["key"]: c["got"] for c in r.get("checks", []) if isinstance(c, dict) and "key" in c}))    # what each check measured
        print(f"{key} {task}-{body}{' ' + how if how else ''} seed {seed} {i + 1}/{len(starts)} {'passed' if r['passed'] else 'failed'} {r['why']}", flush=True)
    return passed, rows


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    p.add_argument("brains", nargs="+")
    options(p)
    split = p.add_mutually_exclusive_group()
    split.add_argument("--watch", action="store_true", help="use the watching list for choosing a checkpoint")
    split.add_argument("--knocks", action="store_true", help="use the second tray test with varying knock times")
    p.add_argument("--output", type=Path, help="write to this file instead of the score file for this job and arm")
    p.add_argument("--check", action="store_true")
    p.add_argument("--check-far", action="store_true", help="pictures filmed at the start furthest away sideways in the list, not at start i+half")
    p.add_argument("--told-other", action="store_true", help="tell the model another number than the job asks (drawer: the opening mirrored around 100 mm)")
    p.add_argument("--cases", type=Path, help="score on a job file's numbered cases instead of a list of starts; --seeds is then the draws per case for a model (use 3), a script runs each case once")
    p.add_argument("--sim", default="mujoco", help="the simulator that does the physics; the pictures are always drawn the same way")
    p.add_argument("--seeds", type=int, default=1, help="go through the starts this many times, each with its own seed for the model's dice")
    p.add_argument("--weights", default="", help="a note on which weights were loaded, kept with the score")
    p.add_argument("--seed", type=int, help="use just this seed (with --cases, one model draw counting from 0). Use a separate output file per seed")
    p.add_argument("--slice", help="score only starts A up to B of the list, written A:B: for running a long score in parts")
    args = p.parse_args()
    if args.seeds < 1:
        p.error("Choose at least one seed.")
    if args.cases:
        if args.seed is not None and not 0 <= args.seed < 1000:
            p.error("Choose a draw from 0 to 999.")
        if not args.output:
            p.error("Say where the rows go with --output.")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        table = json.loads(args.output.read_text()) if args.output.exists() else {}
        for key in args.brains:
            if key not in MODELS and key not in brains.KINDS:
                p.error(f"Got {key}, which is neither a picture model nor a known brain.")
            result = numbered(key, args.cases, args.seeds, args.sim, draw_index=args.seed, case_slice=args.slice)
            table.setdefault(args.cases.stem, {})[key] = dict(result, weights=args.weights, sim=args.sim, at=time.strftime("%Y-%m-%d %H:%M"))
            args.output.write_text(json.dumps(table, indent=1) + "\n")
            print(f"{key} {args.cases.stem} passed: {result['passed']} of {result['of']} runs; of {result['cases']} cases, {result['every_draw']} in every draw, "
                  f"{result['some_draws']} in some, {result['no_draw']} in none", flush=True)
        raise SystemExit(0)
    try:
        starts = starts_for(args.task, args.body, args.dataset, watch=args.watch, knocks=args.knocks, count=args.starts)
    except (OSError, ValueError) as error:
        p.error(str(error))
    first = 0
    if args.slice:
        first, b = (int(x) for x in args.slice.split(":"))
        starts = starts[first:b]
    seeds = [args.seed] if args.seed is not None else list(range(args.seeds))
    if (args.check or args.check_far) and len(starts) < 2:
        p.error("Choose at least two starts to use pictures from another start.")
    pair = f"{args.task}-{args.body}"
    output = args.output or SCORES / f"scores-{pair}.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    for key in args.brains:
        if key not in MODELS and (args.check or args.check_far or key not in brains.KINDS):
            p.error(f"Choose a picture model for the picture checks or a known brain to score. Got {key}.")
        for how in (("black", "other") if args.check else ("far",) if args.check_far else ("told other",) if args.told_other else (None,)):
            passed, rows, each = 0, [], []
            for seed in seeds:
                n, more = score(key, starts, how, seed, task=args.task, body=args.body, first=first, sim=args.sim)
                passed, rows, each = passed + n, rows + more, each + [n]
            table = json.loads(output.read_text()) if output.exists() else {}
            entry = table.setdefault(pair, {}).setdefault(key, {})
            prefix = "watch " if args.watch else "knocks " if args.knocks else ""
            prefix = ("" if args.sim == "mujoco" else args.sim + " ") + prefix
            entry[prefix + (how or "passed")] = dict(passed=passed, of=len(starts) * len(seeds), each_seed=each, seeds=seeds, slice=args.slice or "",
                                                     weights=args.weights, at=time.strftime("%Y-%m-%d %H:%M"), rows=rows)
            output.write_text(json.dumps(table, indent=1) + "\n")
            print(f"{key} {pair} {prefix}{how or 'passed'}: {passed} of {len(starts) * len(seeds)}" +
                  (f" ({', '.join(map(str, each))} by seed)" if args.seeds > 1 else ""), flush=True)
