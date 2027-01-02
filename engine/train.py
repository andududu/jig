"""Train a brain from runs that passed, without leaving the page.

    POST /api/train                 {"batch": id} or {"runs": [ids]}: start one. The answer is its record.
    GET  /api/trainings             every training, newest first, and what can be trained at all
    GET  /api/trainings/<id>        one, with its curve and every test start
    POST /api/trainings/stop        {"id": ...}
    POST /api/trainings/delete      {"id": ...}, and /api/trainings/restore to bring it back
    POST /api/trainings/name        {"id": ..., "name": ...}

A training is a process of its own, `python -m engine.train <folder>`, so no run waits for it. Where there is a slot tool
(ENGINE_SLOTS) it takes one place there like any other job, and gives it back after every part (finding what the round
before fails, recording and fitting, each row of a test list), so that on a full computer other jobs get in between and
no place is held longer than a few minutes. It keeps going when the page restarts; the page reads how far it is from the
folder. What it writes is in brains/trained.py.

The network is the one from engine/learn.py: it reads positions, never pictures, and copies what the script did.
Everything is simulated. The runs somebody picked are done again here to get every reading and command; a run that
comes out differently the second time is left out and counted.

The score. A new brain is tested on lists of starts that were fixed before it existed, the same for every brain:
the 50 sideways starts of engine/starts.py and the 100 cases of engine/hard/tray-hard.job. A picked run that is the same
start as a test start is not learned from, and the record says how near the nearest one it did learn from is. Beside the
new brain stand a brain trained on every second one of the same runs, the script it copied, and the script that is told
nothing about where the block is, and a second draw of the new brain itself.

What is said about a list, by rules written here before any count that was reported:
- `easy`: the script that is told nothing passes at least 8 in 10 of it.
- `flat`: every brain trained here and the script passed every case, so the list can't tell them apart.
- `level`: the new brain is as good as the script there if it passes at most 1 in 20 of the list's cases fewer. On a list
  the script passes whole this is a low bar, so there the page only gives the script's count.
- `everyone`: the script and the brain from half the runs both pass at least 9 in 10 of it. Then the page says beside the
  new brain's number that nearly every brain passes these.
- `outside`: how many cases have a setting that none of the runs it learned from had, and which settings. Light and
  colours don't count, because the network sees no pictures.
- `gaps`: how far each case starts, sideways, from the nearest run it learned from; and for every brain the passes of the
  nearer and of the farther half. `memory`: the nearer half passes at least 1 in 10 of its cases more than the farther
  half. Only then does the page speak of memory; a smaller difference is within chance. And only on a list whose cases
  differ from the training runs in nothing but where the part starts: on the hard list the nearer cases may simply be
  the easier ones. Even then it is a sign, not a proof: starts near the training starts can be easier to reach too.
The lists are the same every time. Somebody who trains again and again and keeps the brain with the best count is
practising on them, and the page can't see that.

A second round (engine/train_again.py). A finished brain is tried on practice starts, which share no start with the test
lists; where it fails and the script passes, the script's run from exactly that start is added, and a new brain is trained
on all of them. It is scored like any other, with the round before as one more row. `versus`: over all the test lists
together, the starts the new round passes and the earlier one failed (gains), the other way round (losses), and `better`
if there are at least five more gains than losses. Five is the margin fixed before the count;
it is a practical margin for these fixed cases, not a test of chance.
- a pass is counted as clean if it took one try, dropped nothing and slid at most 5 mm in the hand, like everywhere on the page.
One training is one draw: the same runs with another seed give another network. The seed is fixed here (4971), and
every training is fitted a second time with another one (4972) and that second draw scored on the same lists.
- `luck`: by how many cases the two draws differ on a list. A difference between two brains that is no larger than
  that says nothing. (In our counts two draws of the same recipe differed by up to 33 of 150.)
"""
import fcntl
import json
import os
import re
import signal
import subprocess
import sys
import threading
import time
from contextlib import contextmanager
from importlib.metadata import version
from importlib.util import find_spec
from pathlib import Path

import numpy as np

from .brains import BRAINS, EVERY, trained
from .brains.trained import HOME, KEY, read
from .titles import title

SEED, DRAW = 4971, 4972      # the seed of a training, and of its second draw from the same runs
STEPS, EACH, EARLY = 1800, 60, (5, 10, 15, 20, 30, 40)           # training steps, how often the curve gets a point, and the extra points while it still falls fast
LEAST, MOST = 4, 200             # runs to learn from
LIVE = ("waiting", "looking", "recording", "learning", "testing")
BLIND = "routine"                # the script that is told nothing: it reaches for the usual spot
SAME = 0.05                      # mm. A picked run this near a test start in every setting is that start
# What was measured about each pair of job and robot, from 20 recordings of the script, a network
# fitted to them, 20 new starts for both. A pair works if both passed at least 18 of those 20 (the rule was written before
# the count, see the tool). Every row that worked was counted a second time (`second` in a row).
# The Panda's jobs on fresh starts that nobody had looked at and with another draw of the weights (`fresh`): there the
# network has to pass at least 15 of 20 and be at most 3 from the script, a rule written before that count too. The tray
# job on the other robots too, since 31 December 2026 (before that on the same starts again, which only shows that the count comes out the same). A pair is offered on the page only where both counts say it works; the tray job on the Panda, which was trained and scored
# through the page itself before the survey existed, is offered on the first count. The others are refused in words, with
# what was measured, before anybody waits.
SURVEY = json.loads((Path(__file__).parent / "train_works.json").read_text())
# Jobs whose trainings held by the counts and that are closed all the same, for something the counts don't ask about: a few words for the list, and the reason in
# full. The row in the table stays as it was counted.
CLOSED = {}
WORKS = {pair for pair, row in SURVEY.items() if pair not in CLOSED and row["works"] and ((row.get("second") or {}).get("works") or pair == "tray-panda") and all(m["holds"] for m in row.get("more") or [])}


def trainings(row):
    """In how many separate trainings, each from other runs and with another draw, the job held: (held, of). The same count
    done again on the same starts is not a training of its own."""
    two = row.get("second") or {}
    each = [row["works"]] + ([two["works"]] if two.get("fresh") else []) + [m["holds"] for m in row.get("more") or []]
    return sum(each), len(each)


# Jobs whose sideways shift moves the place a thing goes to and not the thing the hand takes or pushes (read from every
# task's MOVES and steps; push is the same with a block that isn't gripped). A pass on moved
# starts then says little about taking it: that was only ever done from one spot.
TAKES_FROM_ONE_SPOT = ("stack", "peg", "pour", "battery", "clamp", "cups", "key", "mug", "plug", "push")
PARTLY = dict(sort="Only the first orange block moves from start to start. The other blocks always lie in the same spot.",
              table="The mug moves from start to start. The knife and the fork lie only a few mm off their spots.")


# The mirrored case: here only the thing it takes moves, and the place it goes to never does.
GOES_TO_ONE_SPOT = ("tray", "lid", "rack", "cap", "wipe", "scoop")


def moved(task):
    """What lies somewhere else when a start is moved sideways, in the words of the page's table (read from the simulator
    for every job of the survey: which of the things a brain is told about change place with the shift)."""
    return ("Only the target" if task in TAKES_FROM_ONE_SPOT else "Only what it takes" if task in GOES_TO_ONE_SPOT
            else dict(sort="Only the first orange block", table="Only the mug").get(task, "The whole thing"))


# Where a job isn't offered but its failed runs were measured one by one: what they missed by.
MISSED_BY = {"battery-panda": "one training in four fell. With the holder about 80 mm or more to the right, its brain let go of the battery before it was pressed in",
             "pour-panda": "the first training passed 18 here, but only 15 of 20 on a second list. In all four together 24 of 200 test runs failed: 9 times the brain let go of the jug too early, 7 times it never poured, "
                           "7 times it poured but never put the jug back, and once the jug ended up too far from its place. This was the fourth try. The first passed 14. The second, 13, was also told how far the hand had tilted. "
                           "The third, 17, had runs spread over the whole width. The fourth had other runs and Jig's new grip"}


def still(task, runs=()):
    """In words, what does not move between the starts of this job, training and test alike; or an empty string. runs: the
    ones it learned from. Where somebody moved the thing it takes as well (the setting `taken`), only the tests leave it in its spot."""
    if elsewhere := sum(bool(r["settings"].get("taken")) for r in runs):
        return (f"In {elsewhere} of the {len(runs)} runs it learned from, the thing it takes lay somewhere else too. In the tests only the place it goes to moves, "
                "so these counts don't say whether it finds that thing somewhere else.")
    if task in TAKES_FROM_ONE_SPOT:
        return (f"The place it goes to moves from start to start. The thing it {'pushes' if task == 'push' else 'takes'} always lies in the same spot, in training and in the tests, so these counts don't say whether it finds that thing somewhere else.")
    if task == "scoop":      # counted again for 80 runs of two of its trainings: 6 beads in every one, for the brain and for the script
        return ("The scoop moves from start to start. The tub, the beads and the bowl always stay in the same spot, in training and in the tests. "
                "Tried separately on the Franka Panda with the tub moved by up to 80 mm, two brains trained like this one passed 16 and 14 of 20, with the bowl moved 11 and 20, the script 20 each time. They don't reliably find them somewhere else. "
                "Once the scoop is in the hand, every test is the same scooping again: 6 of the 10 beads, like the script.")
    if task in GOES_TO_ONE_SPOT:
        return "The thing it takes moves from start to start. The place it goes to always stays the same, in training and in the tests, so these counts don't say whether it finds that place somewhere else."
    return PARTLY.get(task, "")


def why_not(pair):
    """In words, why no training is offered for this job and robot."""
    row = SURVEY.get(pair)
    if pair in CLOSED:
        return CLOSED[pair][1]
    if not row or row["reason"].startswith("Not tried"):
        return "Training hasn't been tried on this job with this robot yet, so it isn't offered here."
    if row["works"] and not row.get("second"):
        return "Training worked on this job in one count and waits for a second one before it is offered here."
    good, of = trainings(row)
    if row.get("more") and good < of:
        return f"Training on this job worked {good} of {of} times, each time from other runs. That's not enough to rely on, so it isn't offered here."
    if row["works"]:
        two = row["second"]
        return (f"Training on this job was tried twice: from 20 runs of this job the small network passed {row['network']} of 20 new starts, and {two['network']} of 20 "
                f"when it was trained again on other runs, where the script passed {two['script']}. Two trainings that far apart are nothing to rely on, so no training is offered for it.")
    if row["network"] is None and row["reason"].startswith("Only"):
        return f"Training on this job was tried. {row['reason']} That's too few to learn from, so no training is offered for it."
    if row["network"] is None:
        return f"A recording keeps where the hand goes, its turn, its tilt and its grip, and this job needs more: {row['reason'].rstrip('.').lower()}. So it can't be copied by this network."
    if row["script"] < 18:
        return (f"Training on this job was tried, but with this robot the script itself passed only {row['script']} of 20 new starts, and it has to pass at least 18. "
                f"The network that learned from it passed {row['network']}. So no training is offered for it.")
    return (f"Training on this job was tried: from 20 runs of this job the small network passed {row['network']} of 20 new starts where the script passed {row['script']}. "
            "So no training is offered for it.")


def offered():
    """The survey as the page shows it: for every job and robot tried, the names, the counts and whether it is offered."""
    from .run import BODIES, TASKS
    if len(WORKS) < 2:
        return []
    return [dict(pair=pair, job=TASKS[row["task"]].name, robot=BODIES[row["body"]]["name"], works=pair in WORKS, waits=row["works"] and not row.get("second") and pair not in WORKS, network=row["network"], script=row["script"], why="" if pair in WORKS else why_not(pair),
                 held=trainings(row), closed=CLOSED.get(pair, ("",))[0], missed="" if pair in WORKS else MISSED_BY.get(pair, ""), moved=moved(row["task"]), still=row["task"] in TAKES_FROM_ONE_SPOT, partly=PARTLY.get(row["task"], ""), spread=bool(row.get("spread")), again={k: row["second"].get(k) for k in ("network", "script", "fresh")} if row.get("second") else None,
                 mujoco=row.get("mujoco", "3.8.1"), reason=row["reason"] if row["network"] is None else "")      # a row without a version is from before 30 December 2026, 19:00 UTC
            for pair, row in SURVEY.items() if row["task"] in TASKS and row["body"] in BODIES and (not row.get("draft") or os.environ.get("ENGINE_DRAFTS"))]


PART = "It ended before the brains beside it were all counted. The brain itself is there, with its own score."


class Stopped(Exception):
    pass


def write(path, data):
    part = path.with_suffix(".part")
    part.write_text(json.dumps(data))
    os.replace(part, path)


# ---- the lists a brain is tested on ----

# Fifty sideways starts for the jobs that have no list of their own yet, in mm. Drawn once on 30 December 2026 with
# random.Random(3020).sample from the half millimetres between -100 and 100, before any brain was trained on these jobs.
# A start picked on the page lies on a whole millimetre, so it is never one of them. Frozen: never draw them again.
SIDEWAYS = (-97.5, -95.5, -93.5, -91.5, -89.5, -74.5, -72.5, -71.5, -63.5, -61.5, -60.5, -59.5, -58.5, -55.5, -47.5, -44.5, -38.5,
            -36.5, -31.5, -29.5, -26.5, -21.5, -18.5, -9.5, -8.5, -1.5, 3.5, 4.5, 5.5, 11.5, 12.5, 14.5, 17.5, 21.5, 23.5, 27.5, 29.5,
            31.5, 33.5, 47.5, 51.5, 54.5, 55.5, 62.5, 63.5, 66.5, 68.5, 72.5, 77.5, 83.5)
# The lists in engine/hard that were made to be hard for the Panda's scripts: (file, title, what it is).
# The button's list isn't here any more: it asks for 8 to 12 mm, and the real button (30 December 2026) stops at 2.25.
HARD = dict(
    tray=("tray-hard", "Hard list", "100 cases with a heavy, slippery, wide, tall or narrow part, made so that Script, live tracking would pass about half. Fixed on 29 December 2026."),
    stack=("stack-hard", "Hard list", "100 cases with the lower block moved late, a fixed position error, or wide or tall blocks, made so that Script, live tracking would pass about half. Fixed on 29 December 2026."),
    drawer=("drawer-edges", "Near the edges", "100 cases with the cabinet moved, the opening near its ends and a nudge on the way. Fixed on 29 December 2026."))


def lists(task, body):
    """The fixed lists for this job and robot: [dict(key, title, about, cases=[(label, config without brain, own lines)])].
    Every job has 50 sideways starts; the tray job keeps the ones of engine/starts.py, which the earlier networks were scored on.
    The lists made to be hard are files for the Panda, so only the Panda gets them."""
    from . import cases, job
    from .run import clean
    from .starts import FINAL
    plain = lambda c: {k: v for k, v in c.items() if k != "brain"}
    shifts, when = (FINAL, "28 December 2026") if task == "tray" else (SIDEWAYS, "30 December 2026")
    out = [dict(key="usual", title="Moved sideways", about=f"50 starts between 100 mm left and 100 mm right, everything else as usual. Fixed on {when}, before any of these brains.",
                cases=[(f"{shift:+.2f} mm", plain(clean(dict(body=body, brain="watch", task=task, settings=dict(shift=shift)))), None) for shift in shifts])]
    if body == "panda" and task in HARD:
        name, title, about = HARD[task]
        spec = job.read((Path(__file__).parent / "hard" / f"{name}.job").read_text())
        out.append(dict(key="hard", title=title, about=about, cases=[(label, plain(c), lines) for label, c, lines in cases.runs(spec, ["watch"])]))
    return out


def gaps(runs, cases):
    """How far each case starts, in mm of sideways shift, from the nearest run learned from. The network reads positions,
    so this is the nearness that matters to it, whatever else differs."""
    shifts = [r["settings"].get("shift", 0) for r in runs]
    return [round(min(abs(c["settings"].get("shift", 0) - s) for s in shifts), 2) for _, c, _ in cases]


def outside(task, runs, cases):
    """Which settings of these cases none of the runs learned from had: dict(cases=how many cases, keys=the settings, the most
    frequent first, settings=their labels)."""
    from .run import fields
    seen, labels, count, hit = {}, {f[0]: f[1] for f in fields(task)}, {}, 0
    for r in runs:
        for k, v in plain(r["settings"]).items():
            low, high = seen.get(k, (v, v))
            seen[k] = (min(low, v), max(high, v))
    for _, c, _ in cases:
        odd = [k for k, v in plain(c["settings"]).items() if k in seen and not seen[k][0] - 1e-6 <= v <= seen[k][1] + 1e-6]
        hit += bool(odd)
        for k in odd:
            count[k] = count.get(k, 0) + 1
    keys = sorted(count, key=count.get, reverse=True)
    return dict(cases=hit, keys=keys, settings=[labels.get(k, k) for k in keys])


def only_place(runs, cases):
    """Whether these cases differ from the runs learned from in nothing but where the part starts: the runs are alike in
    everything else, and every case has exactly those values."""
    rest = lambda s: {k: v for k, v in plain(s).items() if k != "shift"}
    usual = rest(runs[0]["settings"]) if runs else None
    return bool(runs) and all(rest(r["settings"]) == usual for r in runs) and all(rest(c["settings"]) == usual for _, c, _ in cases)


def halves(results, far):
    """Passes in the half of the cases that start nearer to a training start, and in the other half: ([passed, of], [passed, of]).
    Real halves: cases equally far away are split by their place in the list."""
    order = sorted(range(len(far)), key=lambda i: (far[i], i))
    near, rest = order[:len(order) // 2], order[len(order) // 2:]
    return [sum(results[i] > 0 for i in near), len(near)], [sum(results[i] > 0 for i in rest), len(rest)]


def plain(settings):
    """A start as the network meets it, without what changes nothing for it: the light and colours, the time and kind of a knock
    that doesn't come, and a depth or height of 0, which means as wide as the part (tasks/_part.py)."""
    s = {k: v for k, v in settings.items() if k != "look" and (settings.get("knock") or k not in ("knock_at", "knock_high", "knock_push"))}
    for k in ("depth", "height"):
        if k in s and "size" in s and (not s[k] or k == "depth" and s.get("shape")):
            s[k] = s["size"]
    return s


def same_start(config, tests):
    """Whether a picked run is one of the test starts: every setting that matters within SAME of it. With a sensor error the
    seed decides which way it points, so there the seed has to be the same too."""
    mine = plain(config["settings"])
    for t in tests:
        for _, c, _ in t["cases"]:
            theirs = plain(c["settings"])
            if all(abs(v - theirs.get(k, v)) <= SAME + 1e-9 for k, v in mine.items()) and (not (mine.get("blur") or mine.get("shake")) or config.get("seed", 0) == c.get("seed", 0)):
                return True
    return False


def camera(task, body):
    """What a model that works from camera pictures would take for this job: a plan in sentences, from engine/train_plan.py. Nothing is started from the page."""
    from .train_plan import plan
    p = plan(task, body)
    if not p["models"]:
        return dict(plans=[], unknown="No camera model has been trained for this job with this robot, so there is no time to give.")
    plans, unknown = [], []
    for m in p["models"].values():
        if m["training_minutes"] is None:
            unknown.append(m["name"])
            continue
        plans.append(dict(name=m["name"], lines=[
            f"Film {m['runs']} runs that passed with {len(m['views'])} cameras: about {m['filming_minutes']:.0f} min.",
            f"Train on a graphics card like the {m['card'].replace('NVIDIA ', '').split('-')[0]}: about {m['training_minutes']:.0f} min.",
            p["rough"]]))
    return dict(plans=plans, unknown=f"We have no time for a full training of {', '.join(unknown)}." if unknown else "")


CURVES = dict(A="The block as usual, moved sideways", B="Its width, weight and friction varied as well")


def more_runs(rows=None):
    """Does a brain get better with more runs? Our count as the page shows it: per kind of training
    runs the hard-list passes of every fit at every size, and what the rule fixed before that count says: more runs help if
    the average at the largest size is at least 10 cases above the smallest and no step to the next size loses more than 5.
    Beside it the largest difference between two fits of one size, which is the luck. None without rows."""
    if not rows:
        return None
    out = []
    for key in sorted({r["curve"] for r in rows}):
        mine = [r for r in rows if r["curve"] == key]
        points = [dict(runs=n, passed=[r["hard"]["passed"] for r in sorted(mine, key=lambda r: r["seed"]) if r["runs"] == n]) for n in sorted({r["runs"] for r in mine})]
        means = [sum(p["passed"]) / len(p["passed"]) for p in points]
        steps = [b - a for a, b in zip(means, means[1:])]
        out.append(dict(name=CURVES.get(key, key), points=points, first=means[0], last=means[-1], spread=max(max(p["passed"]) - min(p["passed"]) for p in points),
                        step=max((abs(x) for x in steps), default=0), helps=means[-1] - means[0] >= 10 and all(x >= -5 for x in steps)))
    return dict(curves=out, of=rows[0]["hard"]["total"])


# ---- starting, stopping, listing: the page's side ----

def pick(ask, server):
    """The runs somebody chose, as (rows, source, own lines): a whole batch, or single saved runs."""
    if ask.get("batch"):
        b = server.batches.load(str(ask["batch"]))
        from .batches import batch_title
        if b.get("state") in ("waiting", "running"):
            raise ValueError("This batch is still going. Train on it when it is done.")
        return [r for r in b["runs"] if "passed" in r], dict(batch=b["id"], title=batch_title(b)), b["config"].get("own")
    ids = ask.get("runs")
    if not isinstance(ids, list) or not ids or len(ids) > MOST:
        raise ValueError("Pick the runs to learn from.")
    ids = list(dict.fromkeys(str(i) for i in ids))      # a run picked twice is one run
    rows = [server.store.load(i) for i in ids]
    rules = [r.get("own") for r in rows]        # a run from a job file is judged by the file's own lines, and is done again by them
    if any(json.dumps(r, sort_keys=True) != json.dumps(rules[0], sort_keys=True) for r in rules):
        raise ValueError("Pick runs that were judged by the same rules.")
    return rows, dict(runs=ids), rules[0]


def start(ask, server):
    from . import own as own_lines
    from .run import BODIES, TASKS, clean, made_with
    if not find_spec("torch"):
        raise ValueError("This computer has no PyTorch installed, so it can't train a brain here.")
    if ask.get("round"):
        return another(str(ask["round"]), server)
    rows, source, own = pick(ask, server)
    good = [clean(r["config"]) for r in rows if r.get("passed")]
    good = list({json.dumps(c, sort_keys=True): c for c in good}.values())      # the same run twice teaches nothing a second time
    if len(good) < LEAST:
        raise ValueError(f"A brain needs at least {LEAST} runs that passed to learn from. There {'is' if len(good) == 1 else 'are'} {len(good)} here.")
    good = good[:MOST]
    first = good[0]
    if any(c[k] != first[k] for c in good for k in ("task", "body", "brain")) or any(c.get("sim") for c in good):
        raise ValueError("Pick runs of one job, one robot and one brain, done in MuJoCo.")
    if first["brain"] not in EVERY:
        raise ValueError(f"{BRAINS[first['brain']]['name']} can't be done again by itself, so there is nothing to copy. Pick runs of a script.")
    pair = f"{first['task']}-{first['body']}"
    if pair not in WORKS:
        raise ValueError(why_not(pair))
    own_lines.checked(first["task"], own)
    tests = lists(first["task"], first["body"])
    used = [c for c in good if not same_start(c, tests)]
    if len(used) < LEAST:
        raise ValueError("These runs are the test starts themselves, so nothing is left to learn from.")
    name, folder = place(server)
    job, robot = TASKS[first["task"]].name, BODIES[first["body"]]["name"]
    about = dict(id=name, key=f"trained-{name}", at=round(time.time()), name=fresh(f"{title(first, story=False)}, from {len(used)} runs"),
                 task=first["task"], job=job, body=first["body"], robot=robot, teacher=BRAINS[first["brain"]]["name"], teacher_key=first["brain"],
                 source=source, own=own, runs=used, half=(len(used) + 1) // 2, same_as_test=len(good) - len(used),
                 made_with=made_with("mujoco"), products=list(TASKS[first["task"]].PRODUCTS), steps=STEPS)
    return begin(folder, about)


def place(server):
    """A new training's id and folder, unless two are going already."""
    with server.lock:
        if len([t for t in every() if t["state"] in LIVE]) >= 2:
            raise ValueError("Two trainings are going already. Try again when one is done.")
        name = time.strftime("%Y%m%d-%H%M%S-") + os.urandom(2).hex()
        folder = HOME / name
        folder.mkdir(parents=True)
    return name, folder


def begin(folder, about):
    write(folder / "about.json", about)
    write(folder / "state.json", dict(state="waiting", beat=time.time()))
    _started[about["id"]] = launch(folder)
    write(folder / "pid", _started[about["id"]].pid)
    return one(about["id"])


def another(before, server):
    """The next round of a finished training: its runs, plus the script shown at every practice start its brain fails.
    Which those are is found by the training's own process, so the record starts with the earlier runs only."""
    from . import train_again
    from .run import TASKS, made_with
    old = one(before)
    if old["state"] != "done":
        raise ValueError("That training has to be finished first.")
    if (pair := f"{old['task']}-{old['body']}") not in WORKS:
        raise ValueError(why_not(pair))
    if not train_again.practice(old["task"], old["body"]):
        raise ValueError("There are no practice starts for this job yet, so there is nothing to find its failures on.")
    name, folder = place(server)
    used = [r for i, r in enumerate(old["runs"]) if i not in old.get("changed", [])]
    number = old.get("round", 1) + 1
    about = dict({k: old[k] for k in ("task", "job", "body", "robot", "teacher", "teacher_key", "own")}, id=name, key=f"trained-{name}", at=round(time.time()),
                 name=fresh(re.sub(r", round \d+( \d+)?$", "", old["name"]) + f", round {number}"), source=dict(round=before, title=old["name"]), before=before, round=number,
                 runs=used, half=(len(used) + 1) // 2, same_as_test=0, made_with=made_with("mujoco"), products=list(TASKS[old["task"]].PRODUCTS), steps=STEPS)
    return begin(folder, about)


def fresh(name):
    """This name, or with a number behind it if a brain is called that already."""
    taken = {(read(p / "about.json") or {}).get("name") for p in HOME.iterdir()} if HOME.is_dir() else set()
    return next(n for n in [name, *(f"{name} {i}" for i in range(2, 1000))] if n not in taken)


def launch(folder):
    """The training's own process, in a session of its own, so it goes on when the page stops. It takes its places on the
    shared computer itself, part by part (held)."""
    with open(folder / "log.txt", "w") as log:
        return subprocess.Popen([sys.executable, "-B", "-m", "engine.train", str(folder)], cwd=Path(__file__).resolve().parents[1], env=dict(os.environ, ENGINE_PATIENCE=str(PATIENCE)),
                                stdout=log, stderr=log, stdin=subprocess.DEVNULL, start_new_session=True)


_started = {}       # the trainings this page started itself: {id: process}


def running(name):
    """Whether the training's process is still there."""
    if name in _started:
        return _started[name].poll() is None
    pid = read(HOME / name / "pid")
    try:
        os.kill(pid, 0)
        return True
    except (OSError, TypeError):
        return False


def one(name, full=True):
    """A training as the page gets it. One whose process is gone without a word says so."""
    if not KEY.fullmatch(f"trained-{name}"):
        raise FileNotFoundError(name)
    folder = HOME / name
    about, state = read(folder / "about.json"), read(folder / "state.json")
    if not about or not state:
        raise FileNotFoundError(name)
    if state["state"] in LIVE and not running(name):
        time.sleep(0.2)     # it may just have written its last word
        state = read(folder / "state.json") or state
        if state["state"] in LIVE:
            state = dict(state, state="broken", why=PART if state.get("ready") else "It broke off before it was done: its process is gone. That happens when the computer restarts. Nothing of it is used.")
            write(folder / "state.json", state)
    out = dict(about, **state, count=len(about["runs"]))
    if full:
        from . import train_again
        out["camera"] = camera(about["task"], about["body"])
        out["still"] = still(about["task"], about["runs"])
        out["can_round"] = state["state"] == "done" and bool(train_again.practice(about["task"], about["body"]))
    if not full:
        out.pop("runs"), out.pop("curve", None)
        out["tests"] = [dict(t, rows=[{k: v for k, v in r.items() if k != "results"} for r in t["rows"]], cases=None, gaps=None) for t in out.get("tests", [])]
    return out


def every():
    if not HOME.is_dir():
        return []
    out = []
    for p in sorted(HOME.iterdir(), reverse=True):
        try:
            out.append(one(p.name, full=False))
        except FileNotFoundError:
            pass
    return out


def stop(name):
    t = one(name)
    if t["state"] not in LIVE:
        return t
    try:
        os.killpg(read(HOME / name / "pid"), signal.SIGTERM)
    except (OSError, TypeError):
        pass
    until = time.time() + 5
    while time.time() < until and (read(HOME / name / "state.json") or {}).get("state") in LIVE:
        time.sleep(0.1)
        if not running(name):
            break
    state = read(HOME / name / "state.json") or {}
    if state.get("state") in LIVE:      # stopped while it was still waiting for its turn, so it never got to say so itself
        write(HOME / name / "state.json", dict(state, state="stopped", why=PART if state.get("ready") else "Stopped before it was done. Nothing of it is used."))
    return one(name)


def move(name, back=False):
    """A deleted training goes to a folder beside the others, so it can be brought back. Its brain leaves the menu."""
    if not KEY.fullmatch(f"trained-{name}"):
        raise FileNotFoundError(name)
    here, there = (HOME / "deleted", HOME) if back else (HOME, HOME / "deleted")
    if not back and one(name)["state"] in LIVE:
        raise ValueError("This training is still going. Stop it first.")
    there.mkdir(parents=True, exist_ok=True)
    os.replace(here / name, there / name)
    return [name]


def menu(server):
    """Put the brains whose training is done into the page's Brain menu, and take out the ones that are gone."""
    import hashlib
    from . import uses
    brains = {k: dict(BRAINS[k], **uses.takes(k)) for k in [*BRAINS, *trained.listed()]}       # as catalog() in run.py lists them
    if brains != server.catalog["brains"]:
        server.catalog = dict(server.catalog, brains=brains)
        server.catalog_tag = f'"{hashlib.md5(json.dumps(server.catalog).encode()).hexdigest()}"'


FITS = 14        # the three fits of a training take about as long as this many runs
# Jobs whose runs take much longer than the others': seconds per run, and how many such runs the three fits are worth. Their trainings say nothing about the
# other jobs' time and the others' nothing about theirs.
SLOW = {}
# What somebody should know about a job before starting half an hour of training.
FIRST_OF_ALL = {}


def fits(task):
    return SLOW[task][1] if task in SLOW else FITS


def pace(t):
    """Seconds per run of a training that went through, waiting for its place on the computer included. None for the others."""
    if t["state"] != "done" or not t.get("ended") or t.get("before"):
        return None
    ran = sum(r["done"] for x in t["tests"] for r in x["rows"] if not r.get("kept"))
    return (t["ended"] - t["at"]) / (t["count"] + fits(t["task"]) + ran)


# What the hand takes on the open jobs where that never moves, in the words of the box before a training starts.
ONE_SPOT = dict(stack="block", peg="peg", clamp="clamp", cups="two cups it takes", key="key", mug="mug", plug="plug", push="block")


def one_spot(task):
    """In words, that the thing it takes lies in the same spot in every run, and what was counted when it lay elsewhere. Empty for a job where that isn't so."""
    if task not in ONE_SPOT:
        return ""
    many = task == "cups"
    it, held = "them" if many else "it", dict(stack=2, mug=1, peg=2, key=0, plug=2, push=2, cups=1).get(task)
    return f"The {ONE_SPOT[task]} {'lie' if many else 'lies'} in the same spot{'s' if many else ''} in all of these runs. " + {
        None: f"Whether the brain finds {it} elsewhere hasn't been tested.", 0: f"In our test, two brains trained like this mostly didn't find {it} elsewhere.",
        1: f"In our test, one of two brains trained like this found {it} elsewhere.", 2: f"In our test, two brains trained like this mostly found {it} elsewhere too."}[held]


def full_width(pair):
    """How far to each side, in mm, the starts go in a batch that covers the tests: as far as the setting, if the script passed every start of every count there. None where it missed one: that job needs a number of its own."""
    from .run import fields
    row = SURVEY[pair]
    scripts = [row["script"], *(row["second"]["script"] for _ in [0] if row.get("second")), *(m[k] for m in row.get("more") or [] for k in ("script_first", "script_fresh"))]
    low, high = next(f[3:5] for f in fields(row["task"]) if f[0] == "shift")
    return min(-low, high, 100) if min(scripts) == 20 else None


def ahead(done, chosen=20):
    """What follows on pressing Train, by job and robot: dict(tests, cases, first, all, each).
    tests: the test runs at most (what a script passed on the same code before is taken over); cases: how many of them are
    the new brain's own, which come first. A brain copied from the script that is told nothing has `cases` fewer.
    first, all: seconds until its own score and until everything is counted, for `chosen` runs; each: seconds more for every
    further run chosen. starts: where its own sideways tests start, in mm; wide: see full_width; spot: see one_spot. The times are the least it takes, from the quickest training done here, whatever its job (the SLOW ones have a pace of their own); None before the
    first one. How much longer it takes can't be said beforehand: a training waits for its places on the computer like
    everything else, and on 30 December 2026 the same one was through in 138 seconds once and had no score at all after ten minutes later."""
    paces, out = [(t["task"], p) for t in done if (p := pace(t)) is not None], {}
    usual = min((p for task, p in paces if task not in SLOW), default=None)
    for pair in WORKS:
        task = pair.split("-", 1)[0]
        least = min([SLOW[task][0], *(p for other, p in paces if other == task)]) if task in SLOW else usual
        time_for = lambda runs: None if least is None else round(least * runs)
        tests = lists(*pair.split("-", 1))
        cases = sum(len(t["cases"]) for t in tests)
        out[pair] = dict(tests=5 * cases, cases=cases, first=time_for(chosen + fits(task) + cases), all=time_for(chosen + fits(task) + 5 * cases), each=None if least is None else round(least, 2),
                         starts=[c["settings"]["shift"] for _, c, _ in tests[0]["cases"]], wide=full_width(pair), spot=one_spot(task),
                         **(dict(note=FIRST_OF_ALL[task]) if task in FIRST_OF_ALL else {}))
    return out


def start_of(name, key, number):
    """One start of a training's test list, to be run again and watched: dict(label, own, runs=[this brain's, the script's]),
    each run a whole config with what it came to when it was counted (None if it wasn't)."""
    t = one(name)
    counted = next((x for x in t.get("tests", []) if x["list"] == key), None)
    now = next((x for x in lists(t["task"], t["body"]) if x["key"] == key), None)
    if not counted or not now or not 0 <= number < len(counted["cases"]):
        raise FileNotFoundError(name)
    label, config, own = now["cases"][number] if number < len(now["cases"]) else (None, None, None)
    if label != counted["cases"][number]:
        raise ValueError("This test list has changed since the count, so this start can't be shown.")
    rows = {r["who"]: r["results"] for r in counted["rows"]}
    was = lambda who: rows[who][number] > 0 if number < len(rows.get(who, [])) else None
    return dict(label=label, own=own, runs=[dict(config=dict(config, brain=brain), passed=was(who)) for brain, who in ((t["key"], "new"), (t["teacher_key"], "teacher"))])


def answer(path, server):
    """GET /api/trainings, /api/trainings/<id> and /api/trainings/<id>/<list>/<number>: (code, body)."""
    menu(server)
    if m := re.fullmatch(r"/api/trainings/([^/]+)/([a-z]+)/([0-9]{1,4})", path):
        try:
            return 200, start_of(m[1], m[2], int(m[3]))
        except ValueError as e:
            return 409, dict(error=str(e))
    if path == "/api/trainings":
        done, able = every(), bool(find_spec("torch"))
        return 200, dict(trainings=done, works={pair: True for pair in WORKS} if able else {}, ahead=ahead(done) if able else {}, tried=offered(), more=more_runs(), least=LEAST, most=MOST)
    return 200, one(path.rsplit("/", 1)[1])


def request(path, ask, server):
    """The POSTs: (code, body). What can't be done comes back as ValueError, in words."""
    if not isinstance(ask, dict):
        raise ValueError("Say what to train as a batch or a list of runs.")
    name = str(ask.get("id"))
    try:
        if path == "/api/train":
            return 200, start(ask, server)
        if path == "/api/trainings/stop":
            return 200, stop(name)
        if path in ("/api/trainings/delete", "/api/trainings/restore"):
            out = move(name, back=path.endswith("restore"))
            menu(server)
            return 200, out
        if path == "/api/trainings/name":
            said = ask.get("name")
            if not isinstance(said, str) or not 0 < len(said.strip()) <= 40 or not said.isprintable():
                raise ValueError("A brain's name has 1 to 40 letters, on one line.")
            about = read(HOME / name / "about.json") if KEY.fullmatch(f"trained-{name}") else None
            if not about:
                raise FileNotFoundError(name)
            write(HOME / name / "about.json", dict(about, name=said.strip()))
            menu(server)
            return 200, one(name)
    except FileNotFoundError:
        pass
    return 404, dict(error="Not found")


# ---- the training itself: a process of its own ----

class Record:
    """What the training has to say, written down after every step so the page can read it at any moment."""

    def __init__(self, folder, about):
        self.path, self.s, self.began, self.units = folder / "state.json", dict(state="recording", curve=[], tests=[]), time.time(), 0
        self.total = self.own = len(about["runs"]) + FITS      # in runs' worth of time; the three fits count as fourteen. own: until the new brain has its score

    def say(self, **changes):
        self.s.update(changes, beat=time.time())
        done, end = self.units, self.total if self.s.get("ready") else self.own
        self.s["left"] = round((time.time() - self.began) / done * max(0, end - done)) if done >= 3 else None      # seconds until its own score, then until all is counted: a guess from its own pace so far
        write(self.path, self.s)

    def step(self, n=1, **changes):
        self.units += n
        self.say(**changes)


TURN = 240       # seconds after which a training gives its place back, between two runs, and asks for one again


PATIENCE = 60    # seconds a training started from the page waits for a place before it goes on without one
PASS = Path("/tmp/jig-training-without-a-place.lock")      # held by the one training that does; the same file for every copy of the page on this computer
_pass = None     # the open file, while this process is that training


class Late(BaseException):
    """The wait for a place has lasted long enough. Not an Exception, so that nothing in slot.py takes it for a failed look."""


def without():
    """Whether this training may go on without a place: one at a time on the whole computer, and never while the queue holds
    everybody back on purpose, in the hours kept clear for other work or while memory is short."""
    global _pass
    from . import share
    if share.tight() or getattr(share._sharing(), "_tight", lambda: False)():
        return False
    if _pass is None:
        f = open(PASS, "w")
        try:
            fcntl.flock(f, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            f.close()
            return False
        _pass = f
    return True


def place_or_not():
    """A place on the shared computer, entered; or None after the wait, for a training somebody started from the page
    (ENGINE_PATIENCE, set by launch): a person is waiting, and one process more at the lowest priority is the lesser harm.
    Once it goes without, it looks for a place for two seconds between its parts."""
    global _pass
    from . import share
    patience = float(os.environ.get("ENGINE_PATIENCE") or 0)

    def late(*_):
        raise Late
    while True:
        before = signal.signal(signal.SIGALRM, late) if patience else None
        try:
            place = share.turn()
            if patience:
                signal.setitimer(signal.ITIMER_REAL, min(2, patience) if _pass else patience)
            place.__enter__()
            signal.setitimer(signal.ITIMER_REAL, 0)
            if _pass:
                _pass.close()
                _pass = None
            return place
        except Late:
            place = None        # had it got one in that very moment, this gives it back
            if without():
                try:
                    os.setpriority(os.PRIO_PROCESS, 0, 19)
                except PermissionError:
                    pass        # it is there already
                return None
        finally:
            if patience:
                signal.setitimer(signal.ITIMER_REAL, 0)
                signal.signal(signal.SIGALRM, before)


@contextmanager
def held(say):
    """One part of a training in one place of the shared computer. While it waits for the place the record says so.
    Somebody at the page waits for it, so it asks for the places kept for short jobs (SLOT_SHORT, for ten minutes at most).
    No part may be longer than that, and one can be: a run of the cups took 15 seconds on a full computer, and a list has up
    to 100. So the part gets a function to call after every run, which gives the place back once TURN is over. The three
    fits have no such moment between them; they are always the same number of steps, a minute at the most so far."""
    from . import share
    if not share.SLOTS:
        yield lambda: None
        return
    os.environ["SLOT_SHORT"] = "1"      # read by slot.py whenever a place is asked for; this process is the training's own
    place = began = None

    def take():
        nonlocal place, began
        say.say(resting=True)
        place = place_or_not()
        began = time.time()
        say.say(resting=False)

    def breathe():
        nonlocal place
        if time.time() - began > TURN:
            back, place = place, None
            if back:
                back.__exit__(None, None, None)
            take()
    take()
    try:
        yield breathe
    finally:
        if place:
            place.__exit__(None, None, None)


def stable_actions(points, actions):
    """Measure an off-centre target from the point it stays beside in the recordings.

    Aiming straight at an object or lifting straight up already works with the nearest
    point. Keep those fits identical. Farther out, the hand can become nearest in the
    middle of a reach. Its remaining distance shrinks, but the distance from the
    object stays the same. Count how often each possible offset recurs to the mm.
    """
    rows = np.arange(len(actions))
    nearest = actions[:, 0].astype(int)
    xy = points[rows, nearest, :2] + actions[:, 1:3]
    offsets = xy[:, None] - points[:, :, :2]
    support = np.empty(offsets.shape[:2], dtype=int)
    for j in range(support.shape[1]):
        _, ids, counts = np.unique(np.round(offsets[:, j], 3), axis=0, return_inverse=True, return_counts=True)
        support[:, j] = counts[ids.reshape(-1)]
    # Keep a true vertical lift tied to the hand. Break frequency ties by distance.
    distance = np.linalg.norm(offsets, axis=2)
    best = np.argmin(np.where(support == support.max(axis=1, keepdims=True), distance, np.inf), axis=1)
    best[distance[:, 0] < 1e-9] = 0
    return np.column_stack((best, offsets[rows, best], actions[:, 3:]))


def fit(examples, path, progress=None, steps=STEPS, seed=SEED, *, legacy=False):
    """The architecture and optimizer of engine.learn.fit, with a progress curve.
    Refit old files with their original labels even for jobs with off-centre targets.
    Another seed gives another network from the same runs: that difference is the luck in one training."""
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(seed)
    inputs, actions, new, names = zip(*examples)
    x, a = np.vstack(inputs), np.vstack(actions)
    points = x[:, :3 * (len(names[0]) + 1)].reshape(len(a), -1, 3)
    mean, scale = x.mean(0), x.std(0).clip(min=.01)
    x = torch.tensor((x - mean) / scale, dtype=torch.float32)
    off_centre = not legacy and np.max(np.abs(a[:, 1:3])) > .01
    moves = stable_actions(points, a) if off_centre else a
    # Distinct offsets from one point (e.g. buttons on a panel) need distinct classes.
    labels = np.round(moves if off_centre else a[:, [0, *range(3, a.shape[1])]], 2)
    _, ids = np.unique(labels, axis=0, return_inverse=True)
    ids = ids.reshape(-1)
    kinds = np.array([moves[ids == i].mean(0) for i in range(ids.max() + 1)])
    y = torch.tensor(ids, dtype=torch.long)
    net = nn.Sequential(nn.Linear(x.shape[1], 64), nn.ReLU(), nn.Linear(64, 64), nn.ReLU(), nn.Linear(64, len(kinds)))
    optimizer = torch.optim.Adam(net.parameters(), lr=.003)
    transitions = torch.tensor(np.flatnonzero(np.concatenate(new)))
    # For the curve: where the script aimed at each reading, and where each kind of move would aim there.
    aim = lambda rows, moves: np.column_stack((points[rows, moves[:, 0].astype(int), :2] + moves[:, 1:3], moves[:, 3]))
    watch = np.random.default_rng(4971).choice(len(a), min(len(a), 4000), replace=False)
    wanted = aim(watch, a[watch])

    def apart():
        """How far the network's aim is from the script's, in mm, on average over readings from the runs it learns from."""
        with torch.no_grad():
            chosen = kinds[net(x[watch]).argmax(1).numpy()]
        return round(float(np.linalg.norm(aim(watch, chosen) - wanted, axis=1).mean() * 1000), 1)

    for step in range(steps):
        if progress and (step % EACH == 0 or step in EARLY):
            progress(step, apart())
        batch = torch.cat((torch.randint(len(x), (224,)), transitions[torch.randint(len(transitions), (32,))]))
        loss = nn.functional.cross_entropy(net(x[batch]), y[batch])
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()
    if progress:
        progress(steps, apart())
    weights = {"version": 3} if a.shape[1] == 9 else {"version": 2} if off_centre else {}      # 3: its moves have the tilt too
    for i, layer in enumerate(net[::2]):
        weights[f"w{i}"] = layer.weight.detach().numpy().T
        weights[f"b{i}"] = layer.bias.detach().numpy()
    np.savez_compressed(path, **weights, names=names[0], mean=mean, scale=scale, actions=kinds, limit=2 * max(map(len, inputs)))


def said(shown):
    """What the rules at the top say about one list, each as soon as the rows it needs are counted."""
    row = {r["who"]: r for r in shown["rows"] if r["done"] == r["total"]}
    if "blind" in row:
        shown["easy"] = row["blind"]["passed"] >= 0.8 * row["blind"]["total"]
    if len(row) == len(shown["rows"]):
        shown["flat"] = all(r["passed"] == r["total"] for who, r in row.items() if who != "blind")
    if "new" in row and "teacher" in row:
        shown["level"] = row["teacher"]["passed"] - row["new"]["passed"] <= len(shown["cases"]) / 20
    if "new" in row and row["new"].get("near") and shown.get("only_place"):
        # Only where the cases differ from the training runs in nothing but where the part starts: elsewhere the nearer
        # ones may simply be the easier ones.
        (near, of_near), (far, of_far) = row["new"]["near"], row["new"]["far"]
        shown["memory"] = bool(of_near and of_far) and near / of_near - far / of_far >= 0.1
    if "half" in row and "teacher" in row:
        shown["everyone"] = min(row["half"]["passed"], row["teacher"]["passed"]) >= 0.9 * len(shown["cases"])
    if "new" in row and "draw" in row:
        shown["luck"] = abs(row["new"]["passed"] - row["draw"]["passed"])
    if "new" in row and "before" in row:
        pairs = list(zip(row["new"]["results"], row["before"]["results"]))
        shown["gains"], shown["losses"] = sum(new > 0 and not old for new, old in pairs), sum(old > 0 and not new for new, old in pairs)


def versus(table):
    """A later round against the one before, over all the lists together, once both are counted on each: gains, losses,
    and better if there are at least five more gains than losses."""
    if not table or any("gains" not in shown for shown in table):
        return None
    gains, losses = sum(shown["gains"] for shown in table), sum(shown["losses"] for shown in table)
    return dict(gains=gains, losses=losses, of=sum(len(shown["cases"]) for shown in table), better=gains - losses >= 5)


def stamp():
    """What tells one state of the engine's code from another, for counts that are the same every time on the same code: the
    last commit that changed the engine apart from its page, its texts and its tests, and the MuJoCo it runs on, which
    can change without a commit. None while such files are changed and
    not committed, or where there is no git: then nothing counted is reused."""
    here = Path(__file__).resolve().parent
    git = lambda *a: subprocess.run(["git", "-C", str(here), *a], capture_output=True, text=True).stdout.strip()
    code = [".", ":!web", ":!*.md", ":!test_*.py"]
    last = git("log", "-1", "--format=%h", "--", *code)
    return None if not last or git("status", "--porcelain", "--untracked-files=no", "--", *code) else f"{last}-{version('mujoco')}"


def kept(folder, t, brain):
    """The script's count on a list is the same every time on the same code, so it is done once and kept: under the code's
    stamp and under the list itself, case for case, with the job, the robot and the rules each case is judged by."""
    import hashlib
    code = stamp()
    cases = hashlib.md5(json.dumps([list(case) for case in t["cases"]], sort_keys=True, default=list).encode()).hexdigest()[:12]
    return folder / "lists" / f"{t['key']}-{brain}-{code}-{cases}.json" if code else None


def main(folder):
    from . import own as own_lines
    from .learn import LEARNS_FROM, every_pair
    from .record import episode
    from .run import SLIDE

    folder = Path(folder)
    about = read(folder / "about.json")
    key, half = about["key"], about["half"]
    say = Record(folder, about)

    def stopped(*_):
        raise Stopped
    signal.signal(signal.SIGTERM, stopped)
    write(folder / "pid", os.getpgid(0))
    try:
        tests = lists(about["task"], about["body"])
        who = [(key, "new", about["name"]), (f"{key}-draw", "draw", "The same runs, another draw"), (f"{key}-half", "half", f"Trained on every second one of these runs"),
               (about["teacher_key"], "teacher", about["teacher"]), (BLIND, "blind", BRAINS[BLIND]["name"])]
        if about["teacher_key"] == BLIND:
            who.pop()
        earlier = None
        if about.get("before"):     # a later round: first find what the brain before it fails on the practice starts, and let the script show those
            from . import train_again
            earlier = one(about["before"])
            who.insert(1, (earlier["key"], "before", f"Round {about['round'] - 1}: {earlier['name']}"))
            practice = sum(len(g["cases"]) for g in train_again.practice(about["task"], about["body"]))
            say.total, say.own, seen = say.total + practice, say.own + practice, [0]

            def tried():
                seen[0] += 1
                say.step(seen[0] <= practice, done=min(seen[0], practice))
            with held(say) as breathe:
                say.say(state="looking", done=0, total=practice)
                found = train_again.more(folder.parent / about["before"], lambda: (tried(), breathe()))
            added = [c for c in found["runs"] if not same_start(c, tests)]
            about = dict(about, runs=about["runs"] + added, added=len(added), practice=dict(tried=found["tried"], failed=found["failed"], shown=found["shown"]))
            about["half"] = (len(about["runs"]) + 1) // 2
            write(folder / "about.json", about)     # from here on the record holds every run it learns from
            say.total, say.own = say.total + len(added), say.own + len(added)
        say.total += sum(len(t["cases"]) for t in tests) * len(who)
        say.own += sum(len(t["cases"]) for t in tests)
        with held(say) as breathe:
            say.say(state="recording", done=0, total=len(about["runs"]))
            lines = own_lines.checked(about["task"], about.get("own"))
            examples, changed = [], []
            for i, config in enumerate(about["runs"]):
                e = episode(config, record=bool(lines))
                if lines:
                    e["result"] = own_lines.judge(e["result"], about["own"])
                if e["result"]["passed"]:
                    examples.append({k: e[k] for k in LEARNS_FROM})
                else:
                    changed.append(i)
                say.step(done=i + 1, changed=changed)
                breathe()
            if len(examples) < LEAST:
                raise ValueError("Too few of the runs passed when they were done again, so there is nothing to learn from.")
            examples = every_pair(examples)
            half = len(examples[::2])       # every second run: the same spread with half as many, whatever order the runs came in
            say.say(state="learning", done=0, total=STEPS, readings=sum(len(x[0]) for x in examples), learned=len(examples), half=half, halved="second")
            curve = []

            def progress(step, far):
                curve.append([step, far])
                say.say(done=step, curve=curve)
            fit(examples, folder / f"{key}.npz", progress)
            say.step(6)
            fit(examples, folder / f"{key}-draw.npz", seed=DRAW)
            say.step(6)
            fit(examples[::2], folder / f"{key}-half.npz")
            say.step(2)
        used = [r for i, r in enumerate(about["runs"]) if i not in changed]
        table = [dict(list=t["key"], title=t["title"], about=t["about"], cases=[label for label, _, _ in t["cases"]],
                      gaps=gaps(used, t["cases"]), outside=outside(about["task"], used, t["cases"]), only_place=only_place(used, t["cases"]),
                      rows=[dict(brain=brain, who=role, name=f"{name} ({half})" if role == "half" else name, passed=0, clean=0, done=0, total=len(t["cases"]), results=[]) for brain, role, name in who]) for t in tests]
        code = stamp()
        say.say(state="testing", tests=table, done=0, total=sum(len(t["cases"]) for t in tests) * len(who), code=code)
        count = 0
        # The new brain first, on every list: then it can be used while the ones it is compared with are still being counted.
        for t, shown, role in [(t, shown, "new") for t, shown in zip(tests, table)] + [(t, shown, role) for role in ("before", "teacher", "draw", "blind", "half") for t, shown in zip(tests, table)]:
            row = next((r for r in shown["rows"] if r["who"] == role), None)
            if not row:
                continue
            cache = kept(folder.parent, t, row["brain"]) if role in ("teacher", "blind") else None
            # The round before was counted on these lists already. Its own row is taken over if it is the same list on the same code.
            was = next((r["results"] for x in earlier.get("tests", []) if x["list"] == shown["list"] and x["cases"] == shown["cases"] for r in x["rows"] if r["who"] == "new" and r["done"] == r["total"]), None) \
                if role == "before" and code and earlier.get("code") == code else None
            if was is None and cache and (old := read(cache)) and len(old) == len(t["cases"]):
                was = old
            if was is not None:     # counted before: nothing to run, so no place is taken
                row.update(results=was, done=len(was), passed=sum(x > 0 for x in was), clean=sum(x == 2 for x in was), kept=True)
                count += len(was)
                say.step(len(was), done=count)
            else:
                with held(say) as breathe:
                    for _, config, own in t["cases"]:
                        r = own_lines.run(dict(config, brain=row["brain"]), own, False)
                        row["results"].append(0 if not r["passed"] else 2 if r.get("tries", 1) <= 1 and not r.get("drops") and r.get("slid", 0) <= SLIDE else 1)       # failed, passed, passed cleanly
                        row["done"], row["passed"], row["clean"] = len(row["results"]), sum(x > 0 for x in row["results"]), sum(x == 2 for x in row["results"])
                        count += 1
                        say.step(done=count)
                        breathe()
                if cache:
                    cache.parent.mkdir(exist_ok=True)
                    write(cache, row["results"])
            if role in ("new", "draw"):      # the distances are to the runs these two learned from; another brain learned from others
                row["near"], row["far"] = halves(row["results"], shown["gaps"])
            said(shown)
            if (against := versus(table)) and "versus" not in say.s:
                say.say(versus=against)
            if role == "new" and shown is table[-1]:
                say.say(ready=True)
        say.say(state="done", ended=round(time.time()), left=0)
    except Stopped:
        say.say(state="stopped", why=PART if say.s.get("ready") else "Stopped before it was done. Nothing of it is used.", left=None)
    except Exception as e:
        say.say(state="broken", why=PART if say.s.get("ready") else str(e) if isinstance(e, ValueError) else "It broke off. Nothing of it is used.", left=None)
        raise


def again(folder):
    """Make a brain again from its record alone and say whether the weights came out the same: python -m engine.train again <folder>.
    Needs the commit of Jig the record names; on another one the runs may come out differently, and this says so."""
    from . import own as own_lines
    from .learn import LEARNS_FROM, every_pair
    from .record import episode
    from .run import made_with
    import tempfile

    folder = Path(folder)
    about, state = read(folder / "about.json"), read(folder / "state.json") or {}
    lines = own_lines.checked(about["task"], about.get("own"))
    examples, changed = [], []
    for i, config in enumerate(about["runs"]):
        e = episode(config, record=bool(lines))
        if lines:
            e["result"] = own_lines.judge(e["result"], about["own"])
        examples.append({k: e[k] for k in LEARNS_FROM}) if e["result"]["passed"] else changed.append(i)
    examples = every_pair(examples)
    with tempfile.TemporaryDirectory() as tmp:
        with np.load(folder / f"{about['key']}.npz") as original:
            fit(examples, Path(tmp) / "again.npz", legacy="version" not in original)
        with np.load(Path(tmp) / "again.npz") as new, np.load(folder / f"{about['key']}.npz") as old:
            same = sorted(new) == sorted(old) and all(np.array_equal(new[k], old[k]) for k in old)
    here, then = made_with("mujoco"), about["made_with"]
    print(f"{about['name']}: {len(examples)} of {len(about['runs'])} runs passed when done again" + (f" (then: {len(about['runs']) - len(state.get('changed', []))})" if changed != state.get("changed", []) else "") + ".")
    print("The weights are the same, number for number." if same else "The weights are NOT the same.")
    if here != then:
        print(f"Made then with Jig {then.get('jig')} and MuJoCo {then.get('mujoco')}; this is Jig {here.get('jig')} and MuJoCo {here.get('mujoco')}.")
    return same


if __name__ == "__main__":
    if sys.argv[1] == "again":
        sys.exit(0 if again(sys.argv[2]) else 1)
    main(sys.argv[1])
