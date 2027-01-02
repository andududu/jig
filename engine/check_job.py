"""Check a job before anything runs, and say what is wrong the way a good compiler does:
which line, what is wrong, by how much, and what would fix it.

    python -m engine.check_job engine/jobs/tray.job
    python -m engine.check_job engine/jobs/wrong/*.job --run     run each anyway, to see if the check was right
    python -m engine.check_job engine/jobs/tray.job --json        the same as data, for other programs

An error means the job will fail. A warning means it is close enough to the edge that it may.
What each arm can do (how hard it squeezes, how far it gives way, how far off it can be and
still pick something up) was measured in the simulator and is kept in measured.json.
"""
import copy
import itertools
import json
import math
import re
import sys
import time
from pathlib import Path

import numpy as np

from . import job as jobfile
from . import props, uses
from .tasks import button
from .bodies import GRIPPERS, HANDS as GRIPPER_NAMES, grip_force, other_stance, spots as spots_of
from .run import BODIES, BRAINS, NEVER, SOLID, TASKS, clean, fields

MEASURED = json.loads((Path(__file__).parent / "measured.json").read_text())
MOVED_PART = json.loads(Path(__file__).with_name("moved_part.json").read_text())        # a second count of the 20 starts with the taken part moved too
_FORCE = Path(__file__).parent / "measured_force.json"      # holds at grip forces other than the usual (measure_force.py)
FORCE = json.loads(_FORCE.read_text()) if _FORCE.exists() else {}
_HANDS = Path(__file__).parent / "measured_hands.json"       # what the small hands hold at several frictions and widths (measure_knocks.py, hold)
HANDS = json.loads(_HANDS.read_text()) if _HANDS.exists() else {}
_KNOCKS = Path(__file__).parent / "measured_knocks.json"     # knocks at other moments than 0.6 s (measure_knocks.py)
KNOCKS = json.loads(_KNOCKS.read_text()) if _KNOCKS.exists() else {}
_SHAPES = Path(__file__).parent / "measured_shapes.json"     # parts that are not cubes: cylinders, thin, long, flat, tall, off centre (measure_shapes.py)
SHAPES = json.loads(_SHAPES.read_text()) if _SHAPES.exists() else {}
EDGE = json.loads(_p.read_text()) if (_p := Path(__file__).with_name("measured_edge.json")).exists() else {}     # measure_shapes.py --collect-edge
# Seen on practice runs for the range statements: the xArm held 2500 g at friction 0.49, 25 N a finger, against the 18 N
# its slippery blocks show. Its "will fail" is only said beyond that.
UP_SEEN = dict(xarm7=1.4)
_ANY = Path(__file__).parent / "measured_any.json"      # jobs and arms tried one setting at a time (engine/measure_any.py)
ANY = json.loads(_ANY.read_text())["jobs"] if _ANY.exists() else {}
# A table counts only if it was made with today's gripper settings and after the last engine change that moved
# results. That was the fix that stops held parts drifting in the fingers (28 December 2026, 16:08 UTC): rerunning
# older tables after it, 6 of 69 Allegro runs and 2 of 69 G1 runs came out differently. Move this date forward
# whenever `python -m engine.recheck` on a table's raw runs shows differences, and measure that table again.
FRESH_SINCE = "2026-12-28T16:08"
# The same for single jobs. 17:00: the closing step now waits until both fingers feel the object, in the jobs that
# pick something up (rerunning after it, 1 of 69 SO-ARM100 table runs came out differently, in one of these jobs).
FRESH_JOB = dict.fromkeys(("bolt", "cups", "handover", "jar", "knob", "lid", "loosejar", "mug", "peg", "plug",
                           "scoop", "sort", "stack", "table", "tray", "wipe"), "2026-12-28T17:00")
for _job, _arms in ANY.items():
    for _arm_ in [b for b, row in _arms.items() if row.get("grippers", 1) != GRIPPERS or row.get("measured", "") < max(FRESH_SINCE, FRESH_JOB.get(_job, ""))]:
        del _arms[_arm_]
if MEASURED.get("grippers") != GRIPPERS:       # every rule for aim, grip, pull and press was measured with hands that held things differently: then there is no grip check, and the form says so
    MEASURED["squeeze"] = {}
G = 9.81
HELD = 4000     # g: the heaviest block the grips were measured with (measure.py, "heavy")
CHECKED = ("tray", "stack", "button", "drawer", "peg")      # the jobs these rules cover
GRIPPED = dict(tray=("block", "size", "mass", "grip"), stack=("block", "size", "mass", None), peg=("peg", None, None, None))
PEG = dict(size=24, mass=80, grip=1.0)      # the peg's fixed width, weight and friction (tasks/peg.py)
LABEL, UNIT = dict(size="width", depth="depth", height="height", mass="weight", grip="friction"), dict(size=" mm", depth=" mm", height=" mm", mass=" g", grip="")
_listed = lambda words: words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]
CALLED = dict(stack=dict(block="orange block", base="blue block"))      # what to call a thing in a sentence, where its name isn't it


def check_text(text):
    """A job file in; the choice it describes and everything wrong with it out."""
    job = jobfile.read(text)
    if job.outside and not job.bad():
        # An object beyond what the task takes is said as that, and nothing else: the rules would be judging a part the engine can't build.
        thing = (job.called or job.object.replace("_", " ")).lower()
        for key, (label, value, low, high, unit) in job.outside.items():
            how = dict(size="wide", depth="deep", height="tall", mass="").get(key, "")
            much, most = f"{value:g} {unit} {how}".strip(), f"{high if value > high else low:g} {unit} {how}".strip()
            job.short = f"The {thing} does not fit this job yet: {much}."
            job.complain("error", "range", "object", f"The {thing} is {much}. This job takes parts {'up to' if value > high else 'from'} {most}, so it does not fit yet. It is not run smaller than it is.",
                         "Use another object or another job, or give the part's own numbers under `settings:`.")
    elif not job.bad() and not job.motors and not job.puck:     # measured with the model's motors and the usual tool length
        physical(job)
        mend(job)
        if not job.bad():
            survives(job)
        if job.believed and not job.bad():
            # Every rule here takes the brain to know the job's numbers. Where it believes others, nothing below was judged with them.
            known = {f[0]: f for f in fields(job.task)}
            say = lambda k, v: f"{known[k][1].lower()} {v:g}{' ' + known[k][6] if known[k][6] else ''}"
            told = ", ".join(f"{say(k, v)} where it is {known[k][2] if k not in job.settings else job.settings[k]:g}" for k, v in job.believed.items())
            job.short = "Not checked: what the brain believes against what is true."
            job.complain("note", "unknown", next(f"believed.{k}" for k in job.believed), f"The check judged the job as it truly is. The brain works with {told}, and what that does was not checked.")
        could = lambda f: f", could be {f['low']:g} to {f['high']:g}" if f.get("ranged", True) else ", one reading, no range"
        said = ", ".join(f"{LABEL[k]} {f['value']:g}{UNIT[k]} ({f['kind']}{could(f)})" for k, f in job.sourced.items())
        count = sum(f["measured"] for f in job.sourced.values())
        if said and job.thing and job.thing.get("yours"):
            # Somebody's own object: "measured" is their word, and the file says by whom or how. Nothing here was measured by us.
            job.short = f"Your object's numbers: {count} of {len(job.sourced)} given as measured."
            fixed = [LABEL[k] for k, f in job.sourced.items() if not f["ranged"]]
            job.complain("note", "source", "object", f"From the lines under `object:`, as the file gives them: {said}. "
                         + (f"{count} of {len(job.sourced)} are given as measured; the file says by whom or how." if count else "None is given as measured.")
                         + (f" With no low and high end, {_listed(fixed)} {'is' if len(fixed) == 1 else 'are'} run at the one value only." if fixed else ""))
        elif said:
            job.short = "Numbers from the object library, none measured by us." if not count else f"Numbers from the object library, {count} measured."
            job.complain("note", "source", "object", f"From the object library: {said}. " + ("None of these was measured by us." if not count else f"{count} of {len(job.sourced)} measured."),
                         f"`python -m engine.objects {job.object}` shows where each number comes from.")
    # (The pairs in SOME reach every place too: each passed some of its starts on one MuJoCo or the other, the RB-Y1's wood all 20 on 3.8.1.)
    if job.task and job.body and job.brain and (job.task in SOLID.get(job.body, ()) or (job.body, job.task) in SOME):
        gone = [p for p in job.problems if _disproved(job, p)]
        job.problems = [p for p in job.problems if p not in gone]
    if job.task and job.body and job.brain:
        _with_the_count(job)
        past_its_edge(job)
    if job.task and job.body and job.brain and not job.bad() and not job.outside:
        starts_clear(job)
    if job.task and job.body and job.brain and not job.bad():
        too_heavy(job)
    order = dict(error=0, warning=1, note=2)
    job.problems.sort(key=lambda p: (order[p.level], p.line or 0))
    # room: how much to spare the job has where a measured rule says so (aim, grip), each dict(what, line, has, most or needs,
    # unit). Nothing where something will fail, or where the rules do not speak for this part.
    said = {p.kind for p in job.problems if p.level != "note"}       # where a warning already gives the numbers, they are not said twice
    room = [] if job.bad() else [r for r in getattr(job, "room", []) if not (r["what"] == "grip" and getattr(job, "taller", False)) and dict(aim="aim", grip="squeeze")[r["what"]] not in said]
    return dict(config=job.config() if job.task and job.body and job.brain else None,
                problems=[p.dict() for p in job.problems], ok=not job.bad(), job=job, room=room)


def starts_clear(job):
    """Does the robot already stand in something of the job before anything moves? Then neither a pass nor a failure says much,
    and Jig's own record is not quoted for it. Nothing is run for this: the scene is built and looked at (touching.py)."""
    from .touching import touching
    known = {f[0]: f for f in fields(job.task)}

    def look(**settings):
        try:
            return touching(clean(dict(job.config(), settings=dict(job.settings, **settings))))
        except (ValueError, KeyError):      # a job that cannot be built says so elsewhere
            return None
    at, found = {}, look()
    if not found:       # the ranges it has to survive, one at a time: only what stands somewhere or has a size can get in the way
        for key in [k for k in job.survive if k in known and k in ("shift", "taken", "size", "depth", "height", "open")]:
            low, high = job.survive[key]
            for end in (np.linspace(low, high, 9).round(1).tolist() if key in ("shift", "taken") else (low, high)):      # a finger can stand in a thing that is moved past it, and clear at both ends
                if not found and (found := look(**{key: end})):
                    at = {key: end}
    if not found:
        return
    part = next((word for word, names in TOUCHES if any(n in found["part"].lower() for n in names)), "arm")
    when = "".join(f", with the {_called(job, TASKS[job.task].MOVES)} {abs(v):g} mm from its usual spot" if k == "shift" else f", with {known[k][1].lower()} {v:g} {known[k][6]}".rstrip() for k, v in at.items())
    now = dict(job.settings, **at)
    back = next((k for k in known if now.get(k, known[k][2]) != known[k][2] and not look(**dict(at, **{k: known[k][2]}))), None)
    thing = _called(job, found["thing"])
    job.problems = [p for p in job.problems if not (p.kind == "unknown" and p.short.startswith(PASSED))]
    job.short = f"Starts touching: the {part} is {found['mm']:g} mm inside the {thing}."
    job.complain("warning", "start", _at(job, *at, *([back] if back else []), "body"), f"Before anything moves{when}, the {part} of the {_arm(job)} already sticks {found['mm']:g} mm into the {thing}. A run that begins like that shows little, whether it passes or not.",
                 f"Put '{known[back][1]}' back to its usual value: then it starts clear." if back else "Pick another robot, or another place or size.")


PAYLOADS = json.loads((Path(__file__).parent / "payloads.json").read_text())
LIFTS = dict(tray=1, stack=1, pour=1, cups=1, handover=1, lid=1, mug=1, rack=1, sort=1, table=1, carry=0.5)      # jobs whose `mass` hangs on one arm, and which part of it


def too_heavy(job):
    """More than the arm's maker allows. The simulated motors pull at their peak for as long as it takes, so Jig lifts it all the same, and nothing said so:
    998 g could be stacked with an SO-101 without a word. A caution with its source. It says nothing about the run, only about the real arm."""
    mass = job.settings.get("mass", {f[0]: f[2] for f in fields(job.task)}.get("mass")) if job.task in LIFTS else None
    if not mass:
        return
    kg, row, small = LIFTS[job.task] * mass / 1000, PAYLOADS["arms"].get(job.body), PAYLOADS["small"].get(job.body)
    says = lambda x: f"{math.floor(100 * x + 1e-6) / 100:g} kg" if x >= 1 else f"{math.floor(1000 * x + 1e-6):g} g"      # never rounded up past the limit
    each = " on each arm" if LIFTS[job.task] < 1 else ""
    if row and kg > (left := row["arm_kg"] - row["hand_kg"]):
        job.short = f"{row['maker']} allows at most {says(left)}{' in this hand' if row['hand_kg'] else ''}; this is {says(kg)}{each}."
        job.complain("warning", "payload", _at(job, "mass"), f"{row['maker']} allows at most {row['arm_kg']:g} kg for {row.get('of', 'this arm')}{", and less further out or in some poses" if row.get("less") else ""}" + (f", and the hand weighs {row['hand_kg']:g} kg of that" if row["hand_kg"] else "")
                     + f". This is {says(kg)}{each}. Jig doesn't hold an arm to that limit, so the run says nothing about it. Source: {row['maker']}'s own data, {'page ' if row['page'][0].isdigit() else ''}{row['page'][:60]} (engine/payloads.json has the link).", f"Make it {says(left / LIFTS[job.task])} or less.")
    elif small and kg > small:
        job.short = f"Probably too heavy for the real arm: this is {says(kg)}, about {says(small)} by its motors."
        job.complain("warning", "payload", _at(job, "mass"), f"The makers of the {_arm(job)} give no limit. By the data sheet of its motors it can just hold about {says(small)} at half its reach, for a moment. This is {says(kg)}. "
                     "That is an estimate, not a measurement. Jig doesn't hold an arm to such a limit.", f"Make it {says(small)} or less.")


TOUCHES = (("hand", ("finger", "grip", "hand", "palm", "pad", "jaw", "thumb", "knuckle", "tip")), ("shoulder", ("shoulder",)), ("foot", ("base",)))
PASSED = "Past runs"
COUNTED = "3.8.1"         # the MuJoCo of a record in never.json that names none. Since 31 December 2026 every one names its own (counted_on)
_lists = json.loads((Path(__file__).parent / "never.json").read_text())
COUNTED_ON = _lists.get("counted_on", {})      # which MuJoCo each pair was counted on: {version: {robot: [jobs]}}
SOME = {(b, t): (v, n) for v, rows in _lists.get("some", {}).items() for b, jobs in rows.items() for t, n in jobs.items()}      # pairs on neither list, counted with Script, live tracking: {(robot, job): (version, passed of 20)}
CAMERA = json.loads((Path(__file__).parent / "camera_counts.json").read_text())      # the script with the camera, the same 20 starts
NAMED = json.loads(_named.read_text()) if (_named := Path(__file__).parent / "named_counts.json").exists() else dict(mujoco="", of=0, cases={})      # the harder cases of a job's menu, counted per robot
NEVER_PASSED = "This robot has not passed this job from any of 20 starts."


def _counted(job):
    """The MuJoCo this pair's own record was counted on. A pair has one record, so one version: the newest it was counted on."""
    return next((v for v, pairs in COUNTED_ON.items() if job.task in pairs.get(job.body, ())), COUNTED)


# Reliable pairs that fail at one end of the slider: from where on, and how many of the runs out there failed.
EDGES = json.loads((Path(__file__).parent / "slider_edges.json").read_text())


# Out of reach by the sums at one end of the slider, and there in the runs: 10 of 10 each, the TALOS with the scoop 8 of 10 (the same day).
REACHED = dict(rby1=("door",), talos=("lever", "scoop"), g1=("tray",))


def _between_the_starts(job, n):
    """Does the thing stand between the outermost of the first n starts? The slider goes further than anybody counted: the Koch at -100 mm failed with the box
    it had passed with 4 times of 5 (31 December 2026). Beyond them a count says nothing, and a rule stays as it is."""
    from .sims.table import starts       # it reads run.py and the brains
    shifts = [x["shift"] for x in starts(job.task)[:n]]
    return min(shifts) <= job.settings.get("shift", 0) <= max(shifts)


def _of(job):
    """From how many starts this job's harder cases were counted: 5, or all 20."""
    return 20 if job.task in NAMED.get("twenty", ()) else NAMED["of"]


def _case(job):
    """The count for this robot in one of the job's own harder cases, as it comes from the menu: (name, passed), or None. With anything else
    changed, further aside than its starts, or another script, it is not the case that was counted."""
    if job.brain != "watch" or job.force or getattr(job, "believed", None) or job.sim != "mujoco":
        return None
    usual = {f[0]: f[2] for f in fields(job.task)}
    for name, own in TASKS[job.task].PRESETS:
        passed = NAMED["cases"].get(job.task, {}).get(name, {}).get(job.body)
        if passed is not None and all(v == own.get(k, usual[k]) for k, v in job.settings.items() if k in usual and (k != "shift" or k in own)):
            return (name, passed) if "shift" in own or _between_the_starts(job, _of(job)) else None
    return None


def _chosen(job):
    """A count of exactly this choice: this robot, this brain and these settings (named_counts.json, chosen), with the thing within the stretch that was counted."""
    if job.force or getattr(job, "believed", None) or job.sim != "mujoco":
        return None
    usual = {f[0]: f[2] for f in fields(job.task)}
    passed = CAMERA["jobs"].get(job.task, {}).get(job.body) if job.brain == "camera" else None
    if passed is not None and all(v == usual[k] for k, v in job.settings.items() if k in usual and k != "shift") and _between_the_starts(job, CAMERA["of"]) and not any((row["body"], row["brain"], row["task"]) == (job.body, job.brain, job.task) and not row["settings"] for row in NAMED.get("chosen", ())):
        return dict(passed=passed, of=CAMERA["of"], how="with the camera", beside="One of them had a knock of 40 mm.")
    return next((row for row in NAMED.get("chosen", ()) if (row["body"], row["brain"], row["task"]) == (job.body, job.brain, job.task) and row["shift"][0] <= job.settings.get("shift", usual["shift"]) <= row["shift"][1]
                 and all(v == row["settings"].get(k, usual[k]) for k, v in (usual | job.settings).items() if k in usual and k != "shift")), None)


def _plainly(job):
    """Is this the job as it comes, but for where the thing stands? What the hand takes may stand elsewhere too, for a robot
    that passed 19 or 20 of the second count, which moved it."""
    counted = MOVED_PART["passed"].get(job.task, {}).get(job.body, 0) >= 19
    usual = {f[0]: f[2] for f in fields(job.task)}
    return not job.force and not getattr(job, "believed", None) and all(v == usual[k] for k, v in job.settings.items() if k in usual and k != "shift" and not (k == "taken" and counted))


def _count_of(job):
    """The runs of exactly this job, for this robot, from several starts: (passed, of, MuJoCo), or None. As it comes, or as one of its own harder cases; between the
    outermost starts, in MuJoCo, with Script, live tracking, or with the camera's script (camera_counts.json). Such a count is said, and not a table of single runs in its place ("more starts have not been
    counted", for the G1's wiping with 15 of 20 on record), nor "Can't say yet". A reliable pair counts as 19."""
    if job.brain == "camera" and (row := _chosen(job)):
        return row["passed"], row["of"], NAMED["mujoco"]
    if job.brain != "watch" or job.sim != "mujoco":
        return None
    if case := _case(job):
        return case[1], _of(job), NAMED["mujoco"]
    if not _plainly(job) or not _between_the_starts(job, 20):
        return None
    if job.task in SOLID.get(job.body, ()):
        return 19, 20, _counted(job)
    if job.task in NEVER.get(job.body, ()):
        return 0, 20, _counted(job)
    version, passed = SOME.get((job.body, job.task), ("", None))
    return None if passed is None else (passed, 20, version)


def _at_the_stop(job):
    """A hand whose jaws stop before they meet can pass the usual bolt with a knob exactly as wide as they close."""
    least = _closes_to(job)
    if job.task != "bolt" or not least or job.settings.get("width", 30) != least:
        return ""
    return f" The knob is just as wide as this hand's fingers close, {least:g} mm: a narrower one slips through."


# Pairs whose count turns round in another simulator, and why: (short, text). The page shows the line up to its first full stop. ALOHA 20 starts in MuJoCo as it is, 20 with joint friction that holds, 20 in Drake. The xArm 7's crank likewise, but Drake doesn't run that job.
HANGS_ON_MUJOCO = {("aloha", "sequence"): ("; in Drake 0 of 20", " It hangs on MuJoCo: there the friction in this arm's shoulder and elbow slowly gives way, so the arm sinks on and presses 1.6 mm deep, with 1.5 asked. "
                                          "With friction that holds it gets 0.7 mm and passes 0 of 20, in MuJoCo as in Drake."),
                   ("aloha", "button"): ("; in Drake 0 of 20", " It hangs on MuJoCo: there the friction in this arm's shoulder and elbow slowly gives way, so the arm sinks on and presses 1.7 mm deep, with 1.5 asked. "
                                         "With friction that holds it gets 0.9 mm and passes 0 of 20, in MuJoCo as in Drake."),
                   # 500 starts of our own, 1 January 2027: 20 each at 0.6 mm (usual), half of it, a quarter and next to none. Gen3: 20 of 20 even with next to none
                   ("panda", "clamp"): ("; with half the hold against turning 9 of 20", " This pass hangs on how firmly the fingers hold the handles against turning. That firmness is an estimate of ours, worked out from the handle. With half of it, the clamp goes on tilted by 15 to 16.5 degrees, where 15 are allowed, and 9 of 20 pass. Drake, another simulator, works the hold out from the area that touches, without this number, and passes 20 of 20."),
                   ("ur5e", "clamp"): ("; with half the hold against turning 9 of 20", " This pass hangs on how firmly the fingers hold the handles against turning. That firmness is an estimate of ours, worked out from the handle. With half of it, the clamp goes on tilted by 15 to 16.5 degrees, where 15 are allowed, and 9 of 20 pass. Drake, another simulator, works the hold out from the area that touches, without this number, and passes 20 of 20."),
                   ("iiwa", "clamp"): ("", " It still passes 20 of 20 with half the firmness against turning that we assume for the fingers' hold on the handles."),
                   ("xarm7", "clamp"): ("", " It still passes 20 of 20 with half the firmness against turning that we assume for the fingers' hold on the handles."),
                   ("piper", "clamp"): ("; its hand is narrower than the handles", " Don't count on this with a real clamp: the hand opens 70 mm and the handles are 77 mm wide. In the simulation the fingers land on them and slip down round the clamp."),
                   # Our count, 20 starts each, 1 January 2027: 1 of 20 with no resistance to turning at all, 20 with 0.6 mm for the knife alone. On the other main arms it passes without any
                   ("xarm7", "table"): ("; it hangs on our estimate of how firmly the knife is held", " This pass hangs on how firmly the fingers hold the knife against turning. That firmness is an estimate of ours, and nobody has measured it for this hand. "
                                        "With none at all the knife turns in the fingers, and it passes 1 of 20."),
                   # Our count, 20 starts each, 1 January 2027; the UR5e and the KUKA pass 20 of 20 in MuJoCo, Drake and PyBullet, the Panda too except for one start in Drake
                   ("gen3", "battery"): ("; in PyBullet 14 of 20", " Another simulator gives a different count: in PyBullet it passes 14 of 20. There the battery turns in the fingers and lags behind the hand by about six degrees, "
                                         "so when the hand lets go its button is still level with the contact's upper edge. It's chance whether the spring then pushes it under or over. We followed this in two starts."),
                   ("xarm7", "battery"): ("; in PyBullet 11 of 20", " Another simulator gives a different count: in PyBullet it passes 11 of 20. As the battery goes down, a finger touches the holder's plastic housing. "
                                          "Without that touch the four failed starts we tried again all pass."),
                   ("xarm7", "crank"): ("; with joint friction that holds 10 of 20", " Half of it hangs on how MuJoCo works out joint friction: there the friction in this arm's joints slowly gives way. With friction that holds, also in MuJoCo, "
                                        "it turns the crank just the same but pushes about 4 N harder to the side, 29 to 30 N where 30 is allowed, and passes 10 of 20."),
                   # Our count, 20 starts, 2 January 2027. With a quarter of the step the time over the limit gets shorter, so it may come from the simulation
                   # Our count, 2 January 2027, the 20 starts
                   ("aloha", "pour"): ("; from +60 mm on 1 of 8", " All its misses lie on one side: with the bowl at +60 mm or more on the slider 1 of 8 passed, everywhere else 12 of 12. Some of the beads go past the bowl."),}

# Why a robot fails a harder case, where somebody has looked: (on the line, behind it). The force is read at every step of the simulation. Our count, 20 starts each, 2 January 2027; the peaks at the crank
# were tried again with a quarter of the step: they stay as long as they were, and on the PiPER they come with each new target of the arm and get shorter with the step
SIDE = "; too much side load on the shaft"
CASE_WHY = {("ur5e", "crank", "Long crank"): (SIDE, " While it turns, the arm pushes sideways on the shaft a little too hard, with 30 to 32 N, and 30 are allowed."),
            ("ur5e_franka", "crank", "Long crank"): (SIDE, " While it turns, the arm pushes sideways on the shaft too hard, with 35 to 37 N, and 30 are allowed."),
            ("duo", "crank", "Long crank"): (SIDE, " In 12 of its 18 misses the arm pushes sideways on the shaft too hard while it turns, with 31 to 39 N, and 30 are allowed. In the other 6 the hand comes off the handle."),
            ("panda", "crank", "Long crank"): (SIDE, " In half of the starts the arm pushes sideways on the shaft too hard while it turns, with up to 44 N, and 30 are allowed."),
            ("piper", "crank", "Long crank"): (SIDE, " It goes over the side load allowed for a few milliseconds, each time the arm gets a new target. With the targets spread evenly it stayed under in the two starts we tried."),
            ("rby1", "pushturn", "Delicate spring"): ("; it presses too hard", " It presses on the spring with 10 N, and 6 are allowed."),
            ("rby1", "pushturn", "Stiff closure"): ("; the cap doesn't turn", " The cap's inner disc never turned."),
            ("aloha", "loosejar", "A lid screwed on tight"): ("; the lid doesn't turn", " The lid turned by 0.3 degrees at most."),
            ("rby1", "loosejar", "A lid screwed on tight"): ("; the lid doesn't turn", " The lid never turned.")}
# Harder cases where the walk says "may be out of reach" and the runs say the hand gets there, so the walk's guess is left out. At the crank: the whole turn is made, and the side load or a slipping finger fails it.
# The others stop at the same step by the same distance in the usual job too, and that one these robots pass from at least 19 of 20 starts.
GOT_THERE = {*((b, "crank", "Long crank") for b in ("ur5e", "ur5e_franka", "duo", "panda")), *(("rby1", "pushturn", c) for c in ("Delicate spring", "Stiff closure", "Turn without pressing")),
             ("aloha", "loosejar", "A lid screwed on tight"), ("rby1", "loosejar", "A lid screwed on tight")}

# Hands that passed a job only with the 10 mm of resistance to turning on the spot that every held thing had until 2 January 2027: with how many mm they were tried instead, and how many of 20 passed then.
# What passes with none is the record's own count. Our count, 20 starts each, 1 January 2027. A reason only where somebody has followed it step by step: so far the TALOS
HUNG_ON_TWIST = {("leap", "peg"): (4, 20), ("leap", "scoop"): (4, 20), ("allegro", "peg"): (4, 18), ("dg5f", "key"): (4, 0), ("talos", "cups"): (2, 20, "This arm tips its hand by about 20 degrees as it lifts the cup, and the cup turns in the fingers on the way. We followed this in one start.")}


def _why_it_fails(job, now):
    """For a pair that fails: why, in a sentence, where somebody has looked; or what its earlier passes hung on. now: how many of its 20 starts pass today."""
    if (job.body, job.task) not in HUNG_ON_TWIST:
        why = getattr(TASKS[job.task], "WHY_FAILS", {}).get(job.body, "") if now < 19 else ""       # a robot that can be picked and fails: the job's own file says why, WHY_FAILS = {"duo": "The knife turns in its hand."}
        return f" {why}" if why else HANGS_ON_MUJOCO.get((job.body, job.task), ("", ""))[1] if now else ""
    mm, passed, *why = HUNG_ON_TWIST[job.body, job.task]
    return (" Its earlier passes hung on how firmly the fingertips hold against turning. Nobody has measured that for this hand. "
            + (f"With a resistance of {mm} mm it's {passed} of 20, without it {now}." if passed else f"Not even with a resistance of {mm} mm does it pass.") + "".join(f" {x}" for x in why))


def _stood_still(job):
    """What the 20 starts did not move, in words, or nothing. On eleven jobs they move the place a thing goes to and never the
    thing the hand takes, so 20 passes there are 20 tries at the placing and one spot for the grasp. Where that thing was moved
    too, in a count of its own (moved_part.json), that count is said for the robot it was made with."""
    from .train import PARTLY, TAKES_FROM_ONE_SPOT      # one list for both pages; test_train holds it against the tasks
    if job.task not in TAKES_FROM_ONE_SPOT:
        return f" {PARTLY[job.task]}" if job.task in PARTLY else ""
    passed = MOVED_PART["passed"].get(job.task, {}).get(job.body)
    where = MOVED_PART["misses"].get(job.task, {}).get(job.body)
    return (f" The starts moved the place it goes to. The thing it {'pushes' if job.task == 'push' else 'takes'} stood in the same spot every time."
            + ("" if passed is None else f" In a second count, in MuJoCo {MOVED_PART['newer'].get(job.task, MOVED_PART['mujoco'])}, that was moved too, 20 to 100 mm: {passed} of {MOVED_PART['of']} passed.")
            + (f" It misses from about {where['from']} mm to the {where['side']}." if where else ""))


def _no_grip_check(job):
    """Which part of the choice has no measured grip rules, in one short line, or nothing. The same UR5e can get a
    calculation with one hand and a count with the other, and nothing said which part made the difference (30 December 2026)."""
    if not TASKS[job.task].GRIPS or job.body in MEASURED["squeeze"] and job.task in CHECKED:
        return ""
    if not MEASURED["squeeze"]:       # the hands hold differently than when it was measured
        return " No grip check yet."
    if job.body in MEASURED["squeeze"]:
        return " No grip check for this job yet."
    arm = BODIES[job.body].get("arm")
    return " No grip check with this hand yet." if arm and any(b in MEASURED["squeeze"] and row.get("arm") == arm for b, row in BODIES.items()) else " No grip check for this robot yet."


def _who_can(job):
    """What to do instead, for a robot that never passed a job: the same arm with another hand if that one passes, else two that do."""
    arm = BODIES[job.body].get("arm")
    able = [b for b in sorted(BODIES, key=lambda b: (b not in ("panda", "ur5e"), list(BODIES).index(b))) if b != job.body and job.task in SOLID.get(b, ())]
    same = [b for b in able if arm and BODIES[b].get("arm") == arm]
    able = same[:1] or able[:2]
    if not able:
        return "No robot here passes this job reliably yet."
    return f"Pick another robot. With the usual settings {' and '.join('the ' + BODIES[b]['name'] for b in able)} {'pass' if len(able) > 1 else 'passes'} this job."


# Settings that change how wide or long the thing in the hand is. One of these can turn a pair that never passed into one that
# does (a crank handle as wide as the jaws close), so with one of them changed nothing is promised from the never-passed list.
HANDLED = {"size", "width", "diameter", "depth", "height", "thick", "thickness", "opening", "length", "taper", "taken"}


def _unmeasured(job, where, why):
    """The note under a job no rule or table speaks for. It says what a reader can use: the robot's own record where there is
    one, and otherwise that these settings were not checked."""
    if row := _chosen(job):
        job.short = f"{PASSED} in MuJoCo {NAMED['mujoco']} · {row['passed']} of {row['of']} passed {row['how']}."
        return job.complain("note", "unknown", where, f"With exactly this choice the {_arm(job)} passed this job from {row['passed']} of {row['of']} starts. {row['beside']} That is from runs, not from a rule.")
    solid = job.brain == "watch" and job.task in SOLID.get(job.body, ())       # the record was made with this brain
    # passed from none of 20 starts with any of the three scripts. A harder case with a count of its own says that instead: the PiPER never closed the clamp as it comes, and 20 of 20 with slippery handles
    never = job.brain in LOOKS and job.task in NEVER.get(job.body, ()) and not ((case := _case(job)) and (case[1] or HANDLED & {k for k in job.settings if k in dict(TASKS[job.task].PRESETS).get(case[0], {})}))
    usual = {f[0]: f[2] for f in fields(job.task)}
    changed = {k for k, v in job.settings.items() if k in usual and k != "shift" and v != usual[k]}
    counted = _plainly(job) and _between_the_starts(job, 20)      # a reliable pair says its count to the end of the slider: 1,136 of 1,156 runs at the very ends passed, and past_its_edge() has the others
    if never and changed and not changed & HANDLED and not job.force and not getattr(job, "believed", None) and job.sim == "mujoco":
        job.short = "Never passed with the usual settings, and other settings hardly ever help."
        job.complain("error", "never", where, f"With the usual settings the {_arm(job)} has not passed this job from any of 20 starts, with any of the three scripts. Changing a setting hardly ever helps such a pair: "
                     "of 200 runs of pairs like this with something changed, 3 passed. That is from runs, not from a rule.", _who_can(job))
        job.problems[-1].asked = True       # no setting is known to mend it
        return
    if never:       # the LEAP hand with the mug said "the hand gets to every place", though Jig's own record says that pair never passed
        job.short = f"{NEVER_PASSED} Counted on MuJoCo {_counted(job)}." if counted else f"Not checked: these settings. With the usual ones it never passed (MuJoCo {_counted(job)})."
        text = (f"With the usual settings the {_arm(job)} has not passed this job from any of 20 starts, with any of the three scripts. That is from runs, not from a rule."
                + (_why_it_fails(job, 0) if counted else f" {why} So these settings were not checked. Run it to find out."))
    elif solid and _plainly(job):
        # never.json keeps only a threshold.
        count = "20 of 20" if job.task == "tray" and job.body in ("talos", "rby1") else "at least 19 of 20"
        job.short = f"{PASSED} in MuJoCo {_counted(job)} · {count} passed with the usual settings{HANGS_ON_MUJOCO.get((job.body, job.task), ('', ''))[0]}." + _no_grip_check(job)
        text = f"With the usual settings the {_arm(job)} passed this job from {count} starts. That is from runs, not from a rule: nothing else was checked." + _stood_still(job) + _at_the_stop(job) + HANGS_ON_MUJOCO.get((job.body, job.task), ("", ""))[1] + ("" if job.sim == "mujoco" else " Those runs were in MuJoCo, not in the simulator chosen here.")
    elif counted and job.brain == "watch" and (job.body, job.task) in SOME:
        version, count = SOME[job.body, job.task]
        job.short = f"{PASSED} in MuJoCo {version} · {count} of 20 passed with the usual settings{HANGS_ON_MUJOCO.get((job.body, job.task), ('', ''))[0] if count else ''}."
        text = f"With the usual settings the {_arm(job)} passed this job from {count} of 20 starts. That is from runs, not from a rule." + _why_it_fails(job, count) + ("" if job.sim == "mujoco" else " Those runs were in MuJoCo, not in the simulator chosen here.")
    elif _plainly(job) and not (job.brain == "watch" and (job.body, job.task) in SOME):
        job.short = "Not checked yet for this robot and job."       # the page knows this line by "Not checked yet" and leaves it out once there are runs with these settings (app.js): change both together
        text = f"{why} Run it to find out."
    elif case := _case(job):
        job.short = f"{PASSED} in MuJoCo {NAMED['mujoco']} · {case[1]} of {_of(job)} passed in this case{CASE_WHY.get((job.body, job.task, case[0]), ('', ''))[0]}."
        text = f"In the case '{case[0]}' the {_arm(job)} passed {case[1]} of {_of(job)} runs, each from another start, one of them with a knock of 40 mm. That is from runs, not from a rule." + CASE_WHY.get((job.body, job.task, case[0]), ("", ""))[1]
    else:
        version, count = SOME.get((job.body, job.task), ("", None)) if job.brain == "watch" else ("", None)
        job.short = "Not checked: these settings." + (_no_grip_check(job) if count is None else f" With the usual ones {count} of 20 passed (MuJoCo {version}).")
        text = f"{why} So these settings were not checked" + (", though with the usual ones this robot passes the job" if solid else "") + ". Run it to find out."
    return job.complain("note", "unknown", where, text)


def _disproved(job, p):
    """A warning says "too close to call". Where the engine's own record has called it, the record counts: this robot passed
    this job from at least 19 of 20 starts across its range, some knocked, so with nothing else changed the hand does get
    there. (On 29 December the page said "Hand may fall 53 mm short" beside a G1 that had just opened the drawer.)"""
    if p.level != "warning" or p.kind not in ("reach", "aim") or p.kind == "aim" and job.brain != "watch":
        return False
    if p.kind == "reach" and SAME in p.text:      # short of it with everything standard too
        # ... unless one of this job's settings puts the place further off than the job on record had it. Of 161 jobs with one
        # setting at its end where this warning went, 10 were such, and 3 of those runs failed (G1 drawer pulled 160 mm, SO-ARM100
        # cupboard starting 100 degrees open, Koch sorting parts 160 mm high). The other 151 fall short as the standard job does.
        return FURTHER not in p.text
    usual = {f[0]: f[2] for f in fields(job.task)}
    return all(v == usual[k] for k, v in job.settings.items() if k in usual and k != "shift")


def _with_the_count(job):
    """A rule has something to say about a job that was also counted, exactly as it is, from several starts. The reason stays first and the count comes behind it.
    Only where the two contradict each other the runs decide: "will fail" is not said where at least half of them passed, and no hand is called short of a place
    where all of them did. (TALOS with the wide box: 112 mm short by the sums, 5 of 5 in the runs, 31 December 2026.)"""
    count, case = _count_of(job), _case(job)
    if not count or not case and job.brain == "watch" and job.task in SOLID.get(job.body, ()):
        return
    passed, of, version = count
    if passed == of:
        job.problems = [p for p in job.problems if p.level == "note" or p.kind not in ("reach", "aim")]
    elif case and job.brain == "watch" and (job.body, job.task, case[0]) in GOT_THERE:
        job.problems = [p for p in job.problems if p.level == "note" or p.kind != "reach"]
    for p in job.problems:
        if p.level == "note" or p.kind not in ("reach", "aim", "squeeze", "press", "pull", "arm", "setting", "place", "opening", "narrow", "way", "edge") or (p.short or "").startswith("Can't start"):
            continue
        if not case and not passed and p.level == "error":       # it says already that this fails, whatever the settings
            continue
        against = p.level == "error" and 2 * passed >= of
        p.level = "warning" if against else p.level
        p.short = f"{p.short} {passed} of {of} past runs passed." if p.short else p.short
        p.text += f" From {of} starts of exactly this job {passed} {'run' if passed == 1 else 'runs'} passed (MuJoCo {version})" + (", so that is too close to call." if against else ".")


BLUR = 1        # mm. A limit is this wide on both sides. It was 3 until 1 January 2027: 57 fresh runs in such a rim brought 3 failures, and a warning that hardly ever comes true isn't read.


def past_its_edge(job):
    """A reliable pair that fails at one end of the slider (slider_edges.json, 60 runs and more at each such end; the usual job only). Out there the count of the usual starts is not said.
    More than BLUR past the edge it fails. Around the edge, and where failures come and go before it or instead of it (unsure), it is too close to call.
    gaps are stretches in the middle where it fails, with passes on both sides; the advice points past all of them."""
    row = EDGES["pairs"].get(job.body, {}).get(job.task)
    if not row or job.outside or job.brain != "watch" or job.sim != "mujoco" or not _plainly(job) or job.settings.get("taken"):
        return
    aside = job.settings.get("shift", 0)
    end = row.get("-" if aside < 0 else "+", {})
    edge, unsure, gaps = end.get("edge"), end.get("unsure"), end.get("gaps", [])
    gap = next((g for g in gaps if abs(g[0]) - BLUR <= abs(aside) <= abs(g[1]) + BLUR), None)
    if gap:       # nearer in and further out it passes: the PiPER's hand comes down on the mug, or sets it down askew
        near, far, failed, of = gap
        level = "error" if failed == of and abs(near) <= abs(aside) <= abs(far) else "warning"
        job.problems = [p for p in job.problems if not (p.level == "note" and p.short.startswith((PASSED, "Can't say yet")))]
        if not any(p.level == "error" for p in job.problems):
            count = f"between {near:g} and {far:g} mm {failed} of {of} runs failed"
            job.short = f"{'Not in this spot' if level == 'error' else 'Close to a bad spot'}: {count}."
            job.complain(level, "end", _at(job, "shift"), f"On both sides of this spot the {_arm(job)} passes this job, but {count} (MuJoCo {EDGES['mujoco']})" + ("." if level == "error" else ". That is too close to call."),
                         (f"Move it at most {inner:g} mm to that side, or at least " if (inner := np.ceil(abs(gaps[0][0]) - BLUR) - 1) >= 1 else "Leave it at its usual spot, or move it at least ") + f"{np.floor(abs(gaps[-1][1]) + BLUR) + 1:g} mm" + ("." if inner >= 1 else " to that side."))
        return
    if edge and abs(aside) >= abs(edge[0]) - BLUR:
        level, (at, failed, of) = "error" if abs(aside) > abs(edge[0]) + BLUR else "warning", edge
        short = f"{'Too far aside' if level == 'error' else 'Close to its limit'}: from {at:g} mm on {failed} of {of} runs failed."
    elif unsure and abs(aside) >= abs(unsure[0]):
        level, (at, failed, of) = "warning", unsure
        short = f"Unsure this far aside: {failed} of {of} runs failed."
    else:
        return
    job.problems = [p for p in job.problems if not (p.level == "note" and p.short.startswith((PASSED, "Can't say yet")))]
    if any(p.level == "error" or p.kind == "edge" for p in job.problems):       # a rule says already why (ALOHA pours past a bowl far to one side)
        return
    job.short = short
    good = abs(unsure[0]) if unsure else abs(edge[0]) - BLUR
    between = f"between {at:g} and {edge[0]:g} mm" if (at, failed, of) == tuple(unsure or ()) and edge else f"from {at:g} mm on"
    job.complain(level, "end", _at(job, "shift"), f"Nearer to its usual spot the {_arm(job)} passes this job reliably, but {between} {failed} of {of} runs failed (MuJoCo {EDGES['mujoco']})" + ("." if level == "error" else ". That is too close to call."),
                 f"Move it at most {np.ceil(good) - 1:g} mm to that side.")


def check(config, survive=None):
    """The same for one choice made on the page, as it stands: a list of dict(level, kind, line, short, text, fix).
    One choice has no ranges to survive and one seed, so nothing is assumed about either. survive: the ranges the page
    is about to draw many runs from, dict(mass=[600, 900]). What is wrong at their ends comes back with kind "survive"."""
    known = {f[0] for f in fields(config["task"])}
    survive = {k: tuple(v) for k, v in (survive or {}).items() if k in known and isinstance(v, (list, tuple)) and len(v) == 2}
    found = check_text(jobfile.write(config, survive=survive, seeds=1))
    return Said(found["problems"], found["room"])


class Said(list):
    """The check's answers as a list, as before, with `room` beside them: how much the job has to spare (see check_text)."""

    def __init__(self, problems=(), room=()):
        super().__init__(problems)
        self.room = list(room)

    def __reduce__(self):       # it travels between processes (the page's server asks in a process of its own)
        return Said, (list(self), self.room)


CHANGED = ("button", "mug", "knob", "lever", "table", "drawer", "sequence", "clamp")        # jobs that work differently since their rules were measured. Take one out once it is measured again
# The same for one arm on one job: dict(job=(arm, ...)). The SO-ARM100's cups: "fails even
# with the usual settings" rested on one old run, and the pair passes some starts (the independent count, 30 December 2026).
STALE = dict(cups=("so100",), jar=("so100",))      # the jar: measured before this arm came down beside the lid (30 December 2026)
LOOKS = ("routine", "glance", "watch")       # the brains whose way of finding things these rules know


def _brain(key):
    """A brain in a sentence, by the name the page shows for it. Never by words of the check's own: the names change."""
    return f"the brain “{BRAINS[key]['name']}”"


# The settings worth turning first for each kind of problem. A fix is found by trying, not by formula.
TURN = dict(blind=("shift", "knock", "blur", "shake"), runners=("open",), weight=("offset", "size", "depth"), squeeze=("mass", "grip", "size"), opening=("size",), narrow=("size", "depth"), press=("spring", "travel", "most"), pull=("drag", "load", "open"),
            reach=("open", "shift", "knock"), place=("shift", "knock"), aim=("shift", "knock", "blur", "shake", "tol", "gap"))


def _trial(job, reach, settings=None, brain=None, body=None, force=None, notes=False):
    """What the check would say about the same job with something changed. notes: also what it would leave unchecked."""
    t = copy.copy(job)
    t.settings, t.brain, t.body = dict(job.settings, **(settings or {})), brain or job.brain, body or job.body
    t.force = None if body and body != job.body else force or job.force      # a force belongs to the gripper it was set on
    t.problems, t.short = [], ""
    physical(t, reach)
    return [p for p in t.problems if p.level != "note" or (notes and p.kind == "unknown")]


def _after(whole, left="", partly=True):
    """What stands after a fix, in as few words as say it: nothing is left, what is still open, or that more remains.
    ("This change settles the point above" said nothing a reader could use; 29 December.)"""
    if whole:
        return "Then nothing is left against the job."
    if partly:
        return f"Still not checked then: {left}" if left else "The rest of the job is not checked."
    return "Other points against the job remain."


def _open(short, text=""):
    """What a note says was not checked, as the end of a sentence: "this shape (...).", "the knock (only knocks at 0.6 s were measured)."."""
    short = short.rstrip(".")
    if "was not: " in text:     # a shape nothing measured answers for, with the reason
        return f"this shape ({text.split('was not: ')[-1].rstrip('.')})."
    if short.startswith(("Not checked yet for this robot", "Not checked: these settings", PASSED, NEVER_PASSED)):
        return ""       # nothing particular: the job has no rules
    if "Not checked: " in short:
        return short.split("Not checked: ")[-1] + "."
    m = re.match(r"(.*?) (?:was|were)? ?not checked(?:: (.*))?$", short)
    if m:
        what = m.group(1)[0].lower() + m.group(1)[1:]
        return (f"{what} ({m.group(2)})" if m.group(2) else what) + "."
    return short[0].lower() + short[1:] + "."


LESS = ("knock", "blur", "shake", "look", "offset")      # trouble a job has or has not: a fix may take some away, never add


def mend(job):
    """Replace every fix with changes the check has tried on this very job. A change is offered only if
    the problem is gone with it, warnings included, and the text says whether the whole job then gets a clean bill."""
    found = [p for p in job.problems if p.level != "note"]
    if not found or any(p.kind in ("file", "range") for p in job.problems):
        return
    known = {f[0]: f for f in fields(job.task)}
    now = {k: f[2] for k, f in known.items()} | job.settings
    # A robot that doesn't get its hand to this job's places even as it comes: no setting will mend that.
    lost = any(p.kind in ("reach", "way") for p in found) and _plain(job) > 0
    slow = any(p.kind in ("reach", "way") for p in found) and not lost      # only then is the walk through the steps needed
    kinds = lambda problems: {q.kind for q in problems}
    until = time.time() + 0.6       # trials that need the walk are slow: look for fixes this long, then say what was found
    late = lambda: slow and time.time() > until
    for p in found:
        if getattr(p, "asked", False):      # a scan no setting changes, and who can take it is already said
            continue
        if lost and p.kind == "reach" and FURTHER in p.text:
            # One of this job's own settings puts the place further off than the standard job has it: then that setting is
            # to blame and the fix names it. (G1, drawer opened by 150 mm: passed 5 of 5 at 120 mm and 0 of 5 at 150, and the
            # page said "No setting is to blame", 29 December.)
            changed = [k for k, v in job.settings.items() if k in known and k not in PLACE and v != known[k][2]]

            def back(keys):
                """The job with these settings as the standard job has them: what is then left, the engine's record counted."""
                t = copy.copy(job)
                t.settings, t.problems, t.short = dict(job.settings, **{k: known[k][2] for k in keys}), [], ""
                physical(t, True)
                solid = t.task in SOLID.get(t.body, ())
                return [q for q in t.problems if (q.level != "note" or q.kind == "unknown") and not q.short.startswith(PASSED) and not (solid and _disproved(t, q))]      # its own record is a pass, nothing left open
            nearer = lambda left: not any(q.kind == "reach" and FURTHER in q.text for q in left)
            keys = next(([k] for k in changed if nearer(back([k]))), changed)
            left = back(keys)
            if keys and nearer(left):
                # the usual value by its number, unless that is 0 and stands for something else ("as wide as it is")
                words = " and ".join(f"'{known[k][1]}' back to " + (f"{known[k][2]:g}{' ' + known[k][6] if known[k][6] else ''}, its usual value" if known[k][2] else "its usual value") for k in keys)
                rest_ = [q for q in left if q.level != "note"]
                open_ = next((_open(q.short, q.text) for q in left if q.kind == "unknown"), "")
                p.fix = f"Put {words}. " + (
                    "The hand then stops short only as far as with the usual settings, which may pass all the same." if rest_ and all(q.kind == "reach" and SAME in q.text for q in rest_) else
                    _after(not left, open_, not rest_))
                p.changes = [dict(settings={k: known[k][2] for k in keys})] if not left else []
            else:
                p.fix = "This job's own settings put that place further off than the usual ones do. Set them back one at a time to find which."
            continue
        if lost and p.kind in ("reach", "way"):
            # A warning, so nothing here may sound like "will fail"; unless the robot's own record says it never passed.
            p.fix = ("Pick another robot for this job: this one has not passed it from any of 20 starts with the usual settings." if job.task in NEVER.get(job.body, ())
                     else "No setting causes this: it is the same with the usual settings. If the run fails, pick another robot.")
            continue
        gone = lambda **change: _trial(job, slow, **change)

        still = {}      # per change: what is then still not checked, in a few words

        def rest(**change):
            """With this change: 0 nothing is left, 1 part of the job is then not checked, 2 other problems remain."""
            left = [q for q in _trial(job, slow, notes=True, **change) if not q.short.startswith(PASSED)]       # the robot's own record is a pass, not something left open
            still[json.dumps(change, sort_keys=True)] = next((_open(q.short, q.text) for q in left if q.kind == "unknown"), "")
            return 2 if any(q.level != "note" for q in left) else 1 if left else 0
        options = []        # (how big a change, the words for it, what is left with it (see rest), the change itself)
        if p.kind == "opening" and {"depth", "height"} <= known.keys() and not now.get("shape") and not late():
            # A box that does not go between the fingers as it lies may do so on another face: the same part, turned. That
            # comes before any other robot, with the sizes it then has (a block of 50 by 50 by 40 mm, 29 December:
            # the check offered another robot, and laying the block on its side was what helped).
            wide, deep, tall = now["size"], now.get("depth") or now["size"], now.get("height") or now["size"]
            turned = [dict(size=w, depth=d, height=h) for w, d, h in ((wide, tall, deep), (tall, deep, wide)) if (w, d, h) != (wide, deep, tall)]
            turned = [c for c in turned if all(known[k][3] <= v <= known[k][4] for k, v in c.items()) and p.kind not in kinds(gone(settings=c))]
            if turned:
                best = min(turned, key=lambda c: (rest(settings=c), c["height"]))
                options.append((-2, f"lay it on another face, so that it is {best['size']:g} mm wide, {best['depth']:g} mm deep and {best['height']:g} mm high", rest(settings=best), dict(settings=best)))
        for key in [k for k in TURN.get(p.kind, ()) if k in known] or ([] if p.kind in ("arm", "way", "hands") or slow else list(known)):
            _, label, default, low, high, step, unit = known[key]
            if key in job.sourced or late():
                continue        # the object is what it is; its width, weight and friction are not ours to turn
            # A knock, a camera error, changing light or a weight off centre is trouble the job has or doesn't have. Nobody
            # mends a job by adding some: only less of what is there is offered (a knock that happens to cancel the
            # move was offered before). And when a knock comes is only worth changing if there is one.
            ends = (low, high) if key not in LESS else (0,) if now[key] else ()
            if key == "knock_at" and not now.get("knock"):
                ends = ()
            for end in ends:
                n = round(abs(end - now[key]) / step)
                if n < 1:
                    continue
                at = lambda i: round(now[key] + (end - now[key]) * i / n, 4) if i < n else end
                clear = lambda i: p.kind not in kinds(gone(settings={key: at(i)}))
                rungs = sorted({min(n, 2 ** k) for k in range(12)}) if not slow else sorted({max(1, n // 4), max(1, n // 2), n})
                first = next((i for i in rungs if clear(i)), None)
                if first is None:
                    continue
                lo = max([i for i in rungs if i < first], default=0)
                while first - lo > 1 and not slow:       # the nearest value that clears it, between the last that didn't and the first that did
                    mid = (lo + first) // 2
                    lo, first = (lo, mid) if clear(mid) else (mid, first)
                # The nearest value that clears this problem may leave something else open that a little further does
                # not (a part 90 mm high: 88 mm stops the tipping, but only to 80 mm was this arm measured). One change
                # after which nothing is left is worth more than the nearest one.
                if not slow and first < n and rest(settings={key: at(first)}):
                    whole = next((i for i in rungs if i > first and not rest(settings={key: at(i)})), None)
                    if whole is not None:
                        lo = max([i for i in rungs if i < whole and i >= first], default=first)
                        while whole - lo > 1:
                            mid = (lo + whole) // 2
                            lo, whole = (lo, mid) if not rest(settings={key: at(mid)}) else (mid, whole)
                        first = whole
                value, onward = at(first), first == n or clear(n)
                # a value on the setting's own steps reads better than 526.25 g, if it clears the problem too
                snap = round((math.floor if end == low else math.ceil)(value / step + (1e-9 if end == low else -1e-9)) * step, 6)
                if snap != value and low <= snap <= high and p.kind not in kinds(gone(settings={key: snap})):
                    value = snap
                # Each way is something to do, with the setting under the name the page and the job file give it.
                words = f"set '{label}' to {value:g}{' ' + unit if unit else ''}" + ("" if not onward or first == n else " or less" if end == low else " or more")
                if value == 0 and default == 0 and key in ("depth", "height"):       # 0 there stands for "as wide as it is": nobody sets a height of 0 mm
                    words = f"put '{label}' back to its usual value, as wide as the part is"
                if key in LESS:     # less of it, whichever way it points
                    words = (dict(knock="take the knock out", blur="take out the steady position error", shake="take out the jumping position error",
                                  look="use the usual light, colours and cameras", offset="put the weight in the middle")[key]
                             if value == 0 else f"bring '{label}' down to {abs(value):g}{' ' + unit if unit else ''}" + (" or less" if onward else ""))
                elif key == "shift" and value == 0:
                    words = "leave it in its usual spot"
                options.append((first * step / (high - low), words, rest(settings={key: value}), dict(settings={key: value})))
        grip = grip_force(job.body)
        if p.kind == "squeeze" and grip and "low" in grip and not late():
            # Turn the gripper up, as far as its maker allows: the first whole newton that clears it.
            set_to = job.force or grip["now"]
            tries = [n for n in range(int(set_to) + 1, int(grip["high"]) + 1)]
            first = next((n for n in tries if p.kind not in kinds(gone(force=n))), None)
            if first:
                # first of the fixes, like another brain for the aim: the part is what it is, the gripper can be turned up
                options.append((-1, f"turn the grip force up to {first:g} N or more (now {set_to:g} N; {grip['source']})", rest(force=first), dict(force=first)))
        if p.kind in ("aim", "blind"):
            # Another brain is what a person would really reach for, so it comes first.
            # One of them is enough: the one that keeps looking, unless only the other gives a clean bill. The one that
            # never looks is no fix anybody reaches for.
            brains = sorted((rest(brain=b), b != "watch", b) for b in LOOKS if b not in (job.brain, "routine") and p.kind not in kinds(gone(brain=b)))
            options += [(-1, f"use {_brain(b)}", left, dict(brain=b)) for left, _, b in brains[:1]]
        # Another arm is offered only if the check then has nothing left at all, notes included: an arm it knows nothing
        # about "clears" every problem by not being checked.
        # And only an arm with rules of its own: one known from a table with one setting changed at a time got a clean
        # bill for a job with three things changed, and missed when the fix was run.
        arms = [(BODIES[b]["name"], 0, b) for b in BODIES if b != job.body and b in MEASURED["squeeze"] and job.task in CHECKED
                and not late() and not gone(body=b) and not rest(body=b)]
        # One useful fix rather than three possible ones: the nearest change, and one other way if there is one.
        face = next((o for o in options if o[0] == -2), None)      # the same part on another face: said first whatever else there is
        options = sorted([o for o in options if o is not face], key=lambda o: (o[2], o[0]))[:2]
        # The same arm with another gripper is the nearer change, and it is named as that: "use the UR5e" reads like
        # nonsense to somebody who has the UR5e with another hand on it.
        same = [a for a in arms if BODIES[job.body].get("arm") and BODIES[a[2]].get("arm") == BODIES[job.body]["arm"] and BODIES[a[2]].get("gripper") in GRIPPER_NAMES]
        if (arms or same) and (len(options) < 2 or p.kind in ("arm", "way", "opening", "narrow", "squeeze", "press", "pull", "reach")):
            other = (1, f"use another gripper: the {GRIPPER_NAMES[BODIES[same[0][2]]['gripper']]}", 0, dict(body=same[0][2])) if same else \
                (1, "use another arm: the " + " or the ".join(a[0] for a in arms[:2]), 0, dict(body=arms[0][2]))
            options = options[:1] + [other]
        if not options and not face and late():
            p.fix = "Move it nearer, or pick another robot."
            continue
        if not options and not face:
            # A robot without rules of its own can't get a clean bill, but Jig's record may say it passes this very job. Until
            # 30 December the line here was "no other robot here does", also where the Panda passes it 20 times of 20.
            able = list(itertools.islice((b for b in sorted(BODIES, key=lambda b: (b not in ("panda", "ur5e"), list(BODIES).index(b))) if b != job.body and job.task in SOLID.get(b, ())
                                          and p.kind not in kinds(gone(body=b))), 2)) if job.brain == "watch" and not late() else []      # two are named, so no more are asked
            if able:
                p.fix = f"No single setting fixes this. With the usual settings {' and '.join('the ' + BODIES[b]['name'] for b in able)} {'pass' if len(able) > 1 else 'passes'} this job."
                p.changes = [dict(body=able[0])] if _plainly(job) else []
                continue
            p.fix = "No single setting fixes this, and no other robot here does." if not job.object else f"No robot here manages this with the {job.object.replace('_', ' ')}."
            continue
        whole, partly = [o for o in options if o[2] == 0], [o for o in options if o[2] == 1]
        shown = whole or partly or options
        p.changes = [o[3] for o in whole]       # what each offered fix changes, for trying it in a real run
        # The sentence after the change stands on its own: a page shows it under the reason, away from the change.
        if face:
            # Turning the part comes first and is the first change to try; one other way follows, a robot or gripper if there is one.
            other = next((o for o in shown if o[3].get("body")), None) or (shown[0] if shown and shown[0][2] <= face[2] else None)
            words = face[1] + ". " + _after(face[2] == 0, still.get(json.dumps(face[3], sort_keys=True), ""), face[2] == 1)
            p.fix = words[0].upper() + words[1:] + (f" Or {other[1]}." if other else "")
            p.changes = [face[3]] + [o[3] for o in whole if other and o is other]
            continue
        left = still.get(json.dumps(shown[0][3], sort_keys=True), "")
        p.fix = ", or ".join(o[1] for o in shown) + ". " + _after(bool(whole), left, bool(partly))
        p.fix = p.fix[0].upper() + p.fix[1:]


def survives(job):
    """The job is fine as written. Is it also fine at the ends of everything it says it has to survive?
    Each range is tried at its low and its high, on its own and together (up to 16 corners), with every seed asked for.
    Nothing is run: this is the same check, asked again."""
    known = {f[0]: f for f in fields(job.task)}
    ranges = {k: v for k, v in job.survive.items() if k in known}
    job.edges = []      # how far each range holds, as numbers: dict(key, sure, fails, near, far, at, kind, level, seed)
    seeds = [(job.seed + i) % 10 ** 6 for i in range(job.seeds)]
    if not ranges and len(seeds) < 2:
        return
    corners = [{}] + [{k: end} for k, pair in ranges.items() for end in pair]
    count = 2 ** len(ranges)
    for i in range(min(count, 16)):
        mask = i if count <= 16 else i * (count - 1) // 15
        corner = {k: pair[(mask >> j) & 1] for j, (k, pair) in enumerate(ranges.items())}
        if corner and corner not in corners:
            corners.append(corner)
    worst = {}      # (kind of problem, level): the first place it shows, and how often
    tried = 0
    for corner in corners:
        for seed in seeds:
            t = copy.copy(job)
            t.seed = seed
            left = _trial(t, False, settings=corner)
            tried += 1
            for p in left:
                where, n = worst.get((p.level, p.kind), ((corner, seed, p), 0))
                worst[p.level, p.kind] = (where, n + 1)
    # which end of its range each value is: the range may have been set on the page, where nobody has seen a job file
    end = lambda k, v: f", the {'upper' if v == max(ranges[k]) else 'lower'} end of {'the' if len(corner_of[0]) == 1 else 'its'} range" if k in ranges and ranges[k][0] != ranges[k][1] else ""
    corner_of = [{}]
    words = lambda corner, seed: " and ".join([f"{known[k][1].lower()} {v:g}{' ' + known[k][6] if known[k][6] else ''}{end(k, v)}" for k, v in corner.items()]
                                              + ([f"seed {seed}"] if seed != job.seed else [])) or "as written"
    for (level, kind), ((corner, seed, p), n) in sorted(worst.items()):
        at = next((f"survive.{k}" for k in corner if f"survive.{k}" in job.where), "seeds" if seed != job.seed and "seeds" in job.where else "survive")
        many = len(corner) > 1
        what = p.short.removeprefix("Too close to call: ")
        job.short = (f"{'Fails' if level == 'error' else 'May fail'} at the end of {'a' if many else 'the'} range: {what[:1].lower() + what[1:]}")[:90]
        corner_of[0] = corner
        t = copy.copy(job)
        t.seed = seed
        said, narrower, rows = _edges(t, ranges, corner, known)
        job.edges += [dict(row, kind=kind, level=level, seed=seed) for row in rows]
        job.complain(level, "survive", at, f"The job is fine as written, but not over the whole of {'its ranges' if many else 'its range'}. With {words(corner, seed)}: {p.text}"
                     + (f" ({n} of the {tried} cases tried have this problem.)" if n > 1 else "") + "".join(" " + x for x in said),
                     ("Narrow a range: " if many else "Narrow the range: ") + ", or ".join(narrower) + "." if narrower else "Narrow the range.")


def along(job, key, corner, far, fine):
    """Walk one setting from the good end of its range (far) to the bad one (corner[key]), everything else as in corner.
    Gives (sure, fails): the last value at which the check has nothing against the job, and the first at which it says
    the job will fail (None if it never does); between the two it is too close to call. None if even the good end isn't clear.
    Both are rounded to `fine`, towards the cautious side, and found by asking the check, so they hold for every rule at once."""
    near = corner[key]

    def state(value):
        left = _trial(job, False, settings=dict(corner, **{key: value}))
        return 2 if any(p.level == "error" for p in left) else 1 if left else 0

    if near == far or state(far):
        return None
    worst = state(near)
    if not worst:
        return near, None
    up = near > far

    def cut(level):      # a: the last value known to be below this level, b: the first known to be at it
        a, b = far, near
        for _ in range(40):
            if abs(b - a) <= fine / 4:
                break
            mid = (a + b) / 2
            a, b = (mid, b) if state(mid) < level else (a, mid)
        return a, b

    whole = lambda v, towards_far: round((math.floor if towards_far == up else math.ceil)(v / fine + (1e-9 if towards_far != up else -1e-9)) * fine, 6)
    sure = whole(cut(1)[0], True)
    sure = min(sure, max(far, near)) if up else max(sure, min(far, near))
    sure = max(sure, far) if up else min(sure, far)
    fails = whole(cut(2)[1], False) if worst == 2 else None
    return sure, fails


def _worst(job, ranges, corner, known):
    """The corner to state the edges at: every range at an end, the ends named in `corner` kept, and the rest at
    whichever end leaves the least room. So "up to 780 g at friction 0.1" is said at the friction that hurts most."""
    free = [k for k, (low, high) in ranges.items() if k not in corner and low != high]
    if not free or len(free) > 3:
        return corner

    def room(full):      # how much of the ranges is clear when walked towards this corner, as a share
        total = 0
        for key, (low, high) in ranges.items():
            if low == high:
                continue
            far = high if full[key] == low else low
            found = along(job, key, full, far, known[key][5] / 10)
            total += 0 if found is None else abs(found[0] - far) / (high - low)
        return total

    fulls = [dict(corner, **{k: ranges[k][(mask >> j) & 1] for j, k in enumerate(free)}) for mask in range(2 ** len(free))]
    return min(fulls, key=room)


def _edges(job, ranges, first, known):
    """For a corner the check has something against: how far each range can go before that starts, in sentences, and
    the narrower ranges that would be clear. first: the corner where the problem showed."""
    said, narrower, rows = [], [], []
    worst = _worst(job, ranges, first, known)
    for key, (low, high) in ranges.items():
        if key not in worst or low == high:
            continue
        _, label, _, _, _, step, unit = known[key]
        amount = lambda v: f"{v:g}{' ' + unit if unit else ''}"
        walk = lambda corner: along(job, key, corner, high if corner[key] == low else low, step / 10)
        # at the worst ends of the other ranges if the good end is clear there, else with the others as they showed the problem
        corner, found = next(((c, f) for c in (worst, first) if key in c and (f := walk(c)) is not None), (None, None))
        if found is None:
            continue
        sure, fails = found
        near, far = corner[key], high if corner[key] == low else low
        # name only the other settings whose end changes the answer
        other = lambda k: ranges[k][0] if corner[k] == ranges[k][1] else ranges[k][1]
        matter = [k for k in corner if k != key and k in ranges and walk(dict(corner, **{k: other(k)})) != found]
        rest = ", ".join(f"{known[k][1].lower()} {corner[k]:g}{' ' + known[k][6] if known[k][6] else ''}" for k in matter)
        way, beyond = ("up to", "above") if near > far else ("down to", "below")
        line = (f"At {rest}, nothing" if rest else "Nothing") + f" stops it {way} {label.lower()} {amount(sure)}"
        if fails is None:
            line += f"; from there to {amount(near)} it is too close to call."
        elif fails == sure:
            line += f"; {beyond} that it will fail."
        else:
            line += f"; from there to {amount(fails)} it is too close to call, and {beyond} that it will fail."
        said.append(line)
        rows.append(dict(key=key, sure=sure, fails=fails, near=near, far=far, at=dict(corner)))      # the same as numbers, to score against runs
        a, b = sorted((far, sure))
        if a != b:
            narrower.append(f"'{label}' {a:g} to {amount(b)}")
    return said, narrower, rows

_HIGH = Path(__file__).parent / "measured_knock_high.json"       # from which height on a knock set by height comes at all (measure_knock_high.py)
HIGH = json.loads(_HIGH.read_text()) if _HIGH.exists() else {}
KNOCK_ONLY = ("shift", "knock", "knock_at", "knock_high")       # what may differ from the usual job for that table to speak


def no_knock(job, s):
    """A knock set by the hand's height that will not come: the lowest height at which it does come for this robot, job and
    script, in mm (0 if it never came up to 200 mm). None if the knock comes, or nothing was measured: another robot,
    a start further than 60 mm aside, or any other setting changed (a taller part brings the hand down elsewhere)."""
    if not s.get("knock") or not s.get("knock_high") or HIGH.get("grippers") != GRIPPERS or job.task in CHANGED:
        return None
    first = HIGH.get("arms", {}).get(job.body, {}).get(job.task, {}).get(job.brain)
    usual = {f[0]: f[2] for f in fields(job.task)}
    if first is None or abs(s["shift"]) > 60 or any(s[k] != usual[k] for k in usual if k not in KNOCK_ONLY):
        return None
    if job.brain == "routine" and s["shift"] not in (0, 60, -60):
        # The script that never looks sends its hand to the usual spot wherever the thing stands, so how near the hand comes
        # to it changes with every start: a lid 17 mm aside was knocked at 5 mm where the table says 10 (fresh run, 30
        # December 2026). For this script only the three starts that were run speak.
        return None
    return first if not first or s["knock_high"] < first else None


def physical(job, reach=True):
    s = {f[0]: f[2] for f in fields(job.task)} | job.settings
    job.room = []
    takes = uses.takes(job.brain)
    idle = [k for k in uses.SENSOR if s.get(k)] if not takes["positions"] else []
    if idle:
        # The position sensor's error on a brain that reads no positions (uses.py): the run is the same without it, so the
        # job is checked without it, and one line says so.
        kept = job.settings
        job.settings = dict(kept, **{k: 0 for k in idle})
        try:
            physical(job, reach)
        finally:
            job.settings = kept
        job.complain("note", "unused", idle[0], uses.UNUSED + (" It looks through a camera itself; a camera that is off is written `misplaced:` in a job file." if takes["cameras"] or takes["cameras"] is None
                                                             else " It never reads where the engine says things are.") + " The job was checked without it.",
                     "Take it out, or pick a brain that is told positions.")
        return
    first = no_knock(job, s)
    if first is not None:
        # The job runs without its knock, so it is judged without it, and the knock is said not to come.
        kept = job.settings
        job.settings = dict(kept, knock=0, knock_high=0)
        try:
            physical(job, reach)
        finally:
            job.settings = kept
        thing = _called(job, TASKS[job.task].MOVES)
        if not job.bad() and not any(p.level == "warning" for p in job.problems):
            job.short = "This knock will not come."
        job.complain("note", "knock", "knock_high",
                     (f"The knock is set for when the hand is {s['knock_high']:g} mm above the {thing}. In this job the {_arm(job)}'s hand does not come that near: "
                      + (f"measured, the knock first comes at {first:g} mm." if first else "measured, it came at no height up to 200 mm.")
                      + " So the knock will not come, and the run says nothing about surviving one. The job was checked as it will run, without it."),
                     f"Set it to {first:g} mm or more." if first else "Set the knock by the clock instead.")
        return
    if weight_outside(job, s) or no_fit(job, s) or no_knob(job, s) or no_mug(job, s) or too_thin(job, s) or past_edge(job, s) or not_where_it_was(job, s) or no_room(job, s):
        return      # the engine doesn't build such a part, or refuses it for this hand: the run ends before anything moves
    # An imported arm has no measured limits. A walk through the steps can wrongly
    # predict failure even for a job the arm can do. Keep only structural refusals.
    if BODIES[job.body].get("unmeasured"):
        if TASKS[job.task].HANDS > BODIES[job.body].get("hands", 1):
            return within(job, s)
        if _count_of(job):
            return _unmeasured(job, "body", "")
        if press_itself(job, s) or landed(job, s) or pressed(job, s):
            return
        job.short = "Can't say yet for this robot and job."
        return job.complain("note", "unknown", "body",
                            f"We can't say whether the {_arm(job)} will pass. No limits have been measured for this setup. Run it to find out.")
    job.table, job.hold = None, (1.0, 1.0)      # the squeeze table and the doubt for this part's shape, if it is not the usual one
    scan = bool(getattr(job, "thing", None) and job.thing.get("scan"))
    odd = odd_shape(job.task, s) or scan
    beyond = SCANNED if scan else cover(job, s) if odd else ""       # what about this shape nothing measured answers for
    if job.task == "drawer":
        drawer_limits(job, s)
    if reach and job.brain in LOOKS and not job.outside:
        within(job, s)
    tall(job, s)
    sheet = ANY.get(job.task, {}).get(job.body)
    count = _count_of(job)
    if job.task in CHANGED and (press_itself(job, s) or landed(job, s)):       # before the older sheets: these are newer than all of them
        return
    if job.body in STALE.get(job.task, ()) or sheet and (job.task in SOLID.get(job.body, ()) and (not sheet["base"] or job.brain == "watch" and _plainly(job)) or count and count[0]):
        # With nothing changed the record of 20 starts says more than a sheet of single runs, of which the page showed nothing (35 of the
        # independent count's setups, 30 December 2026). And where that sheet's one run failed, the record counts.
        blind(job, s)
        return _unmeasured(job, "body", f"The {_arm(job)} does this job differently since its numbers were measured.")
    if job.task in CHANGED:
        blind(job, s)
        if pressed(job, s):
            return
        return _unmeasured(job, "task", "This job changed since its rules were measured.")
    missing = ["this job"] * (job.task not in CHECKED) + [f"the {_arm(job)}"] * (job.body not in MEASURED["squeeze"])
    late = bool(s["knock"]) and (s["knock_high"] > 0 or abs(s["knock_at"] - 0.6) > 0.05)       # every knock behind the aiming rules came at 0.6 s, before the hand goes down
    when = knock_when(job, s) if late and job.body in MEASURED["squeeze"] and job.task in CHECKED else None
    # A knock after 1 s comes once the hand has gone down. Until then the thing stands where the shift put it, and the job
    # is judged that way (knock left out). For a brain that doesn't look again it is judged a second time as it stands
    # after the knock, and only a miss both ways is promised: the knock can also push the thing back into reach.
    knocked = None
    if when == "early":
        late = False        # before the hand goes down: the usual knock
    elif when == "harmless" or (when == "fails" and job.brain != "watch"):
        late, knocked, s = False, (s if job.brain != "watch" else None), dict(s, knock=0)
    # Where the tables say nothing about the knock, the aim is still judged both ways, and a miss both before and after
    # the knock is promised. That the knock itself is survived stays unchecked, and the note below says so.
    both = late and job.brain in LOOKS
    if both:
        knocked = s if job.brain != "watch" else None
    if missing and job.body in ANY.get(job.task, {}) and not odd:
        before = len(job.problems)
        general(job, s, ANY[job.task][job.body])
        hand_hold(job, s)
        if late:
            # Where the thing stands while the arm works is then not what these tables assume. Nothing about its place is certain.
            for p in job.problems[before:]:
                if p.level == "error" and p.kind in ("place", "aim", "arm"):
                    p.level, p.text = "warning", p.text + " But the knock here comes at another moment than the one measured, so that is too close to call."
            job.short = "Not checked: a knock at this moment (only 0.6 s was measured)."
            job.complain("note", "unknown", "knock_high" if s["knock_high"] else "knock_at", f"Whether the arm copes with this knock was not checked: every knock measured so far came at 0.6 s, before the hand goes down, and this one comes {_moment(s)}.")
        elif count:       # none passed: the table's reason stays, the count comes behind it (_with_the_count), or alone where the page doesn't show the reason
            _unmeasured(job, "body", "")
        return
    if missing:
        blind(job, s)
        return _unmeasured(job, "task" if job.task not in CHECKED else "body", f"There are no rules or measurements yet for {' or '.join(missing)}.")
    known_grip = MEASURED.get("grippers") == GRIPPERS      # measured with the hands as they are now; python -m engine.measure writes it
    if not known_grip and job.task in GRIPPED:
        job.short = "Grip not checked: the hands' force is being measured again."
        job.complain("note", "unknown", "body", "Whether the hand can hold this weight was not checked: its force changed and has not been measured again yet.")
    for rule in (opening,) + ((squeeze,) if known_grip else ()) + (press, pull, far):
        rule(job, s)
    if job.brain in LOOKS and (both or not late):     # also for a shape nothing was measured for: a hand that misses the part misses it whatever its shape
        aim(job, dict(s, knock=0) if both else s)
    if odd and not s["shape"] and (s["depth"] or s["size"]) != s["size"]:
        # How far off the hand may be was measured with cubes. A box longer one way is turned before it is taken, and it
        # forgave more than the cube rule allows in the practice runs, so a miss is not promised for it.
        for p in job.problems:
            if p.level == "error" and p.kind == "aim":
                p.level, p.text = "warning", p.text + " But that was measured with cubes, and this box is longer one way than the other, so it is too close to call."
    if odd and not beyond and job.brain in ("glance", "watch") and not any(p.kind == "aim" for p in job.problems):
        # How much camera error each shape took when measured (measure_shapes: side and shake). Up to there the cube
        # rule stands; beyond it a cylinder slips out between the fingers and a long box misses its place sooner than a cube.
        careful = s["shape"] or job.task == "stack"
        still, jumpy = (9, 10) if careful else (15, 30)
        fixed, jumps = (s["blur"] + s["shake"], 0) if job.brain == "glance" else (s["blur"], s["shake"])
        if fixed > still or jumps > jumpy:
            what = "a cylinder" if s["shape"] else "a part of another shape on the stack" if job.task == "stack" else "a box that is not a cube"
            job.short = "Position error not measured this far for this shape."
            job.complain("warning", "aim", _at(job, "blur", "shake", "shape", "depth", "height"),
                         f"With {what}, a position error was tried up to {still} mm if it is steady and {jumpy} mm if it jumps, and this job has "
                         f"{fixed:g} mm and {jumps:g} mm. Beyond that it was held or placed less surely than a cube. That is too close to call.",
                         "Lower the position error, or use a cube.")
    if knocked:
        t = copy.copy(job)
        t.problems, t.short = [], ""
        aim(t, knocked)
        still = any(p.level == "error" and p.kind == "aim" for p in t.problems)
        # Off to one side before the knock and to the other after it: the knock carries the thing past where the hand
        # is, and a peg pressed down there has dropped into its hole as the hole came by (seventh unseen set).
        rides = {TASKS[job.task].MOVES} | ({"handle"} if job.task == "drawer" else set())
        was, now = beliefs(job, dict(knocked, knock=0))[0], beliefs(job, knocked)[0]
        still = still and not any(was[n][1] * now[n][1] < 0 for n in rides if n in was)
        for p in job.problems:
            if p.level == "error" and p.kind == "aim" and not still:
                p.level, p.text = "warning", p.text + f" But the knock at {knocked['knock_at']:g} s moves the thing once more, and that can undo it. That is too close to call."
        # The brain that never looks: its knocks were measured with the thing in its usual spot. Starting elsewhere, the
        # same knock can carry it out of the hand's reach if it comes before the hand does (seen when an offered fix was
        # run: 25 mm from the usual spot is forgiven, knocked 20 mm further it is not). Fine before and a miss after
        # is then too close to call.
        after = [p for p in t.problems if p.kind == "aim" and p.level != "note"]
        if when == "harmless" and job.brain == "routine" and s["shift"] and after and not any(p.kind == "aim" and p.level != "note" for p in job.problems):
            job.short = f"Too close to call: knocked {abs(knocked['knock']):g} mm at {knocked['knock_at']:g} s from another start."
            job.complain("warning", "aim", _at(job, "knock", "knock_at", "shift"),
                         f"A knock of {abs(knocked['knock']):g} mm at {knocked['knock_at']:g} s did no harm when it was measured with the {TASKS[job.task].THING} in its usual spot. Here it starts {abs(s['shift']):g} mm from there, "
                         "and where the knock leaves it this brain would miss it. Whether the hand is done before the knock comes was not measured from this start. That is too close to call.",
                         f"Start it in its usual spot, or use {_brain('watch')}.")
    if when == "fails" and not any(p.level != "note" and p.kind == "aim" for p in job.problems) and not job.bad():
        size, at = abs((knocked or s)["knock"]), (knocked or s)["knock_at"]
        job.short = f"Too close to call: knocked {size:g} mm at {at:g} s."
        job.complain("warning", "aim", _at(job, "knock_at", "knock"),
                     f"A knock of {size:g} mm at {at:g} s: when knocks at other moments were measured, the {_arm(job)} failed this job with every knock this "
                     "large at the moments either side, with everything else as usual. Here more may differ, so that is too close to call.", "Make the knock smaller, or let it come earlier.")
    near = tall_runs(job, s) if beyond and getattr(job, "taller", False) and not job.bad() else None
    if near:
        # Taken near its top: said from the runs made that way and from nothing else. All passed: fine. Some failed: too
        # close to call, with the count. Never "will fail": a neighbour that failed at 140 mm has passed at 150.
        passed, runs, where = near
        start = f"This part is {s.get('height') or s['size']:g} mm tall and the {_arm(job)}'s fingers are {_finger(job.body):g} mm long, so it is taken near its top. "
        if passed == runs:
            job.short = f"Tall part: all {runs} measured runs nearest to it passed."
            return job.complain("note", "tall", _at(job, "height"), start + f"That was measured: the {runs} runs nearest to this part ({where}) all passed.")
        job.short = f"Tall part: {runs - passed} of the {runs} measured runs nearest to it failed."
        spoilt = job.task == "tray" and not s.get("shape") and not TALLER.get("repaired")
        if runs - passed == 1 and runs >= 8 and not spoilt:      # a lone failure among passes: said, with the count, and not as a warning
            return job.complain("note", "tall", _at(job, "height"), start + f"That was measured: of the {runs} runs nearest to this part ({where}), one failed and the others passed.")
        if spoilt:
            # MuJoCo 3.8.1 sometimes reports a box, for one step, 50 to 120 mm deep in another box and throws it over; a tall box in
            # the tray got it often. Found on 30 December 2026: of 37 failed square boxes behind this table 36 pass without that
            # fault, of 32 failed longer ones 17, and all 43 that had passed pass again. The engine now does such a run again, so the
            # failures in this table no longer say what a run will show. Until it is counted again, they are not quoted.
            job.short = "Tall box: being counted again."
            return job.complain("note", "unknown", _at(job, "height"), start + "Whether it arrives is being counted again: many failures of tall boxes in our earlier runs were a fault of the simulator, which threw them over. "
                                "Such a run is now done again without that fault. Run it to find out.")
        return job.complain("warning", "tall", _at(job, "height"), start + f"That was measured: of the {runs} runs nearest to this part ({where}), {runs - passed} failed. That is too close to call.",
                            "Make it shorter or lighter, or run it to find out.")
    if scan:
        job.problems = [p for p in job.problems if p.kind not in GRIP_KINDS]
        job.room = [r for r in job.room if r["what"] != "grip"]
        job.short = SCAN
        return job.complain("note", "unknown", "object", "The rules for holding a part were measured with boxes and cylinders. This one is a scanned shape, written as the box around it. "
                            "Its reach, the hand's opening against that box and the brain's aim were checked; whether the hand holds it was not: " + SCANNED + ".")
    if beyond and not job.bad():
        job.short = TALL if getattr(job, "taller", False) else "Not checked: whether a part of this shape tips, rolls or slips."
        side = "the side the fingers close on" if not s.get("shape") and (closes_on(job, s) or 0) > min(s["size"], s.get("depth") or s["size"]) else "its narrow side"
        return job.complain("note", "unknown", "size", f"The rules were measured with this job's usual part. For this one, {side}, weight and friction were checked. "
                            f"Whether its shape lets it tip, roll or slip was not: {beyond}.")
    if late:
        job.short = "Not checked: a knock at this moment (only 0.6 s was measured)."
        return job.complain("note", "unknown", "knock_high" if s["knock_high"] else "knock_at", f"Whether the arm copes with this knock was not checked: every knock measured so far came at 0.6 s, before the hand goes down, and this one comes {_moment(s)}. The rest (grip, force, reach) was.")
    if job.brain not in LOOKS:
        if _chosen(job):
            return _unmeasured(job, "brain", "")
        job.short = ("Jig checks the grip. It" if any(r["what"] == "grip" for r in job.room) else "Jig") + " can't predict this brain's aim."
        job.complain("note", "unknown", "brain", f"How well the brain `{job.brain}` finds things was not checked. The rest (grip, force, reach) was.")


def _moment(s):
    """When the knock comes, in words: by the clock, or by how high the hand is."""
    return f"when the hand is {s['knock_high']:g} mm above" if s["knock_high"] else f"at {s['knock_at']:g} s"


def knock_when(job, s):
    """A knock at another moment than the 0.6 s the rules were measured with: what the knocks measured at 0.2 to 6 s say.
    "early": it comes before the hand goes down, where 0.2 s and 1 s came out alike, so it counts like the usual one.
    "harmless": at the measured moments either side every knock this size or larger was survived.
    "fails": at both, every knock this size or smaller... failed. None: nothing measured answers."""
    row = KNOCKS.get("when", {}).get(job.brain, {}).get(job.body, {}).get(job.task)
    if not row or KNOCKS.get("grippers") != GRIPPERS or s["knock_high"]:      # measured by the clock only
        return None
    at, size = s["knock_at"], abs(s["knock"])
    if at <= 1.0:
        return "early" if row["early"] else None
    before = max((r for r in row["at"] if r[0] <= at), key=lambda r: r[0])
    after = min((r for r in row["at"] if r[0] >= at), key=lambda r: r[0])
    if size <= min(before[1], after[1]):
        # Measured with the job's usual part (a light cube, the usual button, drawer and hole). A heavy or long part in
        # the hand was pulled out by the same knock in the practice runs. So the same knocks were measured with one of
        # the job's own settings changed at a time (measure_knocks --other), and another part is answered only between
        # the usual value and a changed one that was measured, from the worst of the tables on the way there.
        usual = True
        for key, _, normal, *_ in TASKS[job.task].FIELDS:
            if s[key] == normal or (key in ("depth", "height") and not normal and s[key] == s.get("size")):
                continue
            if key in ("shape", "depth", "height") and any(f[0] == "size" and s["size"] != f[2] for f in TASKS[job.task].FIELDS):
                usual = False       # the other shapes were knocked at the usual width only
                break
            side = 1 if s[key] > (normal or s.get("size", 0)) else -1
            tried = sorted((r for r in KNOCKS.get("other", {}).get(job.brain, {}).get(job.body, {}).get(job.task, []) if r[0] == key and (r[1] - (normal or s.get("size", 0))) * side > 0),
                           key=lambda r: r[1] * side)
            upto = next((i for i, r in enumerate(tried) if (r[1] - s[key]) * side >= 0), None)
            if upto is None:
                usual = False       # beyond the furthest value tried on that side, or a setting no knock was measured with
                break
            for _, _, table in tried[:upto + 1]:
                if at < table[0][0] or size > min(max((r for r in table if r[0] <= at), key=lambda r: r[0])[1], min((r for r in table if r[0] >= at), key=lambda r: r[0])[1]):
                    usual = False
        # Measured with the brain knowing exactly where the thing is, too. With a camera 11 mm off, the block was taken
        # off its middle and a knock that was harmless at 3 and 4 s pulled it out of the hand (fifth unseen set).
        # Where the thing starts: the brains that look were measured at five starts and the table holds the worst of
        # them (row["moved"]); the brain that never looks moves the same wherever the thing is. Without that, 60 mm.
        # The brain that never looks takes nothing from the camera: 30 of 30 late-knock runs came out the same in every
        # figure with a camera error of up to 30 mm as without.
        exact = job.brain == "routine" or (not s["blur"] and not s["shake"])
        anywhere = row.get("moved") or job.brain == "routine" or abs(s["shift"]) <= 60
        return "harmless" if usual and exact and anywhere else None
    if before[2] is not None and after[2] is not None and size >= max(before[2], after[2]):
        return "fails"
    return None


def hand_hold(job, s):
    """A hand without squeeze rules of its own, in the tray job: too heavy for what it kept when weighed at several
    frictions and widths together (the one-setting table has weight and friction only one at a time). Only ever a
    "will fail": more friction never held less, so what it kept at the next friction up bounds what it keeps here."""
    rows = HANDS.get("hold", {}).get(job.body)
    if not rows or job.task != "tray" or HANDS.get("grippers") != GRIPPERS or any(p.level == "error" for p in job.problems):
        return
    _, size, mass, mu = held(job, s)
    frictions, widths = sorted({r[1] for r in rows}), sorted({r[0] for r in rows})
    if mu > frictions[-1] or not widths[0] <= size <= widths[-1]:
        return      # not weighed with more friction than that, or at this width
    above = min(f for f in frictions if f >= mu)
    beside = {max(w for w in widths if w <= size), min(w for w in widths if w >= size)}
    near = [r for r in rows if r[1] == above and r[0] in beside]
    if any(r[3] for r in near):
        return      # it kept the heaviest block tried there
    most = max(r[2] for r in near)
    if mass > most * 1.25 + 20:
        wide = " and ".join(f"{w:g}" for w in sorted(beside))
        kept = f"at most {most:g} g" if most else "none of the blocks tried, from 20 g up"
        job.short = f"Grip too weak: {mass:g} g, held {most:g} g when measured." if most else "Grip too weak: held no block this wide when measured."
        job.complain("error", "squeeze", _at(job, "mass", "grip", "size"),
                     f"The block weighs {mass:g} g and its friction is {mu:g}. When weighed in the simulator, the {_arm(job)} kept {kept} "
                     f"at friction {above:g} with a block {wide} mm wide" + (f": {mass - most:g} g too heavy." if most else "."),
                     f"Make it {most:g} g or lighter, or raise its friction." if most else "Pick another width, or another hand.")


def _tried(row):
    """How many runs stand behind one robot's table in measured_any.json: as it comes, each setting on its own, four other places, and 20 moves with the script that never looks."""
    return 1 + sum(len(marks) - 1 for marks in row["settings"].values()) + len(row["place"]) - 1 + (20 if row["moved"] else 0)


def general(job, s, row):
    """A job or arm without rules of its own: what was seen when each setting was tried on its own."""
    arm, task = _arm(job), TASKS[job.task](s)
    away = s["shift"] + s["knock"]
    spots = row["place"]
    near = [max((m for m in spots if m[0] <= away), default=spots[0]), min((m for m in spots if m[0] >= away), default=spots[-1])]
    # Each setting was tried with the thing in its usual spot and the brain knowing exactly where it was.
    # Anywhere else, what was seen there only counts if the same held at the tried spots either side.
    # A failure seen there stands with a worse view of the thing too. Somewhere else it stands only if it
    # failed at every spot that was tried.
    moved = abs(away) > 10
    elsewhere = moved or s["blur"] > 0 or s["shake"] > 0 or job.brain != "watch"
    sure = lambda failing: not moved or all(ok != failing for _, ok in spots)
    if not row["base"]:
        # As it comes this arm fails the job. Does one of the settings, as written here, make it work?
        known, saved, other, offer = {f[0]: f for f in fields(job.task)}, [], [], None
        for key, marks in row["settings"].items():
            _, label, default, low, high, step, unit = known[key]
            v, works = s[key], [m[0] for m in marks if m[1]]
            below = max((m for m in marks if m[0] <= v), default=marks[0])
            above = min((m for m in marks if m[0] >= v), default=marks[-1])
            if below[1] and above[1]:
                saved.append(label.lower())
            elif abs(v - default) >= step / 2:
                other.append(label.lower())
            if works and offer is None:
                best = min(works, key=lambda x: abs(x - v))
                offer = f"It managed with '{label}' at {best:g}{' ' + unit if unit else ''} and the rest as usual."
        if not saved:
            job.short = f"The {arm} fails this job even with the usual settings."
            # "Fails" rests on one run a spot. It is only said where 20 starts with each script say the same: on the independent
            # count of 30 December 2026 it was wrong for the SO-ARM100's cups, a pair that is not on the never-passed list.
            counted = job.task in NEVER.get(job.body, ())
            certain = sure(True) and not other and counted       # with other settings changed too, one of them sometimes rescues it
            if not certain and not counted:
                job.short = f"The {arm} failed this job in one run with the usual settings."
            return job.complain("error" if certain else "warning", "arm", "body", f"The {arm} did not manage this job with the usual settings and the {task.THING} in its usual spot. {row['why']}".strip()
                                + ("" if certain else " That was one run at each place that was tried, and more starts have not been counted. That is too close to call." if not counted else f" Here more differs from what was tried ({', '.join(other) or f'the {task.THING} is {abs(away):g} mm away'}). That is too close to call."),
                                offer or "Pick another arm for this job.")
        other = other + ["where the thing is or how the brain sees it"] * elsewhere
        job.short = "Passes only with this setting as it is here." if not other else f"Passed when only {saved[0]} was as it is here; more differs now."
        job.complain("warning" if other else "note", "arm", "body", f"With the usual settings the {arm} fails this job ({row['why'].rstrip('.')}). It managed when {saved[0]} was as it is here and the rest as usual."
                     + (f" Here {' and '.join(other)} differ too, and that was not tried together. That is too close to call." if other else ""))
        return job.complain("note", "general", "task", f"This job has no rules of its own on the {arm} yet. The answer comes from {_tried(row)} runs that tried each setting on its own.")
    known, changed, close = {f[0]: f for f in fields(job.task)}, [], False
    several = sum(abs(s[k] - f[2]) >= f[5] / 2 for k, f in known.items() if k != "knock_at") > 1       # then a short line says which setting it means
    for key, marks in row["settings"].items():
        _, label, default, low, high, step, unit = known[key]
        v, u = s[key], f" {known[key][6]}" if known[key][6] else ""
        named = lambda line: f"{label}: {line[0].lower()}{line[1:]}" if several else line
        if abs(v - default) >= step / 2:
            changed.append(label.lower())
        below = max((m for m in marks if m[0] <= v), default=marks[0])
        above = min((m for m in marks if m[0] >= v), default=marks[-1])
        if not marks[0][0] <= v <= marks[-1][0]:
            close = True
            job.short = named(f"Never tried beyond {marks[-1][0] if v > marks[-1][0] else marks[0][0]:g}{u}.")
            job.complain("warning", "setting", _at(job, key), f"{label}: {v:g}{u}. The {arm} was only tried from {marks[0][0]:g} to {marks[-1][0]:g}{u} in this job. That is too close to call.")
            continue
        if below[1] and above[1]:
            continue
        nearest = min((m[0] for m in marks if m[1]), key=lambda x: abs(x - v))
        if not below[1] and not above[1]:
            tried = f"{below[0]:g}{u}" if below[0] == above[0] else f"{below[0]:g} and at {above[0]:g}{u}"
            job.short = named(f"Failed at {tried} when tried; passed at {nearest:g}{u}.")       # the values that were run, not the one asked for: that one often lies between two of them
            # One setting's bad value is sometimes rescued by another's, or by where the thing stands. It is only
            # certain when this is the one thing that differs from what was tried.
            others = sum(abs(s[k] - known[k][2]) >= known[k][5] / 2 for k in row["settings"] if k != key)
            alone = not moved and not others
            close = close or not alone
            job.complain("error" if alone else "warning", "setting", _at(job, key), f"{label}: {v:g}{u}. The {arm} failed this job at {tried} when that was the only thing changed"
                         + ("." if alone else f", with the {task.THING} in its usual spot. Here more than that differs, and that was not tried together. That is too close to call."),
                         f"The nearest value it managed is {nearest:g}{u}.")
        else:
            good, bad = (below, above) if below[1] else (above, below)
            close = True
            job.short = named(f"Passed at {good[0]:g}{u} when tried, failed at {bad[0]:g}{u}.")
            job.complain("warning", "setting", _at(job, key), f"{label}: {v:g}{u}. The {arm} managed this job at {good[0]:g}{u} and failed at {bad[0]:g}{u}, when that was the only thing changed. That is too close to call.",
                         f"Stay on the {good[0]:g}{u} side.")
    if job.brain in LOOKS:
        grey = 10       # the never-looking brain was moved in 10 mm steps, so that is how well the edge is known
        if job.brain in ("watch", "glance"):        # it knows where the thing is, or was; can the arm do the job there?
            if not all(ok for _, ok in near):
                # The spots that were run, not the one asked for, with the slider's own sign. Where the same distance to the other side passed, that is said too.
                at = lambda xs: " and ".join(f"{x:g}" for x in xs)
                failed, passed = (sorted({x for x, ok in near if bool(ok) == good}, key=abs) for good in (False, True))
                other = [-x for x in failed if x and dict(spots).get(-x)]
                usual = f"the {task.THING} {{}} mm from its usual spot"
                job.short = (f"Passed with the {task.THING} at its usual spot, failed {at(failed)} mm from it." if passed == [0] else f"Passed with {usual.format(at(passed))}, failed at {at(failed)} mm." if passed else
                             f"Failed with {usual.format(at(failed))}" + (f", passed at {at(other)} mm." if other else "."))
                job.complain("warning" if any(ok for _, ok in near) or s["shake"] > 2 else "error", "place", _at(job, "shift", "knock"),
                             f"The {task.THING} ends up {abs(away):g} mm from its usual spot. The {arm} failed this job with it {' and '.join(sorted({f'{x:g}' for x, ok in near if not ok}))} mm away, even though this brain knew where it was."
                             + (" It managed nearby. That is too close to call." if any(ok for _, ok in near) else ""), "Keep it nearer its usual spot, or pick another arm.")
        e, shake = beliefs(job, s)
        ex, ey = e[task.MOVES]
        if changed and (abs(ex) > 0.5 or abs(ey) > 0.5 or shake) and not job.bad():
            job.short = "How far off works was measured with the usual settings only."
            job.complain("warning", "aim", _at(job, "shift", "knock", "blur", "shake"), f"How far off this arm can be was measured with the job's usual settings. Here {changed[0]} differs and the brain's idea of where the {task.THING} is will be off too. That is too close to call.")
        elif row["moved"] and (abs(ex) > 0.5 or abs(ey) > 0.5 or shake):
            lo, hi = row["moved"]
            over, allowed = max(ey - hi, lo - ey), max(hi if ey > 0 else -lo, 0)
            why, keys = _blame(job, s, task.MOVES, {task.MOVES})
            sideways = abs(ex) > 4 or shake > 2     # only errors along the direction things are moved in were measured
            if over > grey and not sideways:
                job.short = _off(abs(ey), f"{allowed:.0f}")
                job.complain("error", "aim", _at(job, *keys), f"The arm has to be within {allowed:.0f} mm of where the {task.THING} really is. It will be {abs(ey):.0f} mm off, because {why}: {abs(ey) - allowed:.0f} mm too far.", _hint(job, keys, allowed))
            elif over > -grey or (sideways and np.hypot(ex, ey) + 2 * shake > min(-lo, hi) - grey):
                job.short = _off(np.hypot(ex, ey), f"{allowed:.0f}", about=True)
                # Off only because the brain does not look (it is moved, or knocked after its one look): that is what a reader asks
                # about first, so the page shows it for these robots too, unlike their other "too close" (kind "blind").
                kind = "blind" if keys and set(keys) <= {"shift", "knock"} else "aim"
                job.complain("warning", kind, _at(job, *keys, "shake"), f"The arm has to be within about {allowed:.0f} mm of where the {task.THING} really is. It will be about {np.hypot(ex, ey):.0f} mm off, because {why}. That is too close to call.", _hint(job, keys, allowed))
    else:
        job.short = "Jig can't predict this brain's aim."
        job.complain("note", "unknown", "brain", f"How well the brain `{job.brain}` finds things was not checked.")
    if len(changed) > 1 and not job.bad():
        job.short = "Settings tried one at a time, not together."
        job.complain("warning", "setting", "settings", f"Each setting was tried on its own. {changed[0].capitalize()} and {' and '.join(changed[1:])} together were not. That is too close to call.",
                     "Change one thing at a time, or run it to find out.")
    # What came out is said only where nothing else speaks against the job and the script is one whose aim is known: then the values tried on both sides of this one passed.
    plain = len(changed) == 1 and job.brain in LOOKS and not any(p.level != "note" for p in job.problems)
    at = next((k for k in row["settings"] if known[k][1].lower() in changed), None)
    levels = {p.level for p in job.problems}
    open_ = "error" not in levels and ("warning" in levels or job.brain not in LOOKS)       # too close to call, or nobody knows where this script aims
    # What the trial runs never did is said as that, and what they did as how it ended. They moved the thing aside and the hand
    # off it, sideways and steadily. Nothing was knocked, no error jumped, and none pointed towards the robot or away from it.
    e, jumps = beliefs(job, s) if job.brain in LOOKS else ({task.MOVES: (0, 0)}, 0)
    (ex, ey), more = e[task.MOVES][:2], ""
    if open_:
        job.short = f"{_tried(row)} trial runs don't settle this one."
    elif "error" in levels:
        job.short = f"From {_tried(row)} trial runs, one setting changed at a time."
    elif s["knock"]:
        job.short = "Never tried with a knock."
    elif jumps:
        job.short = "Never tried with an error that jumps."
    elif abs(ex) > 0.5:
        job.short, more = "Never tried with the hand off in this direction.", " They had the hand off to the side only, not towards the robot or away from it."
    elif plain:
        job.short = "Passed with this value when it was tried, in one run." if any(abs(m[0] - s[at]) < 1e-9 for m in row["settings"][at]) else "Passed with the values tried on both sides of this one, one run each."
    elif abs(ey) > 0.5 and row["moved"]:
        job.short = "Passed with the hand this far off in the trial runs, one run each."
    elif not changed and abs(ey) <= 0.5:
        job.short = f"Passed with the {task.THING} in this spot when it was tried, in one run." if any(abs(x - away) < 1e-9 for x, _ in spots) else f"Passed with the {task.THING} on both sides of this spot, one run each."
    else:
        job.short = f"From {_tried(row)} trial runs, one setting changed at a time."
    if job.brain != "watch" and job.short.startswith(("Passed with this value", "Passed with the values", f"Passed with the {task.THING} ")):
        more = f" Those runs were made with {BRAINS['watch']['name']}."
    job.complain("note", "general", "task", f"For the {arm} this answer comes from {_tried(row)} runs that changed one setting at a time. Settings changed together were not tried." + more)


def _at(job, *keys):
    """The line to point at: the first of these settings the file mentions, else the task line."""
    for key in keys:
        if f"settings.{key}" in job.where:
            return f"settings.{key}"
    return "task"


def _arm(job):
    return BODIES[job.body]["name"]


_AXIS = {}


def closes_on(job, s):
    """The side of a box the fingers close on, in mm. Asked of the job's own steps, where tasks/_part.py decides it: until
    29 December 2026 every hand took a box across its narrow side; since then a hand keeps its usual grip on a box up to
    half as long again as wide, and that can be the longer side. The way the hand is turned for a box 40 by 120 mm, which
    every hand takes across its 40 mm, tells which of the two sides this box is taken across."""
    wide = s.get("size")
    deep = s.get("depth") or wide
    if wide is None or s.get("shape") or deep == wide:
        return wide
    key = (job.body, job.task, wide, deep)
    if key not in _AXIS:
        from .run import build, clean

        def axis(**shape):
            task = build(clean(dict(body=job.body, brain="watch", task=job.task, settings=dict(shift=0, **shape))))[0]
            return next(round(round(float(step.yaw) % np.pi, 2) % 3.14, 2) for step in task.steps() if step.to is not None)
        try:
            _AXIS[key] = wide if axis(size=wide, depth=deep) == axis(size=40, depth=120) else deep
        except Exception:       # a job that cannot be built says so elsewhere
            _AXIS[key] = min(wide, deep)
    return _AXIS[key]


def held(job, s):
    """What the gripper has to hold in this job: name, width mm, weight g, friction. None if nothing."""
    if job.task not in GRIPPED:
        return None
    name, size, mass, grip = GRIPPED[job.task]
    wide = s.get(size, PEG["size"])
    if not s.get("shape") and size == "size" and s.get("depth"):      # a box: the side the fingers close on
        wide = closes_on(job, s)
    elif not s.get("shape"):
        wide = min(wide, s.get("depth") or wide)
    return job.object.replace("_", " ") if job.object else name, wide, s.get(mass, PEG["mass"]), s.get(grip, 1.0)


# Jobs whose steps take a part taller than the fingers are long near its top, as far down the sides as the fingers go
# (29 December 2026; before, the hand went for the middle and the palm pushed the part over). Everything
# this check knows about tall parts in these jobs was measured before that, so for them it says only that, and no
# warning: on 20 starts each the Panda then passed the tray at every height to 220 mm and the UR5e to 180 mm.
TOP = ("tray", "stack")
TALL = "Not measured yet for tall parts."
# A scanned shape (engine/scans.py, a mesh file somebody gave) is written as the box around it. Everything here about holding,
# tipping and slipping was measured with boxes and cylinders, so for a scan the check says only that, and nothing from
# the box tables: no "will fail" and no "fine" about its grip (30 December 2026).
SCAN = "Not measured yet for scanned shapes."
SCANNED = "it is a scanned shape, and what the hand holds, tips or lets slip was measured with boxes and cylinders only"
GRIP_KINDS = ("squeeze", "weight", "tall")       # answers that come from those tables


def _finger(body):
    """How tall a thing this robot's hand reaches around, in mm: the second number in its opening."""
    row = BODIES[body]
    opening = row.get("opening") or row.get("hand", {}).get("opening")
    return opening[1] * 1000 if opening else 0


_KEPT = Path(__file__).parent / "measured_kept.json"      # boxes a little off square, held across their longer side (measure_shapes.py --collect-kept)
KEPT = json.loads(_KEPT.read_text()) if _KEPT.exists() else {}
_TALL = Path(__file__).parent / "measured_tall.json"      # parts taller than the fingers on tray and stack (measure_shapes.py --collect-tall)
TALLER = json.loads(_TALL.read_text()) if _TALL.exists() else {}


def tall_runs(job, s):
    """The measured runs nearest to a part taller than the fingers, on tray or stack: (passed, runs, words for where they
    lie), or None where none were made. Nearest: the measured width, height and weight on either side of the part's own;
    (A lone failure among eight or more is said and is no warning: on 1,129 fresh runs with older tables such parts passed about
    as often as those with none. The table was counted again on 30 December 2026, when the engine had learned to do a run again in
    which the simulator threw a box over, and to wait until everything stands still.)
    friction 0.8, and 0.3 as well for a part under 0.8 (measured at 100 g and 1 kg); the usual spot, and 60 mm to
    the part's side as well for one that stands up to 60 mm off (measured 40 mm wide, at 100 g and 1 kg). Square boxes,
    cylinders and, into the tray, boxes two to three times as deep as wide; weight in the middle, not
    knocked, with the brain that keeps looking: nothing else was run. (The deep boxes had fresh runs of their own, see the jobs README.)"""
    kinds = TALLER.get("arms", {}).get(job.body) if TALLER.get("grippers", GRIPPERS) == GRIPPERS else None
    kind = "stack" if job.task == "stack" else "round" if s.get("shape") else "tray"
    wide, high, mass, grip, moved = s["size"], s.get("height") or s["size"], s["mass"], s.get("grip"), s.get("shift", 0)
    if not kinds or kind not in kinds or job.brain != "watch" or s.get("offset") or s.get("knock") or s.get("knock_high"):
        return None
    ratio = (s.get("depth") or wide) / wide if kind == "tray" else 1
    if ratio != 1 or kind == "stack" and (s.get("depth") or wide) != wide:
        # Deeper than wide: measured into the tray, twice to three times as deep, held across the narrow side with the hand turned.
        if kind != "tray" or ratio < 1 or "long" not in kinds or closes_on(job, s) != wide:
            return None
        kind = "long"
    sheets = {}         # how many times as deep as wide -> its lines; one sheet for everything that is not long
    for row in kinds[kind]:
        sheets.setdefault(row[0] if kind == "long" else 1, {})[tuple(row[-5:-1])] = row[-1]
    lines = {k: None for sheet in sheets.values() for k in sheet}
    heights = TALLER["heights"]
    beside = lambda some, x: sorted({max((v for v in some if v <= x), default=None), min((v for v in some if v >= x), default=None)}, key=lambda v: (v is None, v))
    still = sorted({k[:2] for k in lines if not k[3]})
    widths, tops = beside(sorted({w for w, _ in still}), wide), beside(heights, high)
    if None not in tops:    # and one measured height further either way: a failure often has a pass next to it
        tops = [h for h in heights if tops[0] - 10 <= h <= tops[-1] + 10]
    grips = [None] if kind == "stack" else [0.8] if grip >= 0.8 else [0.3, 0.8] if grip >= 0.3 else [None, None]
    spots = [0] if not moved else [0, 60 if moved > 0 else -60] if abs(moved) <= 60 else [None]
    if None in widths + tops or (kind != "stack" and None in grips) or None in spots:
        return None
    seen, weights = [], set()
    for w in widths:
        for g in grips:
            for x in spots:
                # the weights this width was run with at this friction and spot; moved parts were run 40 mm wide only
                at = w if not x else 40
                deep = beside(sorted(q for q, sheet in sheets.items() if any((k[0], *k[2:]) == (at, g, x) for k in sheet)), ratio)      # the measured depths on either side
                if None in deep:
                    return None
                for sheet in (sheets[q] for q in deep):
                    near = beside(sorted(m for (w2, m, g2, x2) in sheet if (w2, g2, x2) == (at, g, x)), mass)
                    if None in near:
                        return None
                    weights |= set(near)
                    seen += [sheet[at, m, g, x][heights.index(h)] for m in near for h in tops]
    if "-" in seen:
        return None
    span = lambda some, unit: f"{min(some):g} {unit}" if min(some) == max(some) else f"{min(some):g} to {max(some):g} {unit}"
    words = f"{span(widths, 'mm')} wide, " + ("two to three times as deep, " if kind == "long" else "") + f"{span(tops, 'mm')} high, {span(weights, 'g')}"
    if kind != "stack" and len(grips) > 1:
        words += ", friction 0.3 and 0.8"
    if moved:
        words += ", in the usual spot and 60 mm to that side of it"
    return seen.count("o"), len(seen), words


def tall(job, s):
    """A part so tall that the palm meets its top before the fingers reach the middle is held near the end and can tip.
    Not in the jobs that take such a part near its top: cover() says of those that nothing is measured yet."""
    if "shape" not in s or not s.get("height") or not TASKS[job.task].GRIPS or job.task in TOP:
        return
    row = BODIES[job.body]
    opening = row.get("opening") or row.get("hand", {}).get("opening")
    high = (s["height"] - opening[1] * 1000) / 2 if opening else 0
    if high > 5:
        job.short = f"Part may tip: gripped {high:.0f} mm above its middle."
        job.complain("warning", "tall", _at(job, "height"), f"The part is {s['height']:g} mm tall, and the {_arm(job)}'s fingers reach {opening[1] * 500:.0f} mm down from its top. So the hand holds it {high:.0f} mm above the middle, and a heavy part can tip. That is too close to call.",
                     f"Make it {opening[1] * 1000:.0f} mm or shorter, make it lighter, or pick an arm with longer fingers.")


def weight_outside(job, s):
    """A weight set further off centre than the part is long. Exact, for every robot: it is the engine's own rule
    (tasks/_part.py), and the run ends at once."""
    if not s.get("offset") or "shape" not in s:
        return False
    long = max(s["size"], 0 if s["shape"] else s.get("depth") or 0)
    if abs(s["offset"]) < long / 2:
        return False
    side = "across" if s["shape"] else "long"
    job.short = f"Can't start: the weight is {abs(s['offset']):g} mm off centre, the part ends at {long / 2:g} mm."
    job.complain("error", "weight", _at(job, "offset", "size", "depth"),
                 f"The weight is set {abs(s['offset']):g} mm off centre, and the part is {long:g} mm {side}, so its edge is {long / 2:g} mm from the centre. "
                 "The weight would sit outside the part. The run ends at once.", f"Keep the weight less than {long / 2:g} mm off centre, or make the part longer.")
    job.problems[-1].refused = True
    return True


def no_fit(job, s):
    """A part no side of which goes between the open fingers, or which the closed fingers don't touch on any side. Exact,
    for every robot, with rules of its own or not: it is the engine's own test (fit() in tasks/_part.py, with the hand's
    opening from bodies.py), and the run ends before the first step. Asked of the job itself, so a job that builds its
    part another way answers for itself."""
    task = TASKS[job.task](dict(s))
    if hasattr(task, "no_fit"):
        task.spots = spots_of(job.body, job.task)
        said = task.no_fit()
        if said:
            job.short = said
            job.complain("error", "opening", _at(job, "across"), said + " The run ends before the first step.")
        return bool(said)
    if not hasattr(task, "fit"):
        return False
    row = BODIES[job.body]
    task.opening, task.hand_name = row.get("hand", row).get("opening"), row["name"]
    thing = getattr(job, "thing", None) or {}
    task.scan, task.body = thing.get("scan"), job.body      # a scanned shape is taken where the shape says (tasks/_part.py taken), so it answers from the shape
    said = task.fit()
    if said and task.scan:      # worked out from the shape alone, no run needed: so it is said before one, with who can
        from . import scans
        able = scans.can(task.scan, job.task, s.get("grip", 1.0), job.body)
        job.short = "This hand can't take it from above. " + able
        job.complain("error", "opening", "object", f"{said} The run ends before the first step.")
        job.problems[-1].asked = job.problems[-1].refused = True       # the shape itself was asked, of every hand: mend() has nothing to try on top of that
        return True
    least = task.least() if hasattr(task, "least") else 0     # jaws that stop before they meet: the gap left, in mm
    gap, narrow, wide = task.opening[0] * 1000 if task.opening else 0, min(task.width, task.depth), max(task.width, task.depth)
    where = _at(job, "size", "depth")
    if said and narrow > gap:
        job.short = f"Can't start: {narrow:g} mm, the hand opens {gap:g} mm."
        job.complain("error", "opening", where, f"{said} That is {narrow - gap:g} mm too wide. The run ends before the first step.",
                     f"Make it {gap:g} mm or narrower, or pick a robot with a wider hand.")
    elif said:
        job.short = f"Can't start: {wide:g} mm, the hand closes to {least:g} mm."
        job.complain("error", "opening", where, f"{said} That is {least - wide:g} mm too narrow. The run ends before the first step.",
                     f"Make one side {least + SLIPS:g} mm or wider, or pick a robot whose fingers close all the way.")
    elif least and wide < least + SLIPS:
        side = "diameter" if task.round else "widest side"
        job.short = f"Part may slip through: {wide:g} mm, fingers close to {least:g} mm."
        # A kind of its own: the server shows it for every robot, as it does what the engine refuses, and "barely fits" (opening) only where a robot has rules
        job.complain("warning", "narrow", where, f"The part’s {side} is {wide:g} mm, and the fingers on the {row['name']} close to {least:g} mm and no further. "
                     f"Between {least:g} and {least + SLIPS:g} mm some runs held the part and some lost it. From {least + SLIPS:g} mm on every run held it.",
                     f"Make one side {least + SLIPS:g} mm or wider.")
    if said:
        job.problems[-1].refused = True
    return bool(said)


def _closes_to(job):
    """How near this robot's jaws come to each other, in mm: the third number in its opening. 0 where they meet."""
    row = BODIES[job.body]
    opening = row.get("opening") or (row.get("hand") or {}).get("opening") or ()
    return opening[2] * 1000 if len(opening) > 2 else 0


def no_knob(job, s):
    """The bolt's knob between jaws that stop before they meet. The engine does run this one, and the gripper closes on nothing."""
    least = _closes_to(job)
    key, name = dict(bolt=("width", "knob"), crank=("diameter", "handle")).get(job.task, ("", ""))
    if not key or not least or s[key] > least + EXACT:
        return False
    row, wide = BODIES[job.body], s[key]
    says = f"The {name} is {wide:g} mm wide, and the fingers on the {row['name']} close to {least:g} mm and no further."
    fix = f"Make the {name} {least + SLIPS:g} mm or wider, or pick a robot whose fingers close all the way."
    if wide < least - EXACT:
        job.short = f"Too narrow for the hand: {wide:g} mm, fingers close to {least:g} mm."
        job.complain("error", "opening", _at(job, key), f"{says} They close on nothing. It is {least - wide:.3g} mm too narrow.", fix)
        return True
    if job.task in SOLID.get(job.body, ()) and wide == least:
        return False        # its own record is from this very knob: said there
    job.short = f"{name.capitalize()} may slip through: {wide:g} mm, fingers close to {least:g} mm."
    job.complain("warning", "narrow", _at(job, key), f"{says} This close, some runs held it and some closed on nothing.", fix)
    return True


# What the hand closes on in each job, and how wide it is there in mm: the gap between the Panda's fingers while they held it
# (30 December 2026). No setting changes it. The third entry: the hands it was tried with, by where their jaws stop. Not in here,
# because it passes all the same: the drawer's 12 mm handle (hooked). The bolt's knob and the crank's handle have a setting: no_knob.
THIN = dict(battery=("battery", 14.3, (30, 35)), rack=("plate's rim", 4, (30, 35)), table=("knife", 15.2, (30, 35)),
            key=("key", 21.9, (30,)), peg=("peg", 23.9, (30,)),
            lid=("lid's knob", 30, (35,)), plug=("plug", 31.9, (35,)), pushturn=("cap", 31.3, (35,)), scoop=("scoop's handle", 33.9, (35,)))


def no_mug(job, s):
    """The real mug is taken around its body by a hand that opens far enough, else by its rim. A hand that opens too little for the one and stops too early for
    the other can do neither."""
    if job.task != "mug" or job.brain not in LOOKS:
        return False
    row, wide, least = BODIES[job.body], 1000 * props.product("mug_ycb_025")["use"]["diameter"], _closes_to(job)
    opens = 1000 * (row.get("opening") or (row.get("hand") or {}).get("opening") or (0,))[0]
    if least < 30 or opens >= wide:       # the hands it was seen with stop at 35 mm; the others here close to a few millimetres or open far enough
        return False
    job.short = f"Can't grip this mug: it opens to {opens:.0f} mm and closes to {least:g}."
    job.complain("error", "opening", "body", f"The mug is {wide:.0f} mm wide, and the {_arm(job)} opens to {opens:.0f} mm. Its rim is only a few millimetres thick, and these fingers close to {least:g} mm and no further. They can take neither.",
                 "Pick a robot whose fingers close all the way, or open further. No setting of this job changes it.")
    return True


def too_thin(job, s):
    """The thing this job hands over is thinner than the jaws close, whatever the settings. Until 30 December the check only had
    the never-passed list for these pairs, which says that and not why. On a fresh draw every
    setting was drawn over its whole range, with the script that keeps looking and the one that never does, on the four robots
    with such jaws: 324 runs of what is left in the table, none passed."""
    name, wide, stops = THIN.get(job.task, ("", 0, ()))
    least = _closes_to(job)
    if round(least) not in stops or job.brain not in LOOKS:
        return False
    row = BODIES[job.body]
    says = f"The {name} is {wide:.0f} mm wide where the hand takes it, and the fingers on the {row['name']} close to {least:g} mm and no further. They can't hold it."
    if job.task == "pushturn" and max(s["blur"], s["shake"]) > 0:
        # With no position error the hand always lands on the thin part.
        # With one it can land where the handle is wider.
        job.short = f"May be too thin for the hand: {name} {wide:.0f} mm, fingers close to {least:g} mm."
        but = " With a position error it may land where the handle is wider."
        job.complain("warning", "opening", "body", says.replace(" They can't hold it.", but + " That is too close to call."), "Pick a robot whose fingers close all the way.")
        return True
    job.short = f"Too thin for the hand: {name} {wide:.0f} mm, fingers close to {least:g} mm."
    job.complain("error", "opening", "body", says, "Pick a robot whose fingers close all the way. No setting of this job changes it.")
    return True


def not_where_it_was(job, s):
    """What the hand takes stands somewhere else than usual (`taken`, 30 December 2026). The script that never looks goes to the
    usual spot all the same: with everything else usual, 32 pairs of robot and job that pass with it in place passed 23 of 32 at
    10 mm, 16 at 20, 2 at 30 and none of 96 at 45, 60 and 90 mm (2 January 2027). A brain that looks finds it, and a few robots don't
    get it from everywhere (moved_part.json)."""
    away = abs(s.get("taken") or 0)
    if away < 5 or not TASKS[job.task].TAKES:
        return False
    thing = _called(job, TASKS[job.task].TAKES[0])
    if job.brain == "routine":
        sure = away >= 45
        job.short = f"Hand lands {away:g} mm beside the {thing}: this brain never looks." if sure else f"This brain never looks, and the {thing} is {away:g} mm away."
        job.complain("error" if sure else "warning", "blind", _at(job, "taken"), f"This brain never looks, and the {thing} stands {away:g} mm from its usual spot, so the hand closes {away:g} mm beside it. "
                     + ("In runs with other robots and jobs none of 96 got it from 45 mm or more." if sure else "In runs with other robots and jobs 23 of 32 still got it at 10 mm, 16 at 20 mm and 2 at 30 mm. That is too close to call."),
                     f"Put it back in its usual spot, or use {_brain('watch')}.")
        return sure
    where = MOVED_PART["misses"].get(job.task, {}).get(job.body)
    if where and job.brain in LOOKS and (s["taken"] < 0) == (where["side"] == "right") and away >= where["from"]:
        job.short = f"This robot may miss the {thing} there."
        job.complain("warning", "edge", _at(job, "taken"), f"The {thing} stands {away:g} mm to the {where['side']} of its usual spot. With it {where['from']} mm or more to that side the {_arm(job)} failed {where['failed']} of {where['of']} runs. That is too close to call.",
                     "Put it nearer to its usual spot, or pick another robot.")
    return False


# A box nearly as long as the tray, which is 162 mm wide inside: failed and run, 300 g and three starts for the low ones (30 and
# 60 mm high, 25 to 65 mm wide), 80 to 220 mm high for the tall ones (65 mm wide). 2 January 2027, live tracking.
# Up to 150 mm long all 270 low ones passed. A tall box that only still swayed is not counted as failed.
TRAY_INSIDE = 162
ROOM = dict(gen3={155: (9, 18), 160: (18, 18), "tall": (119, 120)}, iiwa={155: (0, 18), 160: (0, 18), "tall": (66, 120)}, ur5e={155: (0, 18), 160: (0, 18), "tall": (41, 120)},
            xarm7={155: (0, 18), 160: (0, 18), "tall": (32, 120)}, panda={155: (0, 18), 160: (0, 18), "tall": (0, 120)})


def no_room(job, s):
    """The box fits the hand and barely fits the tray. Whether it drops in or leans on the edge is then a matter of a millimetre."""
    long = max(s.get("size") or 0, s.get("depth") or 0)
    if job.task != "tray" or s.get("shape") or long <= 150 or getattr(job, "thing", None) and job.thing.get("scan") or job.body not in ROOM or GRIPPERS != 3:       # the hands its runs were made with
        return False
    tall = (s.get("height") or s["size"]) >= 80
    at = "tall" if tall else 155 if long <= 155 else 160
    failed, of = ROOM[job.body][at]
    if not failed:
        return False
    room = (TRAY_INSIDE - long) / 2
    job.short = f"Barely fits the tray: {long:g} mm long, {TRAY_INSIDE} mm inside."
    job.complain("warning", "room", _at(job, "depth" if (s.get("depth") or 0) >= s["size"] else "size"), f"The box is {long:g} mm long and the tray {TRAY_INSIDE} mm wide inside, so there is {room:g} mm of room at each end. In runs with {'tall ' if tall else ''}boxes "
                 f"{'160' if at == 'tall' else at} mm long the {_arm(job)} left {failed} of {of} leaning on the edge or beside it." + ("" if tall else " Up to 150 mm long all went in.") + " That is too close to call.", "Make it 150 mm long or shorter.")
    job.problems[-1].asked = True       # the one thing that helps is said; "make it a cylinder" is no advice
    return True


def past_edge(job, s):
    """A pair that passes the usual job 20 times of 20 and stops passing not far from it. None of the robots here has such a limit."""
    if job.brain != "watch" or GRIPPERS != 3:       # the hands these runs were made with. Other hands: run both again, then raise it
        return False
    return False


EXACT = 0.2     # how near the jaws' stop a knob is too close to call, in mm


# How far above the closed gap a part still slips out, in mm.
SLIPS = 1


def cover(job, s):
    """For a part of another shape than the job's usual one: what nothing measured answers for, in words, or "" if the
    cube rules and the shape tables (measure_shapes.py) can speak for it. Sets the squeeze table and the doubt to use."""
    T = SHAPES
    finger, height = _finger(job.body), s.get("height") or s["size"]
    if job.task in TOP and finger and height > finger:
        job.taller = True
        return (f"this part is {height:g} mm tall and the {_arm(job)}'s fingers are {finger:g} mm long, so it is taken near its top, "
                "and that way of holding has not been measured yet")
    if job.task not in ("tray", "stack") or job.body not in T.get("round", {}) or T.get("grippers") != GRIPPERS:
        return "no other shape has been measured for this job and arm yet"
    round_, wide, off = bool(s["shape"]), s["size"], s["offset"]
    deep = wide if round_ else s["depth"] or wide
    across = not round_ and closes_on(job, s) > min(wide, deep)
    kept = KEPT.get("arms", {}).get(job.body) if KEPT.get("grippers") == GRIPPERS else None
    if across and not (kept and job.task == "tray" and not off and KEPT["narrow"][0] <= min(wide, deep) <= KEPT["narrow"][1]):
        # Every long box behind the other tables was taken across its narrow side (measure_shapes, before 29 December 2026).
        # Held across the longer side: boxes 25 to 65 mm on their narrow side, weight in the middle, into the tray (part "kept").
        return (f"the hand keeps its usual grip on a box up to half as long again as wide, so it closes on this one's {closes_on(job, s):g} mm side, "
                + ("and held that way only boxes 25 to 65 mm on their narrow side, with the weight in the middle, were measured, into the tray" if kept
                   else "and every box measured on this arm was held across its narrow side"))
    high, narrow = s["height"] or wide, min(wide, deep)
    if round_ and job.task == "stack":
        return "a cylinder on the stack rolled off at some weights and stayed at others when measured, on every arm"
    if round_ and off:
        return "a cylinder with its weight off centre rolls when it is let go"
    if abs(off) > 0.95 * max(wide, deep) / 2:
        # measure_shapes, offset and lever: to 19 mm of 20 on the cube and 50 of 60 on the long box. Nearer the edge three
        # of three parts tipped over when a fix that put the weight just inside was run.
        return f"a weight was tried up to 95% of the way to the edge, and this is {abs(off):g} mm of {max(wide, deep) / 2:g}"
    if job.task == "stack" and abs(off) > 15:
        # measure_shapes, part stacked: up to 15 mm off centre every arm stacked it at every weight to 1000 g; at 20 mm one did not
        return f"on the stack a weight up to 15 mm off centre worked for every arm at every weight, and this is {abs(off):g} mm"
    if narrow < 6:
        return f"nothing thinner than 6 mm was weighed, and this is {narrow:g} mm"
    if job.task == "stack" and max(wide, deep) > 100:
        return f"boxes up to 100 mm long stacked on every arm at every weight, and this is {max(wide, deep):g} mm"
    low, top = T["low"][job.body][job.task], min(T["high"][job.body][job.task], 80)
    if high != wide or deep != wide:
        if not max(low, 15) <= high <= top:
            return f"heights from 15 to {top:g} mm worked for this arm when measured, and this part is {high:g} mm high"
        if high < 40 and narrow > 45:
            return f"a part this low was only tried 45 mm wide or less, or 80 mm, and this is {narrow:g} mm"
    lo, hi = 1.0, 1.0
    if round_:
        job.table = T["round"][job.body]
    else:
        job.table = sorted(T["thin"][job.body] + MEASURED["squeeze"][job.body])
        if across:      # against a cube as wide as the side the fingers close on (held() gives that side)
            lo, hi = lo * min(1, kept["ratio"][0]), hi * max(1, kept["ratio"][1])
        elif deep != wide:
            lo, hi = lo * min(1, T["long"][job.body][0]), hi * max(1, T["long"][job.body][1])
    if off:
        lo, hi = lo * min(1, T["offset"][job.body][0]), hi * max(1, T["offset"][job.body][1])
    job.hold = (lo, hi)
    return ""


def odd_shape(task, s):
    """Is the part another shape than the one this job's rules and tables were measured with, which is the job's own
    usual part (a cube for tray, stack and sort; the push job's slab and the table job's can as they come)?
    Only jobs whose part has a shape setting can say yes: the peg's and the nail's `depth` is how far they go in."""
    usual = {f[0]: f[2] for f in fields(task)}
    if "shape" not in usual:
        return False
    same = lambda k: s.get(k, usual[k]) == usual[k] or (k in ("depth", "height") and not usual[k] and s.get(k) == s.get("size"))
    return not all(same(k) for k in ("shape", "depth", "height", "offset") if k in usual)


def _between(table, x):
    xs, ys = zip(*sorted(table))
    return float(np.interp(x, xs, ys))


def _at_force(body, size, force):
    """What this gripper presses with at a force other than its usual one, from the holds measured at four forces
    (measured_force.json): the weakest and the strongest of the measured neighbours, in force and in block width.
    The strongest is None where a neighbour kept the heaviest block tried, so no limit is known. None if this
    gripper was not measured at other forces, or with other gripper settings than today's."""
    rows = FORCE.get("squeeze_at", {}).get(body) if FORCE.get("grippers") == GRIPPERS else None
    if not rows:
        return None
    grid = {(f, s): (n, top) for f, s, n, top in rows} | {(grip_force(body)["now"], s): (n, False) for s, n in MEASURED["squeeze"][body]}
    forces = sorted({f for f, _ in grid})
    beside = lambda some, x: {max((v for v in some if v <= x), default=some[0]), min((v for v in some if v >= x), default=some[-1])}
    near = [grid[f, s] for f in beside(forces, force) for s in beside(sorted(s for g, s in grid if g == f), size)]
    return min(n for n, _ in near), None if any(top for _, top in near) else max(n for n, _ in near), sorted(beside(forces, force))


def _beside(table, x):
    """The measured values either side of x, as (lower, higher). Between two measured widths the squeeze is not on a
    straight line (a 30 mm block was held with nearly what a 40 mm one gets, not halfway down to the 20 mm figure),
    so nothing is promised there beyond the weaker neighbour, and nothing ruled out below the stronger one."""
    rows = sorted(table)
    left = max((r for r in rows if r[0] <= x), default=rows[0])
    right = min((r for r in rows if r[0] >= x), default=rows[-1])
    return min(left[1], right[1]), max(left[1], right[1])


def opening(job, s):
    thing = held(job, s)
    if not thing:
        return
    name, size, _, _ = thing
    widest = MEASURED["opening"][job.body]
    if widest - 2 <= size <= widest + 2:      # the widest it closed around was found to the nearest few mm
        job.short = f"Barely fits: {size:g} mm, gripper takes about {widest:g} mm."
        job.complain("warning", "opening", _at(job, "size"), f"The {name} is {size:g} mm wide and the {_arm(job)}'s gripper gets around about {widest:g} mm at most. That is too close to call.")
    elif size > widest:
        job.short = f"Too wide: {size:g} mm, gripper takes {widest:g} mm."
        job.complain("error", "opening", _at(job, "size"), f"The {name} is {size:g} mm wide. The {_arm(job)}'s gripper gets around nothing wider than {widest:g} mm: {size - widest:g} mm too wide.",
                     f"Make it {widest:g} mm or narrower, or pick an arm with a wider gripper.")


def squeeze(job, s):
    thing = held(job, s)
    if not thing:
        return
    name, size, mass, mu = thing
    need = mass / 1000 * G / (2 * mu)
    if not MEASURED["squeeze"][job.body]:
        # This hand kept the heaviest block tried at the lowest friction tried: no limit was found.
        most = HELD / 1000 * G / (2 * 0.1)
        if need > most and not any(p.kind == "opening" for p in job.problems):
            job.short = f"Grip not measured that far: needs {need:.0f} N."
            job.complain("warning", "squeeze", _at(job, "mass", "grip", "size"),
                         f"The {name} weighs {mass:g} g and its friction is {mu:g}, so each finger must press with {need:.0f} N. The simulated {_arm(job)} "
                         f"kept every block it was tried with, up to {HELD:g} g at a friction of 0.1 ({most:.0f} N). Beyond that it has not been measured. That is too close to call.")
        return
    # A part of another shape brings its own table (cylinders, boxes thinner than 20 mm) and a doubt either way
    # (a long box, a weight off centre): cover() sets both.
    table, (lo, hi) = getattr(job, "table", None) or MEASURED["squeeze"][job.body], getattr(job, "hold", (1.0, 1.0))
    shaped = table is not MEASURED["squeeze"][job.body] or (lo, hi) != (1.0, 1.0)
    have = _between(table, size) * (lo + hi) / 2
    # The grip force as set (job file: `force:`). The squeeze was measured at the usual force and is taken in proportion
    # for another one. Until the holds at other forces are measured, that proportion gets 15% of doubt either way.
    grip, set_to = grip_force(job.body), getattr(job, "force", None)
    doubt = 0.15 if set_to else 0
    weak, strong = _beside(table, size)
    weak, strong = weak * lo, strong * hi
    measured_at = None
    if set_to and not shaped and (found := _at_force(job.body, size, set_to)):
        # measured: no proportion and no extra doubt. Where a neighbour kept the heaviest block, no "will fail" is possible
        (weak, top, measured_at), doubt = found, 0
        strong = top if top is not None else float("inf")
        have = weak if top is None else (weak + top) / 2
    elif set_to:
        have, weak, strong = (v * set_to / grip["now"] for v in (have, weak, strong))
    sizes = [row[0] for row in table]
    if (mass > HELD or (size > max(sizes) and need > 0.5 * have)) and not any(p.kind == "opening" for p in job.problems):
        # The grip was measured with blocks up to 4 kg and 65 mm wide. Beyond that it is only a guess,
        # which matters once the grip is asked for a good part of what it has.
        what = f"heavier than {HELD:g} g" if mass > HELD else f"outside {min(sizes):g} to {max(sizes):g} mm wide"
        job.short = f"Grip not measured for blocks {what}."
        job.complain("warning", "squeeze", _at(job, "mass" if mass > HELD else "size", "mass", "size"),
                     f"The {name} is {mass:g} g and {size:g} mm wide. How well the {_arm(job)} holds things {what} has not been measured yet. That is too close to call.")
    slack = MEASURED["squeeze_slack"]
    if need <= weak * (1 - slack) * (1 - doubt):
        _room(job, "grip", f"Each finger must press with {need:.{0 if need >= 10 else 1}f} N to hold the {name}. The gripper presses with {'about ' if strong - weak < 1.5 else 'at least '}{(have if strong - weak < 1.5 else weak):.0f} N.",
              needs=round(need, 1), has=round(have if strong - weak < 1.5 else weak, 1), unit="N")
        heavy, slick = job.sourced.get("mass", {}).get("high", mass), job.sourced.get("grip", {}).get("low", mu)
        worst = heavy / 1000 * G / (2 * slick)
        if worst > weak * (1 - slack):
            job.short = f"May slip: could need {worst:.0f} N, has {have:.0f} N."
            job.complain("warning", "squeeze", "object", f"The {name} is fine at the numbers we have for it, but they are not certain. If it weighs {heavy:g} g and its friction is {slick:g}, each finger must press with {worst:.0f} N, "
                         f"and the {_arm(job)}'s gripper presses with about {have:.0f} N on something {size:g} mm wide.", "Measure its friction against the fingertip, or pick an arm with a stronger grip.")
        return
    most, least = have * 2 * mu / G * 1000, mass / 1000 * G / (2 * have)
    about = f"about {have:.0f} N" if strong - weak < 1.5 else f"at least {weak:.0f} N" if strong == float("inf") else f"between {weak:.0f} and {strong:.0f} N"
    text = (f"The {name} weighs {mass:g} g and its friction is {mu:g}, so each finger must press with {need:.0f} N to keep hold of it. "
            f"The {_arm(job)}'s gripper presses with {about} on something {size:g} mm wide" + ("" if strong - weak < 1.5 or measured_at else f", going by blocks {' and '.join(f'{w:g}' for w in sizes if abs(w - size) == min(abs(x - size) for x in sizes if (x <= size) == (w <= size)))} mm wide"))
    if grip:        # where the gripper's force comes from, and whether it can be turned up
        text += (f" (grip force set to {set_to:g} N instead of the usual {grip['now']:g}; holds were measured at {' and '.join(f'{f:g}' for f in measured_at)} N; {grip['source']})" if measured_at else
                 f" (grip force set to {set_to:g} N instead of the usual {grip['now']:g}, worked out in proportion and not measured at this setting yet; {grip['source']})" if set_to else
                 f" (grip force {grip['now']:g} N; {grip['source']})")
    fix = (f"Make it {most * (1 - slack):.0f} g or lighter, or raise its friction to {least / (1 - slack):.2f} or more. "
           f"That keeps {slack:.0%} in hand: the heaviest it held when measured was about {most:.0f} g at this friction.")
    # Some hands pressed harder on heavier blocks than on the slippery ones the figure comes from (measure.py, squeeze_up).
    has = f"{have:.0f}" if strong - weak < 1.5 else f"at least {weak:.0f}" if strong == float("inf") else f"{weak:.0f} to {strong:.0f}"
    if need > strong * max(MEASURED.get("squeeze_up", {}).get(job.body, 1), UP_SEEN.get(job.body, 1)) * (1 + slack) * (1 + doubt):
        job.short = f"Grip too weak: needs {need:.0f} N, has {has} N."       # the same number as in the text (once it was 44 here and 43 there)
        lacks = round(need) - round(have) if strong - weak < 1.5 else round(need) - round(strong)
        job.complain("error", "squeeze", _at(job, "mass", "grip", "size"), f"{text}: {'' if strong - weak < 1.5 else 'at least '}{lacks} N short.", fix)
    else:
        job.short = f"Grip may be too weak: needs {need:.0f} N, has {has} N."
        job.complain("warning", "squeeze", _at(job, "mass", "grip", "size"), f"{text}. That is too close to call.", fix)


def _too_much(need, most):
    """A force and how far it is over what's allowed, with enough decimals that the second is never "0 N": 7 and 2, 6.3 and 0.3, 5.04 and 0.04."""
    places = next((n for n in range(3) if round(need - most, n) and (n or need - most >= 1)), 3)
    return f"{need:.{places}f}", f"{need - most:.{places}f}"


def press_itself(job, s):
    """What the button alone says, whatever the arm: further than its stop, or a spring that needs more force than the job allows."""
    if job.task != "button":
        return False
    travel, spring, most, stop = s["travel"], s["spring"], s["most"], 1000 * props.product(button.PRODUCT)["use"]["max_travel"]
    need = spring * travel
    if travel > stop:
        job.short = f"The button goes in {stop:.3g} mm at most; the job asks for {travel:g} mm."
        job.complain("error", "press", _at(job, "travel"), f"This button has a stop at {stop:.3g} mm. The job asks for {travel:g} mm: {travel - stop:.2g} mm more than it can go.", f"Ask for {stop:.3g} mm or less.")
    elif need > most:
        takes, over = _too_much(need, most)
        job.short = f"Pressing takes {takes} N; the job allows {most:g} N."
        job.complain("error", "press", _at(job, "most", "spring", "travel"),
                     f"Holding the button in {travel:g} mm against a {spring:g} N/mm spring takes {takes} N. The job allows {most:g} N: {over} N too much.",
                     f"Allow {np.ceil(need * 1.1):.0f} N or more, soften the spring to {most / travel / 1.1:.1f} N/mm or less, or ask for {most / spring / 1.1:.1f} mm or less.")
    return travel > stop or need > most


PRESSED = json.loads((Path(__file__).parent / "measured_press.json").read_text())


def _between_measured(values, x):
    """The two measured values around x and how far x lies towards the second: (i, j, w)."""
    j = next((k for k, v in enumerate(values) if v >= x - 1e-9), len(values) - 1)
    i = j if j == 0 or abs(values[j] - x) < 1e-9 else j - 1
    return i, j, 0.0 if i == j else (x - values[i]) / (values[j] - values[i])


LANDING = json.loads((Path(__file__).parent / "measured_landing.json").read_text())


def _lands(row, x, y):
    """How far off the hand may come down in the direction of (x, y): the last pass and the first failure there, in mm, between the two nearest of the directions that were run.
    Third: does it pass again further out? With some hands another part then gets to the button."""
    i, f = divmod(np.degrees(np.arctan2(y, x)) % 360 / (360 / len(row)), 1)
    a, b = row[int(i) % len(row)], row[(int(i) + 1) % len(row)]
    return (1 - f) * a[0] + f * b[0], (1 - f) * a[1] + f * b[1], len(a) > 2 or len(b) > 2


def landed(job, s):
    """Where the hand comes down beside a real button, and whether it still presses it: from runs with this robot, direction by direction (measured_landing.json).
    A knock counts from when the hand goes down until the press is done. Only for the job as it comes otherwise. True if it had something to say.
    Tried on 1,021 fresh runs (1 January 2027): of 501 called fine 498 passed, of 275 called a failure 1, of 239 too close to call 120."""
    row, usual = LANDING["arms"].get(job.task, {}).get(job.body), {f[0]: f[2] for f in fields(job.task)}
    if (not row or job.brain not in LOOKS or LANDING["grippers"] != GRIPPERS or job.sim != "mujoco" or job.force or getattr(job, "believed", None)
            or any(v != usual[k] for k, v in s.items() if k in usual and k not in ("shift", "knock", "knock_at", "blur", "shake"))):
        return False
    told, shake = beliefs(job, s)
    x, y = told[TASKS[job.task].MOVES]
    thing = TASKS[job.task].THING
    spare = 1.5
    if s["knock"]:
        window = LANDING["knock"].get(job.body) if job.task == "button" else None
        if job.brain == "watch":
            if not window or s["blur"] or s["shake"]:
                return False
            early, late = s["knock_at"] < window[0] - 0.15, s["knock_at"] > window[1] + 0.25
            if early or late:
                job.short = f"{PASSED} with knocks like this one: it comes {'before the hand goes down' if early else 'after the press'}."
                job.complain("note", "unknown", _at(job, "knock", "knock_at"), f"A knock at {s['knock_at']:g} s comes " + ("before the hand goes down, and this brain follows the button" if early else "when the press is done")
                             + f". With the {_arm(job)} knocks count from about {window[0]:.1f} to {window[1]:.1f} s. That is from runs, not from a rule.")
                return True
            x, y = 0.0, -s["knock"]
            sure = window[0] + 0.9 <= s["knock_at"] <= window[1] - 0.15
            spare = max(spare, 0.25 * _lands(row, x, y)[0] if job.body in ("g1", "so101") else 0)      # these two lost the button from three quarters of the way on
        elif s["knock_at"] > (window[0] if window else 1.0):      # with the other two scripts only knocks before the press were looked at
            return False
        else:
            sure = True
    else:
        sure = True
    off = float(np.hypot(x, y))
    if off < 0.5 and not shake:
        return False
    good, bad, again = _lands(row, x, y)
    what = ("knock", "knock_at") if s["knock"] and job.brain == "watch" else ("shift", "knock") if job.brain == "routine" else ("blur", "shake", "knock")
    said = f"Knocked {off:.0f} mm as it presses" if what[0] == "knock" else f"Hand lands {off:.0f} mm off" + (f", give or take {shake:g}" if shake else "")
    jumps = f", and the error jumps by about {shake:g} mm from look to look" if shake else ""
    # An error that jumps blurs the limit: with its middle past it 1 of 90 runs passed, with room for one jump and a quarter 126 of 130.
    if off + 1.25 * shake <= good - spare:
        job.short = f"{PASSED} with errors like this one: {off:.0f} mm off, up to {good:.0f} mm works."
        job.complain("note", "unknown", _at(job, *what), f"The {_arm(job)} still presses the {thing.split()[0]} with its hand up to {good:.0f} mm beside it in this direction. Here it is {off:.0f} mm{jumps}. That is from runs, not from a rule.")
        return True
    # Always "blind": measured for this robot, so the page shows it for every one. It keeps "aim" back for robots without grip rules.
    level = "error" if sure and not again and off >= bad + 1 + 0.25 * shake else "warning"
    job.short = f"{said}; at most {good:.0f} mm."
    job.complain(level, "blind", _at(job, *what), f"In this direction the {_arm(job)} still presses the {thing.split()[0]} with its hand up to {good:.0f} mm beside it, and no longer at {bad:.0f} mm. Here it is {off:.0f} mm{jumps}"
                 + ("." if level == "error" else ". That is too close to call."), _hint(job, what, good - spare) if what != ("blur", "shake", "knock") else
                 "Take the position error out." if (safe := min(r[0] for r in row) - 1.5) < 1 else f"Bring the position error down to {safe:.0f} mm or less, which works in every direction.")
    return True


def pressed(job, s):
    """The real button, from runs with this robot: how far it gets it in and how hard it presses, at seven springs, six depths and three places (measured_press.json).
    The runs go by the depth the hand AIMS at (tasks/button.py, aim), so jobs that aim at the same place share them. Between them the depth held is worked out,
    place by place; it changes evenly. The force jumps where the hand meets the stop, so there the gentlest and the hardest of the runs around the job count.
    Only where those runs speak: a brain that looks, no camera error, no knock, the usual grip force, at most 60 mm aside. True if it had something to say."""
    rows, usual = PRESSED["arms"].get(job.body), {f[0]: f[2] for f in fields(job.task)}
    if (job.task != "button" or not rows or PRESSED["grippers"] != GRIPPERS or PRESSED["product"] != button.PRODUCT or PRESSED["aim"] != [button.RESERVE, button.PAST] or job.brain not in ("watch", "glance")
            or job.sim != "mujoco" or job.force or getattr(job, "believed", None) or abs(s["shift"]) > 60 or any(v != usual[k] for k, v in s.items() if k in usual and k not in ("shift", "spring", "travel", "most", "look"))):
        return False
    if (count := _count_of(job)) and (count[0] or not _case(job)):       # as it comes it was counted from 20 starts: that says more. Where a harder case passed none, the reason comes first and the count behind it
        return False
    travel, spring, most = s["travel"], s["spring"], s["most"]
    if not any(d for row in rows["depth"] for places in row for d in places):
        runs = sum(len(places) for row in rows["depth"] for places in row)
        job.short = f"Never pressed it in {runs} runs."
        job.complain("error", "press", "body", f"The {_arm(job)} has not moved this button in any of {runs} runs, with springs from {PRESSED['springs'][0]:g} to {PRESSED['springs'][-1]:g} N/mm and every depth.", _who_can(job))
        return True
    i, j, v = _between_measured(PRESSED["springs"], spring)
    k, l, w = _between_measured(PRESSED["aims"], 1000 * button.aim(travel))
    D, F = rows["depth"], rows["force"]
    depth = [(1 - v) * ((1 - w) * D[i][k][p] + w * D[i][l][p]) + v * ((1 - w) * D[j][k][p] + w * D[j][l][p]) for p in range(len(D[i][k]))]
    force = [f for a in {i, j} for b in {k, l} for f in F[a][b]]
    low, high, runs = min(depth), max(depth), len(force)
    gentle, hard = max(min(force), spring * low), max(force)
    if travel > low - 0.05:
        level = "error" if travel > high + 0.1 else "warning"
        job.short = f"Goes in {low:.1f} mm, just what the job asks for." if f"{low:.1f}" == f"{travel:.1f}" else f"{'Goes in' if level == 'error' else 'May go in only'} {low:.1f} mm; the job asks for {travel:g}."
        job.complain(level, "press", _at(job, "travel", "spring"), f"The {_arm(job)} gives way as it pushes. Against a spring of {spring:g} N/mm it holds the button about {low:.1f} mm in, worked out from {runs} runs. The job asks for {travel:g} mm"
                     + (f": {travel - high:.1f} mm more." if level == "error" else ". That is too close to call."), "Soften the spring, or pick a stiffer arm.")
    if most < 1.15 * hard:
        level = "error" if most < 0.8 * gentle else "warning"
        span = f"{hard:.0f}" if round(gentle) == round(hard) else f"{gentle:.0f} to {hard:.0f}"
        job.short = f"{'Presses' if level == 'error' else 'May press'} with {span} N; the job allows {most:g}."
        job.complain(level, "press", _at(job, "most", "spring", "travel"), f"To hold the button {travel:g} mm in against a spring of {spring:g} N/mm, the {_arm(job)} pressed with {span} N at its hardest, in {runs} runs. The job allows {most:g} N"
                     + ("." if level == "error" else ". That is too close to call."), f"Allow {int(np.ceil(1.2 * hard))} N or more." if 1.2 * hard <= 60 else "Ask for less depth, or pick another robot.")
    if not any(p.level != "note" and p.kind == "press" for p in job.problems):
        job.short = f"{PASSED} with settings like these: goes in {low:.1f} mm, presses with up to {hard:.0f} N."
        job.complain("note", "unknown", "task", f"With a spring of {spring:g} N/mm the {_arm(job)} holds the button about {low:.1f} mm in and presses with up to {hard:.0f} N, worked out from {runs} runs. The job asks for {travel:g} mm and allows {most:g} N, so nothing measured speaks against it.")
    return True


def press(job, s):
    """The button is a product with a stop of its own. The arm is told to go a little further in than asked, and at most a little past that stop
    (tasks/button.py, aim), and pushes with what it has for each mm it is held short of that. So how far it gets and how hard it pushes hang on the spring,
    the stop, the arm and the depth asked for. The stop and the aim are read from the job: a truer one needs no new rule, only new runs."""
    if job.task != "button" or press_itself(job, s):
        return
    travel, spring, most = s["travel"], s["spring"], s["most"]
    stop, aimed = 1000 * props.product(button.PRODUCT)["use"]["max_travel"], 1000 * button.aim(travel)
    give = MEASURED["press"][job.body]          # N for each mm the arm is held short of where it is told to go
    gets = min(stop, aimed * give / (give + spring))
    slack = MEASURED["press_slack"] + (0.03 * s["shake"] if job.brain == "watch" else 0)     # a jumpy camera makes the hand wander as it holds
    if gets < travel + slack and gets < stop:
        level = "error" if gets < travel - 1.5 * slack else "warning"
        easy = give * (aimed - travel) / travel
        tail = f"{travel - gets:.1f} mm short of the {travel:g} mm asked for." if level == "error" else f"right at the {travel:g} mm asked for. That is too close to call."
        job.short = f"Arm too weak: presses in {gets:.1f} of {travel:g} mm." if level == "error" else f"Arm may be too weak: presses in {gets:.1f} of {travel:g} mm."
        return job.complain(level, "press", _at(job, "spring", "travel"),
                            f"The {_arm(job)} gives way as it pushes. Against a {spring:g} N/mm spring it gets the button in about {gets:.1f} mm, {tail}",
                            f"Soften the spring to {max(0.2, easy * 0.85):.1f} N/mm or less, or pick a stiffer arm.")
    peak = give * (aimed - gets) * MEASURED["press_peak"][job.body]
    if peak > most * 0.92:
        level = "error" if peak > most * 1.08 else "warning"
        pushes, over = _too_much(peak, most) if level == "error" else (f"{peak:.0f}", "")
        job.short = f"Presses with about {pushes} N; the job allows {most:g} N."
        job.complain(level, "press", _at(job, "most", "spring", "travel"),
                     f"Pressing the button in {gets:.1f} mm, the {_arm(job)} pushes with about {pushes} N at its hardest. The job allows {most:g} N" + (f": {over} N too much." if level == "error" else ". That is too close to call."),
                     f"Allow {np.ceil(peak * 1.1):.0f} N or more.")


RUNNERS = 150       # mm, where the drawer's runners stop (tasks/drawer.py)


def drawer_limits(job, s):
    """The drawer's own limit, whatever robot pulls: a kind of its own, which the page shows for every robot (G1 asked for
    150 mm failed 5 of 5 on 29 December while the page hid "Runners stop at 150 mm")."""
    over = s["open"] - RUNNERS
    if over < -1:
        return
    job.short = f"Drawer opens {RUNNERS} mm at most; the job asks for {s['open']:g}."
    gap = f"{over:g} mm too far." if over > 0 else f"leaving {abs(over):g} mm to spare. The drawer can settle just shy of the stop."
    job.complain("error" if over > 0 else "warning", "runners", _at(job, "open"), f"The runners stop at {RUNNERS} mm. The job asks for {s['open']:g} mm, {gap}")


def pull(job, s):
    if job.task != "drawer" or job.brain not in LOOKS or s["open"] >= RUNNERS:
        return
    live = job.brain == "watch"
    # At 120 mm, [empty drag, load, settled opening, passed]. Only watch follows the drawer front.
    how = "watch" if live else "routine"
    drag, load, goal = s["drag"], s["load"], s["open"]
    tables = {120: MEASURED["pull"][job.body][how]}
    # The same at other openings, where measured: [opening asked for, drag, load, settled opening, passed]
    for asked, *row in MEASURED.get("pull_at", {}).get(job.body, {}).get(how, []):
        tables.setdefault(asked, []).append(row)
    away = s["shift"] + s["knock"]
    off, shake = beliefs(job, s)
    x, y = off["handle"]
    # A pull tried at this exact spot takes precedence over the centre estimate.
    if not (s["knock"] or x or y or shake):
        exact = next((r for r in MEASURED["far"][job.body] if live and r[:4] == [away, goal, drag, load]), None)
        if exact is None and not away:
            exact = next((r for r in tables.get(goal, []) if r[:2] == [drag, load]), None)
        if exact:
            if not exact[-1]:
                opened = exact[-2]
                job.short = f"Drawer ends {opened:g} mm open; the job asks for {goal:g}."
                job.complain("error", "pull", _at(job, "drag", "load", "open"),
                             f"In simulation at these settings the {_arm(job)} failed. The drawer stayed open "
                             f"{opened:g} mm after release. The job needs {goal:g} mm with the hand clear.")
            return
    # Interpolate the opening after release, including any coasting. A shorter pull
    # can finish in time where a long one failed, even with the same drag: so by how
    # much it clears each opening tried, and between those openings for this one.
    def settled(rows):
        at = lambda weight: _between([(d, opened) for d, l, opened, ok in rows if l == weight], drag)
        return _between([(l, at(l)) for l in {l for d, l, opened, ok in rows}], load)
    margin = _between([(asked, settled(rows) - asked) for asked, rows in tables.items()], goal)
    near = min(tables, key=lambda asked: abs(asked - goal))
    opened = settled(tables[near])
    # Watch sees the front and the casing separately. If their errors make
    # the opening look larger, the robot can stop extending its pull early.
    bias = max(0, off["drawer"][0] - off["slider"][0]) if live else 0
    # A brain that does not follow the drawer pulls a fixed distance from where it believes the handle is, so an
    # error along the pull shifts the opening by as much. Over which errors that held was measured (pull_side).
    straight = MEASURED.get("pull_side", {}).get(job.body)
    shifted = bool(not live and x and straight and straight[0] <= x <= straight[1])
    if shifted:
        margin -= x
    slack = MEASURED["pull_slack"] + (0 if shifted else abs(x)) + 2 * shake + bias
    if not live or goal > 120 or abs(away) > 60:
        slack += 1.5
    if margin > slack:
        return
    # Changing aim, trying again, or a shorter trip can all rescue a marginal pull.
    # With the pull tried at several openings the shortfall was predicted within 2 mm on practice runs; with one, less well.
    # An error across the handle that still leaves the fingers well on it did not change the pull, nor did a drawer
    # standing up to 60 mm aside by more than a few mm: then only a clear shortfall counts.
    span = MEASURED["aim"]["drawer"][job.body]["span"]
    on = span and abs(y) < min(16, abs(span[1 if y > 0 else 0]) - 2) - 2
    several = len(tables) > 1
    limit = -8 if not several or away or y else -4
    certain = (margin < limit and min(tables) - 10 <= goal <= max(140, *tables) and not shake and (not x or shifted)
               and (several and on and abs(away) <= 60 if (y or away) else True))
    job.short = f"Drawer ends about {opened:.0f} mm open; the job asks for {goal:g}."
    how = "watching the drawer front" if live else "using a fixed pull"
    text = (f"With this drag and load, the simulated {_arm(job)} {how} would leave the drawer "
            f"about {opened:.1f} mm open when asked for {near:g} mm." + ("" if near == goal else f" This job asks for {goal:g} mm."))
    if shifted:
        text += f" This brain also starts its pull {abs(x):.1f} mm {'short of' if x > 0 else 'beyond'} where the handle is, so the drawer ends about {goal + margin:.1f} mm open."
    if bias > 0.5:
        text += f" The position it is told also puts the drawer {bias:.1f} mm further open than it is."
    text += " The arm falls short." if certain else " That is too close to call."
    job.complain("error" if certain else "warning", "pull", _at(job, "drag", "load"), text)


def far(job, s):
    if job.task != "drawer" or s["open"] >= RUNNERS or any(p.kind == "reach" for p in job.problems):
        return
    # Signed position matters. Compare only the long pulls with the usual load.
    away = s["shift"] + s["knock"]
    rows = MEASURED["far"][job.body]
    best = {}
    for spot, goal, drag, load, opened, passed in rows:
        if goal >= 140:
            best[spot] = max(best.get(spot, 0), opened)
    most = _between(best.items(), away)
    if most >= RUNNERS or s["open"] < most - 5:
        return
    job.short = f"Drawer opens about {most:.0f} mm from here; the job asks for {s['open']:g}."
    job.complain("warning", "reach", _at(job, "open"),
                 f"Near this spot, the simulated {_arm(job)} opened the drawer at most about {most:.1f} mm "
                 f"with the usual load and drag. The job asks for {s['open']:g} mm. That is too close to call.")


def _beyond(m, arm):
    """The geoms of everything past the arm's last joint: wrist plate, hand, fingers. Those are meant to touch things."""
    root, out = int(m.jnt_bodyid[arm.jnt[-1]]), set()
    for g in arm.robot_geoms:
        b = int(m.geom_bodyid[g])
        while b and b != root:
            b = int(m.body_parentid[b])
        if b == root:
            out.add(g)
    return out


_WALKS = {}


def walk(job, s, hits=None, turns=None):
    """walked() below, remembered: the same robot, job, settings and place always walk the same way."""
    key = (job.body, job.task, tuple(sorted((k, v) for k, v in s.items() if k not in ("blur", "shake"))))
    if key not in _WALKS:
        if len(_WALKS) > 2000:
            _WALKS.clear()
        found, yaws = [], []
        _WALKS[key] = (walked(job, s, found, yaws), found, yaws)
    steps, found, yaws = _WALKS[key]
    if hits is not None:
        hits.extend(found)
    if turns is not None:
        turns.extend(yaws)
    return steps


def _turned(job, s):
    """Does the hand take this job's part turned another way than the job's usual part, standing where this job has it?"""
    mine, usual = [], []
    t = copy.copy(job)
    t.settings = {k: v for k, v in job.settings.items() if k in PLACE}
    walk(job, s, turns=mine)
    walk(t, {f[0]: f[2] for f in fields(job.task)} | t.settings, turns=usual)
    return mine != usual


def _walking():
    """What a step sees in a walk. Nothing moves there, so what the hand took still stands in its place: how far it sits from the
    fingers can't be read off, and is taken as nothing. (A job counts what is within 80 mm of the fingers as held. The Panda's
    battery stood 79 mm under the lifted hand, and the check said "out of reach by 43 mm" of a run that passed, 30 December 2026.)"""
    from .brains import View

    class Walking(View):
        def carry(self, name):
            return np.zeros(3)
    return Walking


def walked(job, s, hits=None, turns=None):
    """Walk the arm's own controller through the job's steps on its joints alone, with everything standing
    where the job puts it. Nothing is simulated: this only asks whether the hand can get to each place.
    Gives [(step name, how many mm short, the place)] and None if the arm cannot even take its starting pose.
    If hits is a list, it also collects (step name, part of the arm, what it ran into, how many mm deep) for
    every part of the arm above the hand that ends up inside the table or one of the job's things on the way."""
    import mujoco

    from .bodies import standing_clear
    from .run import TICK, build, clean, put_in_place
    Walking = _walking()
    task, m, info = build(clean(dict(job.config(), brain="watch", settings=s)))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    put_in_place(m, d, task, s, s["knock"])
    mujoco.mj_forward(m, d)
    try:
        arm = standing_clear(m, d, info, (0.42, 0.0, 0.28))      # as a run starts it
    except RuntimeError:
        return None
    places = {n: d.body(n).xpos.copy() for n in task.usual()}
    at, out = arm._fk(arm.q)[0], []
    name = lambda g: m.body(m.geom_bodyid[g]).name
    hand = _beyond(m, arm) | (_beyond(m, arm.other) if arm.other is not None else set())
    links = arm.robot_geoms - hand
    seen = set()
    if hits is not None:    # the table or floor the robot already touches standing at its start is how it is mounted, not something in its way
        arm.scratch.qpos[:] = d.qpos
        arm.scratch.mocap_pos[:], arm.scratch.mocap_quat[:] = d.mocap_pos, d.mocap_quat
        mujoco.mj_fwdPosition(m, arm.scratch)
        for c in arm.scratch.contact[:arm.scratch.ncon]:
            a, b = (c.geom1, c.geom2) if c.geom1 in links else (c.geom2, c.geom1)
            if a in links and b not in arm.robot_geoms and c.dist < -0.003 and m.geom_bodyid[b] == 0:
                seen.add((name(a), name(b)))        # only the table and floor: a thing of the job that overlaps the robot from the start is in its way
    for step in task.steps():
        if step.to is None:
            continue
        target = np.asarray(step.to(Walking(places, at, True)), float)
        mover = arm.other if step.hand and arm.other is not None else arm      # the hand this step moves
        if turns is not None:
            turns.append(round(float(step.yaw), 3))      # which way the hand is turned for this step
        trail = []
        for tick in range(int(step.limit / TICK)):
            arm.command(target, step.yaw, step.grip, step.speed, TICK, step.tilt, step.hand)
            at = mover._fk(mover.q)[0]
            trail.append(float(np.linalg.norm(at - target)))
            if tick > 40 and trail[-20] - trail[-1] < 0.0002 and np.linalg.norm(mover.ref - target) < 1e-6:
                break       # it has been told to be there for a while and is no longer getting nearer
            if hits is not None and tick % 3 == 0:      # where is every part of the arm now, and is any of it inside something?
                arm.scratch.qpos[:] = d.qpos
                for hand in (arm, arm.other) if arm.other is not None else (arm,):
                    arm.scratch.qpos[hand.qadr] = hand.q
                arm.scratch.mocap_pos[:], arm.scratch.mocap_quat[:] = d.mocap_pos, d.mocap_quat
                mujoco.mj_fwdPosition(m, arm.scratch)
                for c in arm.scratch.contact[:arm.scratch.ncon]:
                    a, b = (c.geom1, c.geom2) if c.geom1 in links else (c.geom2, c.geom1)
                    if a in links and b not in arm.robot_geoms and c.dist < -0.003 and (name(a), name(b)) not in seen:
                        seen.add((name(a), name(b)))
                        hits.append((step.name, name(a), (name(b) if m.geom_bodyid[b] else "") or m.geom(b).name or "table", float(-c.dist * 1000)))      # a geom of the world itself goes by its own name
            if np.linalg.norm(at - target) < step.tol:
                break
        miss = float(np.linalg.norm(at - target))
        # Inside what the step asks for counts as there. A step with no tolerance is held for its whole time and can never
        # "arrive": for that one 3 mm counts, or a hand a tenth of a millimetre off would be called short.
        out.append((step.name, 0.0 if miss < (step.tol or 0.003) else miss * 1000, target))
    return out


_PLAIN, _USUAL, _SHAPES_LIKE = {}, {}, {}
SAME = "it stops short with the usual settings too"
FURTHER = "This job's own settings put that place"


def _shape(job):
    """What the standard job needs changed so that the robot stands as it does for this one, and holds its hand the same
    way: nothing, or a slightly long or tall block. Where it stands comes from other_stance. Whether the hand turns is
    asked of the job's own steps, which follow the rule in tasks/_part.py: a block 1 mm off square was the stand-in for
    "the hand is turned" until that rule stopped turning it for such a block (29 December 2026), and the check then
    compared a job taken with a turned hand to a standard job taken with the hand as it is. So the stand-in is the
    least deep block that is taken the way this job's is: 1 mm off square, or just past half as long again as wide. If
    neither is taken that way, no standard job is, and the job answers for its
    own miss: the stand-in stays the first, taken with the hand as it is."""
    other = other_stance(job.body, job.task, job.settings)
    if not other:
        return {}
    shape = other[0]
    if "depth" not in shape or not job.settings.get("depth"):
        return shape
    key = (job.body, job.task, job.settings.get("size"), job.settings["depth"])
    if key not in _SHAPES_LIKE:
        usual = {f[0]: f[2] for f in fields(job.task)}

        def turns(change):
            plain = jobfile.read(jobfile.write(dict(body=job.body, brain="watch", task=job.task, settings=dict(shift=0, **change))))
            yaws = []
            walk(plain, usual | plain.settings, turns=yaws)
            return yaws

        mine = {k: job.settings[k] for k in ("size", "depth") if job.settings.get(k)}
        want = turns(mine)
        tries = [shape, dict(depth=int(usual["size"] * 1.5) + 1)]
        _SHAPES_LIKE[key] = next((c for c in tries if turns(c) == want), shape)
    return _SHAPES_LIKE[key]


def _plain(job):
    """How far short the hand stops, at worst, when this job is walked through as it comes, the thing in its usual spot."""
    shape = _shape(job)
    key = (job.body, job.task, *sorted(shape.items()))
    if key not in _PLAIN:
        plain = jobfile.read(jobfile.write(dict(body=job.body, brain="watch", task=job.task, settings=dict(shift=0, **shape))))
        steps = walk(plain, {f[0]: f[2] for f in fields(job.task)} | plain.settings)
        _PLAIN[key] = 1e3 if steps is None else max((m for _, m, _ in steps), default=0.0)
    return _PLAIN[key]


PLACE = ("shift", "taken", "knock", "knock_at")       # where the thing stands and when it is knocked: the starts on record vary these


def _usual(job, s):
    """How far short the hand stops in the standard job with the thing where this job has it."""
    shape = _shape(job)
    key = (job.body, job.brain, job.task, *sorted(shape.items())) + tuple(s.get(k) for k in PLACE)
    if key not in _USUAL:
        t = copy.copy(job)
        t.settings = {k: v for k, v in job.settings.items() if k in PLACE} | shape
        steps = walk(t, {f[0]: f[2] for f in fields(job.task)} | t.settings)
        _USUAL[key] = 1e3 if steps is None else max((m for _, m, _ in _kept(steps)), default=0.0)
    return _USUAL[key]


def _kept(steps):
    """Leaving a thing that has been let go: it's enough if the hand still ends 10 cm above the table. Such steps don't count.
    The mug's last step, after `let go`, is one of them."""
    return [x for x in steps if not (x[2] is not None and x[2][2] * 1000 - x[1] >= 100 and re.match(r"(back (away|off)|lift away|lift the hand clear|move the first hand clear)", x[0].lower()))]


def within(job, s):
    """Is every place the job sends the hand inside this arm's range at all, and is anything in the arm's way?"""
    task = TASKS[job.task]
    if task.HANDS > BODIES[job.body].get("hands", 1):
        two = [b["name"] for b in BODIES.values() if b.get("hands", 1) >= task.HANDS]
        job.short = "Needs two hands."
        return job.complain("error", "hands", "body", f"This job takes {task.HANDS} hands and the {_arm(job)} has one.", f"Pick {' or '.join(two)}." if two else "No robot here has two hands.")
    hits = []
    steps = walk(job, s, hits)
    plain = _plain(job)      # does the hand get everywhere when the job is as it comes?
    passing = task.HANDS > 1    # things pass from hand to hand, which a walk with everything standing still cannot follow
    for step, part, thing, deep in sorted(hits, key=lambda h: -h[3])[:1]:
        level = "error" if deep > 20 and plain == 0 and not passing else "warning"
        job.short = f"The arm runs into the {thing}." if level == "error" else f"The arm may run into the {thing}."
        job.complain(level, "way", "body", f"On the way to `{step.lower()}`, the {_arm(job)}'s own {part.removeprefix('r_').replace('_', ' ').lower()} link ends up {deep:.0f} mm inside the {thing}, with everything standing where the job puts it"
                     + ("." if level == "error" else ". That is too close to call."),
                     f"Move the {thing} out of the arm's way, or pick an arm that gets there without folding into it.")
    if steps is None:
        job.short = f"The {_arm(job)} can't take its starting pose."
        return job.complain("error", "reach", "body", f"The {_arm(job)} cannot get its hand to where every job starts, 420 mm out and 280 mm above the table, pointing down.", "Pick another arm.")
    steps = _kept(steps)
    name, miss, to = max(steps, key=lambda x: x[1], default=("", 0, None))
    if miss <= 0:
        return
    if plain:       # this robot doesn't get its hand to where the steps send it even in the standard job, and may muddle through anyway
        never = job.task in NEVER.get(job.body, ())      # the engine's own record: passed from none of 20 starts, usual settings
        job.short = f"Hand may fall {miss:.0f} mm short."
        # A setting of this job can put the place further off than the standard job has it: then the standard job's record says less.
        usual = {f[0]: f[2] for f in fields(job.task)}
        further = miss - _usual(job, s) if any(v != usual[k] for k, v in job.settings.items() if k in usual and k not in PLACE) else 0
        return job.complain("warning", "reach", "body", f"Walked through step by step, the {_arm(job)}'s hand stops {miss:.0f} mm short of where `{name.lower()}` sends it, and {SAME}"
                            + (f". {FURTHER} {further:.0f} mm further off than the usual ones do. " if further > 5 else ". ")
                            + ("With the usual settings this robot has not passed the job from any of 20 starts. Other settings were not tried, so that is too close to call." if never
                               else "The run may pass all the same. That is too close to call."))
    # A robot that holds a block best with its hand as it is (spots: keep_grip) turns it only for a part too long for that.
    # With the hand turned the walk has been wrong. So for a turned hand a miss is not a "will fail".
    # Where it stops (looked at step by step, 30 December 2026, block 100 mm deep): reach, go down and lift are met; it is
    # `carry it to the tray`, 320 mm sideways with the hand turned, that ends 316 mm short, from every start up to 86 mm
    # aside and from none further out. Why the arm stops there was not looked at joint by joint. A run fails from starts
    # up to 60 mm aside and gets through from 62 mm on: an edge of the same kind, 26 mm elsewhere. So it stays a warning.
    # The TALOS on the tray the same: 112 mm short at `carry it to the tray` for every turned box. Run (31 December 2026), 11 of 11 with boxes 30 and
    # 36 mm wide got into the tray, and 6 of 6 with 44 and 52 mm failed at the grip, not on the way.
    turned = (job.body == "talos" and job.task == "tray" or bool((BODIES[job.body].get("stance", {}).get(job.task, {}).get("spots") or {}).get("keep_grip"))) and _turned(job, s)
    # The first step only brings the hand over the thing. Where the arm stops short of that and gets to the next one all the same,
    # it has got there: the RB-Y1 was called 33 mm short over the cap and turned it (the independent count, 30 December 2026).
    first = len(steps) > 1 and name == steps[0][0] and steps[1][1] <= 0
    there = job.task in REACHED.get(job.body, ()) and job.brain == "watch" and _plainly(job)       # only as it was run: with a long heavy box the G1 is out of reach and fails
    level = "error" if miss > 25 and not passing and not turned and not first and not there else "warning"      # a job often aims a little past what it needs, so a small miss may not matter
    job.short = f"Out of reach by {miss:.0f} mm." if level == "error" else f"May be out of reach by {miss:.0f} mm."
    job.complain(level, "reach", _at(job, "open", "shift", "knock"),
                 f"To `{name.lower()}` the hand has to get to a point {np.hypot(to[0], to[1]) * 1000:.0f} mm out from the arm's base and {to[2] * 1000:.0f} mm above the table. The {_arm(job)} stops {miss:.0f} mm short of it"
                 + ("." if level == "error" else ". In a job for two hands the things move from hand to hand, which this walk does not follow. That is too close to call." if passing
                    else ", and still gets to the next step, where it takes hold. That is too close to call." if first
                    else " when its steps are walked through. In most runs from this far aside it got there all the same. That is too close to call." if there and not turned
                    else f" when its steps are walked through. For a part this long it turns its hand, and with the hand turned it has got there in runs where this walk stopped short. That is too close to call." if turned
                    else ". That is too close to call."),
                 f"Bring that point {np.ceil(miss / 5) * 5:.0f} mm nearer, or pick an arm that reaches it.")


def beliefs(job, s):
    """How far each thing is from where this brain thinks it is when it acts, in mm (x, y), worked
    out from the same seed the run uses. Second value: the part that is new on every look (mm, one sigma)."""
    task = TASKS[job.task](s)
    names = list(task.usual())
    angles = np.random.default_rng(job.seed).uniform(0, 2 * np.pi, len(names))
    blur = {n: np.array([np.cos(a), np.sin(a)]) * s["blur"] for n, a in zip(names, angles)}
    shaky = np.random.default_rng(job.seed + 10 ** 6)
    first = {n: (shaky.normal(0, s["shake"] / 1000, 3)[:2] * 1000 if s["shake"] else np.zeros(2)) for n in names}
    rides = {task.MOVES} | ({"handle"} if job.task == "drawer" else set())      # what the shift and the knock carry along
    out = {}
    for n in names:
        moved = np.array([0.0, s["shift"] + s["knock"]]) if n in rides else np.zeros(2)
        if job.brain == "routine":
            out[n] = -moved
        elif job.brain == "glance":
            out[n] = blur[n] + first[n] - (np.array([0.0, s["knock"]]) if n in rides else 0)
        else:
            out[n] = blur[n]
    return out, (s["shake"] if job.brain == "watch" else 0.0)


def _called(job, name):
    """What to call a thing in a sentence."""
    if job.object and name == GRIPPED.get(job.task, (None,))[0]:
        return job.object.replace("_", " ")
    return CALLED.get(job.task, {}).get(name, name)


def _blame(job, s, name, rides):
    """Which settings put the brain's idea of this thing off, in words, and the lines to point at."""
    parts, keys = [], []
    moved, name = name in rides, _called(job, name)
    if job.brain == "routine" and moved and (s["shift"] or s["knock"]):
        parts.append(f"this brain never looks, and the {name} is {abs(s['shift'] + s['knock']):g} mm from its usual spot")
        keys += ["shift", "knock"]
    if job.brain == "glance" and moved and s["knock"]:
        parts.append(f"this brain looks once at the start, and the {name} is knocked {abs(s['knock']):g} mm after that")
        keys += ["knock"]
    if job.brain != "routine" and s["blur"]:
        parts.append(f"the position it is told is {s['blur']:g} mm off")
        keys += ["blur"]
    if job.brain == "glance" and s["shake"]:
        parts.append(f"its one look carries a position error of about {s['shake']:g} mm")
        keys += ["shake"]
    return " and ".join(parts) or "of the position error", keys


def _range(table, x):
    """The forgiven error either side, read off the measured rows [setting, low, high] at this setting."""
    rows = sorted(table)
    xs = [r[0] for r in rows]
    return float(np.interp(x, xs, [r[1] for r in rows])), float(np.interp(x, xs, [r[2] for r in rows]))


def aim(job, s):
    """Is the brain's idea of where things are good enough for each step that depends on it?"""
    if any(p.kind == "opening" for p in job.problems):
        return      # it doesn't fit in the hand at all
    e, shake = beliefs(job, s)
    m, task = MEASURED["aim"], TASKS[job.task](s)
    rides = {task.MOVES} | ({"handle"} if job.task == "drawer" else set())
    live = job.brain == "watch"
    # (what the arm is doing, which thing's place matters, [(error, lowest forgiven, highest forgiven, grey zone)],
    #  how much of a jumpy camera reaches this step when the brain keeps looking: picking up shrugs it off, setting down less so)
    steps, wall = [], False
    thing = held(job, s)
    if thing:
        name, size = GRIPPED[job.task][0], thing[1]
        g = e[name]
        # Blocks this arm did not take with the blind script even where it expected them (measure.py: None in the row).
        taken = [r for r in m["grasp"][job.body] if r[1] is not None]
        missed = [r[0] for r in m["grasp"][job.body] if r[1] is None]
        if missed and not live and size < min(r[0] for r in taken):
            sure = size <= max(missed) and job.brain == "routine"
            job.short = f"Gripper closes on nothing at {max(missed):g} mm wide."
            return job.complain("error" if sure else "warning", "aim", _at(job, "size"),
                                f"In simulation the {_arm(job)} with {_brain('routine')} closed its gripper on nothing with a block {max(missed):g} mm wide, "
                                f"even with the block exactly where it expected it. It took one {min(r[0] for r in taken):g} mm wide. This one is {size:g} mm"
                                + ("." if sure else ". That is too close to call."),
                                f"Use a block {min(r[0] for r in taken):g} mm wide or more, or {_brain('watch')}.")
        lo, hi = _range(taken, size)
        widest_tried = max(r[0] for r in taken)
        if size > widest_tried:
            # Wider than any block the sweeps used. What was forgiven there can't simply carry over: the room
            # between the open fingers and the block shrinks by half of every extra millimetre of width.
            less = (size - widest_tried) / 2
            lo, hi = min(lo + less, 0.0), max(hi - less, 0.0)
        tight = min(-lo, hi)
        lo0, hi0 = lo, hi
        if thing[2] / 1000 * G * thing[3] > 3:
            # Some grippers forgive more on one side because a finger nudges a light block into place.
            # One that takes more than a few newtons to slide stays put (measured: 1 kg and up), so that bonus is gone.
            lo, hi = -min(-lo, hi), min(-lo, hi)
        # The sweep behind these edges used the usual block: 100 g, friction 0.8. Swept again at friction 0.3 to 1.5 and
        # at 2 kg (measure_shapes: edge), a block taken by its edge held up to 9 mm further out on some arms and slipped
        # up to 9 mm sooner on others. With another weight or friction the edge is only known that well.
        grey_y, far_y = 3, 3 + ((lo - lo0) if g[1] < 0 else (hi0 - hi))
        if any(f[0] in ("mass", "grip") and s[f[0]] != f[2] for f in TASKS[job.task].FIELDS):
            rows = EDGE.get("edge", {}).get(job.body) if EDGE.get("grippers") == GRIPPERS else None
            usual = {r[0]: r for r in taken}
            if rows and all(r[0] in usual for r in rows):
                # the edges as they came out at their nearest and at their furthest, read off at this width like the usual ones
                (bl, bh), (il, ih), (ol, oh) = (_range(x, size) for x in (taken, [[r[0], usual[r[0]][1] + r[1], usual[r[0]][2] - r[3]] for r in rows],
                                                                          [[r[0], usual[r[0]][1] - r[2], usual[r[0]][2] + r[4]] for r in rows]))
                grey_y += (il - bl) if g[1] < 0 else (bh - ih)
                far_y += (bl - ol) if g[1] < 0 else (oh - bh)
            else:
                grey_y, far_y = grey_y + 9, far_y + 9
        # A jumpy camera: picking up shrugs it off when there is room to spare (measured with a 40 mm block). With a
        # block that leaves less than half that room, some of the jumping reaches the fingers.
        roomy = tight >= min(-(std := _range(taken, 40))[0], std[1]) / 2
        ways = [(g[1], lo, hi, grey_y, far_y), (g[0], *(_range(m["side"][job.body]["tray"], size) if job.body in m.get("side", {}) and "tray" in m["side"][job.body] else (-size / 2 - 6, size / 2 + 6)), 4)]
        if not live and all(max(v - b, a - v) <= -near for v, a, b, near, *_ in ways):
            # Each way was measured with no error the other way. Off both ways at once, each inside its own range, the hand can
            # still be further off than it forgives: the Panda came away empty 31 mm off, 24 one way and 20 the other, where 28
            # was the most (the independent count, 30 December 2026). Too close to call from a round corner on; no more is known.
            # In the second count the Panda missed four of them that lay just inside that corner, while the form showed the larger of the two
            # ways alone ("22 mm of 28", where the whole distance was 28): on five arms all 156 runs up to 0.9 of the corner passed, and 188 of 190 up to 0.95.
            share = math.hypot(*(v / (b if v > 0 else a) for v, a, b, *_ in ways if v))
            if share > 0.9 or min(abs(g[0]), abs(g[1])) >= 1:
                both = float(np.hypot(*g))      # the whole distance, also for the line that says how much room there is
                ways = [(both, -0.9 * both / share, 0.9 * both / share, 0, np.inf)]
        steps.append((f"pick up the {_called(job, name)}", name, ways, 0 if roomy else 0.4))
        target = dict(tray="tray", stack="base", peg="hole")[job.task]
        p = e[target] - (g if live else np.array([g[0], 0.0]))
        if job.task == "tray":
            room = 81 - size / 2
            wall = max(abs(p)) > room + 3   # it comes down on the wall and mostly slides in: 34 of 35 practice runs said to fail for it passed (30 December 2026)
            if not wall:
                steps.append(("drop it inside the tray", target, [(p[0], -room, room, 3), (p[1], -room, room, 3)], 0))
        elif job.task == "stack":
            lo, hi = _range(m["stack"][job.body], s["tol"])
            room = (hi if p[1] > 0 else -lo) if abs(p[1]) > abs(p[0]) else min(-lo, hi)
            steps.append((f"set it down within {s['tol']:g} mm of the middle of the blue block", target, [(float(np.hypot(*p)), -room, room, 4)], 0.4))
        else:
            lo, hi = _range(m["peg"][job.body], s["gap"])
            # The sweeps tried errors up to 8 mm. With a hole 4 mm or more wider than the peg it goes in at some of them and
            # not at others, and often still at the last one tried, so nobody has seen where it stops for good: "will fail"
            # is then only said from twice the furthest tried on (on practice runs it went in at 10 and 14 mm, never from
            # 16). With a tighter hole the sweep found a clean edge on most sides, and that edge is used: for a hole 1 mm
            # wider only. With 2 mm, and a camera error of 6 to 20 mm in other directions than the sweep's, the peg still
            # went in at 8 and 11 mm off in 2 of 60 runs (and in the seventh unseen set); with 1 mm in none of 60.
            edge = lambda side: s["gap"] < 2 and abs(side) < 7
            far_lo, far_hi = lo, hi
            lo, hi, grey = max(lo, -6), min(hi, 6), 4 if s["gap"] < 6 else 2
            away = s["shift"] + s["knock"]
            table = m.get("place", {}).get(job.body) if live else None
            if hi - lo < 0.5 and not live:
                job.short = f"Hole {s['gap']:g} mm wider: too tight for this arm."
                job.complain("error" if s["gap"] <= 1 else "warning", "aim", _at(job, "gap"),
                             f"The hole is {s['gap']:g} mm wider than the peg, {s['gap'] / 2:g} mm a side. With {_brain(job.brain)}, the {_arm(job)} did not get the peg into a hole this tight even when it knew exactly where it was.",
                             f"Make the hole at least 4 mm wider than the peg, or use {_brain('watch')}.")
                return
            if hi - lo < 0.5:
                # The brain “Script, live tracking” lines the peg up better than the blind script these limits come from
                # (seen: the xArm got a peg into a hole 1 mm wider that the routine never managed). With no camera
                # error, what it did at the tested hole widths decides below. With one, this tight was not measured.
                if float(np.hypot(*p)) > 0.5 or not table or s["gap"] < table[0][0]:
                    job.short = f"Hole {s['gap']:g} mm wider: not measured this tight."
                    job.complain("warning", "aim", _at(job, "gap", "blur"),
                                 f"The hole is {s['gap']:g} mm wider than the peg, {s['gap'] / 2:g} mm a side. How the {_arm(job)} does with a hole this tight"
                                 + (f" and a position error of {float(np.hypot(*p)):.0f} mm" if float(np.hypot(*p)) > 0.5 else "") + " has not been measured with this brain. That is too close to call.",
                                 "Make the hole at least 4 mm wider than the peg.")
            else:
                steps.append((f"line the peg up with a hole {s['gap']:g} mm wider than it", target, [(v, lo, hi, grey, grey if edge(far_hi if v > 0 else far_lo) else 10) for v in (p[0], p[1])], 2))
            if table:       # what this arm did with the peg at the tested hole widths and places either side of this one
                gaps, spots = [g for g, _ in table], sorted(x for x, _ in table[0][1])
                near_g = {max((g for g in gaps if g <= s["gap"]), default=gaps[0]), min((g for g in gaps if g >= s["gap"]), default=gaps[-1])}
                near_x = {max((x for x in spots if x <= away), default=spots[0]), min((x for x in spots if x >= away), default=spots[-1])}
                went = [ok for g, marks in table if g in near_g for x, ok in marks if x in near_x]
                if s["gap"] <= gaps[-1] and not all(went):
                    enough = next((g for g, marks in table if all(ok for x, ok in marks if x in near_x) and g > s["gap"]), None)
                    jolted = s["shake"] > 2      # a jumpy camera jiggles the hand, and that has shaken a stuck peg in
                    job.short = f"Hole {s['gap']:g} mm wider: too tight for this arm."
                    job.complain("warning" if any(went) or jolted else "error", "aim", _at(job, "gap", "shift"),
                                 f"With the hole about here, the {_arm(job)} did not get the peg into a hole {' or '.join(f'{g:g}' for g in sorted(near_g))} mm wider than it, even though this brain knew exactly where the hole was. The peg ends up a little off in its fingers, and {s['gap'] / 2:g} mm a side does not forgive that."
                                 + (" It did in some of the nearest cases. That is too close to call." if any(went) else
                                    " But the position it is told here jumps about on every look, which jiggles the hand and has shaken a stuck peg in before. That is too close to call." if jolted else ""),
                                 f"Make the hole at least {enough:g} mm wider than the peg, or pick another arm." if enough else "Pick another arm for this job.")
            elif abs(away) > 10:      # not measured for this brain away from the usual spot
                job.short = "Peg placing here not measured yet."
                job.complain("warning", "aim", _at(job, "shift", "knock", "gap"),
                             f"The hole is {abs(away):g} mm from its usual spot. How exactly the {_arm(job)} places the peg there with this brain has not been measured yet, and a hole {s['gap']:g} mm wider than the peg leaves {s['gap'] / 2:g} mm a side. That is too close to call.",
                             "Put the hole within 10 mm of its usual spot, or make it at least 8 mm wider than the peg.")
    elif job.task == "button":
        lo, hi = m["button"][job.body]
        side = m.get("side", {}).get(job.body, {}).get("button")
        if side:        # measured both ways: side to side with the never-looking brain, along the reach with the look-once one
            # Each way was measured with no error the other way. An error both ways at once can lie inside both ranges
            # and still be further off than either forgives (seventh unseen set: 41 mm off, where 37 either way was
            # the most). How far that goes was not measured: too close from the larger range on, a miss past its corner.
            both, most = float(np.hypot(*e["button"])), max(-lo, hi, -side[0][1], side[0][2])
            ways = [(e["button"][1], lo, hi, 3), (e["button"][0], side[0][1], side[0][2], 3)]
            if all(max(v - b, a - v) <= -grey for v, a, b, grey in ways):      # neither way alone is in doubt
                ways = [(both, -most, most, 3, most * 0.42 + 3)]
            steps.append(("come down on the button", "button", ways, 2))
        else:
            room = min(-lo, hi) - 3     # measured side to side; a little less is forgiven the other way
            steps.append(("come down on the button", "button", [(float(np.hypot(*e["button"])), -room, room, 4.5)], 2))
    elif job.task == "drawer":
        # The handle extends 16 mm each side of centre and is 12 mm thick.
        # A fingertip can catch the end even when the hand aims beyond it.
        marks = m["drawer"][job.body]
        x, y = e["handle"]
        why, keys = _blame(job, s, "handle", rides)
        if shake:
            keys.append("shake")
        if not marks["span"]:
            job.short = "No reliable grip on the handle."
            return job.complain("warning", "aim", _at(job, *keys),
                                f"The simulated {_arm(job)} failed even with the handle centred. That is too close to call.")
        side = 1 if y > 0 else 0
        edge = abs(marks["span"][side])
        caught = abs(marks["outer"][side])
        if abs(y) + 2 * shake >= min(16, edge - 2):
            certain = not shake and abs(y) > max(32, caught + 6)
            job.short = f"Hand comes in {abs(y):.0f} mm beside the handle's middle." if not shake else "The hand may miss the handle."
            cause = f"The hand aims {abs(y):.1f} mm off centre because {why}. " if abs(y) > 0.5 else ""
            if shake:
                cause += f"The position it is told jumps about {shake:g} mm on each look. "
            text = (f"The handle extends 16 mm each side of centre. {cause}"
                    f"In simulation the {_arm(job)} caught it up to {caught:g} mm off centre on this side.")
            return job.complain("error" if certain else "warning", "aim", _at(job, *keys),
                                text + (" The hand will miss it." if certain else " That is too close to call."))
        straight = MEASURED.get("pull_side", {}).get(job.body) if job.brain != "watch" else None
        if straight and straight[0] <= x <= straight[1]:
            return      # measured: over these errors the fingers still take the handle, and the pull rule counts the error in
        if abs(x) + 2 * shake > 4:
            cause = f"The hand aims {abs(x):.1f} mm off across the handle because {why}. " if abs(x) > 0.5 else ""
            if shake:
                cause += f"The position it is told jumps about {shake:g} mm on each look. "
            job.short = "A finger may still hook the handle."
            return job.complain("warning", "aim", _at(job, *keys),
                                cause + "The handle is only 12 mm thick. A finger may still hook it. That is too close to call.")
        return
    jumps = m.get("shake", {}).get(job.body, {}).get(job.task) if live and shake else None
    if jumps and thing and not roomy:
        jumps = (0, jumps[1])       # how much jumping does no harm was measured with a block that left room in the gripper
    if jumps:       # measured with this arm and job: up to how much jumping did nothing, and from where on it always failed
        harmless, hopeless = jumps
        if hopeless is not None and shake >= hopeless:
            job.short = f"Position error of {shake:g} mm a look; fails from {hopeless:g} mm."
            # A few tries behind it, and the jumping is drawn afresh in every run: at 21 mm the xArm 7 got a peg in (the independent count, 30 December 2026).
            job.complain("warning", "aim", _at(job, "shake"), f"The position it is told jumps about {shake:g} mm on every look. In this job the {_arm(job)} failed on every try once it jumped {hopeless:g} mm or more, with nothing else wrong. Another start can still go in. That is too close to call.")
            return
        if shake <= harmless:
            shake = 0       # this much jumping made no difference here
    for what, name, parts, jumpy in steps:
        fuzz = jumpy * shake
        # each part: (error, lowest forgiven, highest forgiven, grey zone[, how far past the forgiven before "will fail" is said])
        over, off, lo, hi, grey, far = max((max(v - hi, lo - v), v, lo, hi, grey, rest[0] if rest else grey) for v, lo, hi, grey, *rest in parts)
        allowed = max(hi if off > 0 else -lo, 0)
        room = f"{allowed:.0f}" if allowed >= 2 or not allowed else f"{allowed:.1f}"      # half a millimetre is not nothing
        tight = next((r for r in job.room if r["what"] == "aim"), None)
        if tight is None or allowed - abs(off) < tight["most"] - tight["has"]:       # how much room there is, said also when nothing is wrong
            job.room = [r for r in job.room if r is not tight]
            _room(job, "aim", (f"To {what}, the hand may land up to {room} mm off. " if allowed else f"To {what}, the hand has to land exactly. ")
                  + (f"Here it is about {abs(off):.0f} mm off." if abs(off) >= 0.5 else "Here it is on the spot."), has=round(abs(off), 1), most=round(allowed, 1), unit="mm")
        why, keys = _blame(job, s, name, rides)
        hint = _hint(job, keys, allowed)
        if over > far + fuzz and live and what.startswith("pick up"):
            # Seen on practice runs with the new hands: this brain tries again when it misses, and a missed
            # try can push the thing nearer. A miss on the first try is then not the end of it.
            job.short = f"First try lands {abs(off):.0f} mm off ({room} mm works); it tries again."
            job.complain("warning", "aim", _at(job, *keys), f"To {what}, the arm has to be within {room} mm of the right place. It will be {abs(off):.0f} mm off, because {why}. "
                         "This brain tries again when it misses, and a missed try can push the thing nearer. That is too close to call.", hint)
            continue
        if over > far + fuzz:
            job.short = _off(abs(off), room)
            job.complain("error", "aim", _at(job, *keys), f"To {what}, the arm has to be within {room} mm of the right place. It will be {abs(off):.0f} mm off, because {why}: {abs(off) - allowed:.0f} mm too far.", hint)
            return
        if over > -grey - fuzz:
            shaky = f" The position it is told also jumps about {shake:g} mm on every look." if fuzz else ""
            cause = f" It will be about {abs(off):.0f} mm off, because {why}." if abs(off) >= 0.5 else ""
            job.short = _off(abs(off), room, about=True)
            job.complain("warning", "aim", _at(job, *(keys + ["shake"] if fuzz else keys), "gap", "tol"), f"To {what}, the arm has to be within {room} mm of the right place.{cause}{shaky} That is too close to call.", hint)
    if wall and not any(p.level == "error" for p in job.problems):      # said last, and only where nothing says it fails
        job.short = "Not checked: these settings."
        job.complain("note", "unknown", _at(job, "blur", "shake"), "The block comes down on the wall of the tray. Whether it slides in was not checked. Run it to find out.")


def _room(job, what, line, **numbers):
    """How much room the job has in one thing, said also when nothing is wrong with it. Only from the measured rules."""
    job.room.append(dict(what=what, line=line, **{k: float(v) if isinstance(v, (int, float, np.floating)) else v for k, v in numbers.items()}))


def _off(off, room, about=False):
    """The short line of an aim message."""
    if off < 0.5:       # nothing is off yet: the room itself is so small that the measured doubt covers it
        return f"Hand has to land within {room} mm."
    return f"Hand lands {'about ' if about else ''}{off:.0f} mm off; " + (f"at most {room} mm." if float(room) else "here it has to be exact.")


# Pairs that did their job with the script that never looks and the thing 60 mm away: 10 of 529, one run each, 2 January 2027. TALOS at the switch was the tenth.
LUCKY = {("xarm7", "drawer"), ("piper", "drawer"), ("gen3_franka", "drawer")}


def blind(job, s):
    """No table says how far off this robot may be in this job. A brain that does not look still sends the hand to where the
    thing usually is, so a thing that is moved is missed by that much. How much of that is forgiven here nobody measured,
    so it is a warning. (29 December: the Koch with the blind script and the button 25 to 60 mm away got "Checked: the hand
    gets to every place" and then missed by that distance.)"""
    off = abs(s["shift"] + s["knock"]) if job.brain == "routine" else abs(s["knock"]) if job.brain == "glance" else 0
    if off < 0.5:
        return
    thing = TASKS[job.task].THING
    late = f" The knock comes {_moment(s)}: if the hand has the {thing} by then, or is done, this brain may still pass." if s["knock"] and (s["knock_high"] or s["knock_at"] > 1) else ""
    why = (f"This brain never looks, and the {thing} is {off:g} mm from its usual spot" if job.brain == "routine"
           else f"This brain looks once at the start, and the {thing} is knocked {off:g} mm after that")
    job.short = f"Knocked {off:.0f} mm {_moment(s)}; this brain won't see it." if late and abs(s["shift"]) < 0.5 else f"Hand lands {off:.0f} mm off; how much works is unmeasured."
    # Run for it on 29 December, the blind script on every robot and one-handed job that gets this warning:
    # of 261 pairs that pass with the thing in its usual spot, 101 still passed with it 25 mm away and 5 with it 60 mm away.
    # Again on 2 January 2027, 529 pairs that pass with live tracking: 144 passed with it 25 mm away, 10 with it 60 mm away.
    seen = " In runs of this brain on the robots here, about one in four still did their job with the thing 25 mm away, and hardly any at 60 mm." if job.brain == "routine" else ""
    # From 60 mm on none of 93 passed in an independent count (30 December 2026, no late knock, TALOS left out). The ten that did on 2 January 2027 are in LUCKY.
    if job.brain == "routine" and off >= 60 and not late and job.body != "talos" and (job.body, job.task) not in LUCKY:
        job.short = f"Hand lands {off:.0f} mm off, and this brain never looks."
        return job.complain("error", "blind", _at(job, "shift", "knock"), f"{why}, so the hand goes {off:g} mm beside where it is. In runs with the thing 60 mm away, 519 of 529 pairs of robot and job failed with this brain.", f"Use {_brain('watch')}.")
    job.complain("warning", "blind", _at(job, "shift", "knock"), f"{why}, so the hand goes {off:g} mm beside where it is. How far off the {_arm(job)} can be in this job "
                 f"has not been measured.{seen}{late} That is too close to call.", f"Use {_brain('watch')}.")


def _hint(job, keys, allowed):
    if job.brain == "routine":
        return f"Keep the move within {max(allowed, 0):.0f} mm of the usual spot, or use {_brain('watch')}."
    if "knock" in keys:
        return f"Keep the knock within {max(allowed, 0):.0f} mm, or use {_brain('watch')}."
    return f"Bring the position error down to {max(allowed, 0) / 2:.0f} mm or less."


# How a failed run went wrong. The result says it in two fields: cause (one word: lost_grip,
# closed_on_nothing, dropped, never_touched, checks, not_possible, gave_up, own_rule) and miss_mm (how far the thing was
# from where the brain thought). Runs stored before that have only the sentence, and for those the words below are read.
SAID = dict(miss="thought it was", empty="closed on nothing", untouched="never touched", lost="lost its grip", off="closed fingers came off")
LOST = "It lost its grip"       # how run.py writes a lost grip into a run's events
OFF = "The closed fingers came off it"      # and fingers that came off a thing that had not moved with the hand (run.CAME_OFF): for these rules the same
FITS = "but the fingers on the"       # the engine's sentence for a part that does not go between the open fingers (tasks/_part.py)
OUTSIDE = "would sit outside the part"       # which part the engine didn't build: only the sentence says (tasks/_part.py)


def went(result):
    """(the brain was more than 3 mm wrong about the place, or the hand closed on nothing, or never touched it;
    the grip was lost) for a failed run, from its fields if it has them, else from its sentence."""
    why = result["why"]
    if "cause" in result:
        cause, miss = result["cause"], result.get("miss_mm")
        # The grip was lost if that is the cause, and also if it lost or dropped what it held, took hold again and then
        # failed its checks: the engine names the checks as the cause there, but what they measure comes after the slip.
        # (Not when the cause is a hand that closed on nothing for good: that stays a matter of aim.)
        # Every lost grip is in the run's events, a list of (seconds, text), as "It lost its grip".
        slips = sum(text in (LOST, OFF) for _, text in result.get("events") or [])
        return bool(miss and miss > 3) or cause in ("closed_on_nothing", "never_touched"), cause in ("lost_grip", "dropped") or (cause in ("checks", "tipped_over") and bool(result.get("drops") or slips))
    return SAID["miss"] in why or SAID["empty"] in why or SAID["untouched"] in why, SAID["lost"] in why or SAID["off"] in why


def shows(kind, result):
    """Does a finished run show this kind of failure? Used to test the check against real runs."""
    if result.get("error"):
        return kind in ("file", "range")
    if result["passed"]:
        return False
    why, task = result["why"], result["config"]["task"]
    failed = {c["key"] for c in result["checks"] if not c["passed"]}
    lost, slipped = went(result)
    if kind == "weight":
        return OUTSIDE in why and result.get("cause", "not_possible") == "not_possible"
    if FITS in why:
        return kind == "opening"
    if kind == "aim":
        return lost or ("off" in failed and not slipped) or (task == "peg" and "depth" in failed and not slipped)
    if kind == "squeeze":
        return slipped and not (SAID["miss"] in why if "cause" not in result else bool(result.get("miss_mm") and result["miss_mm"] > 3))
    if kind == "press":
        return task == "button" and not lost
    if kind in ("pull", "reach", "runners"):
        return task == "drawer" and not lost
    if kind in ("setting", "arm", "place", "way", "hands", "survive"):
        return True
    return False


def report(name, found, color=False):
    """The complaints as a compiler would print them."""
    job, out = found["job"], []
    paint = (lambda code, t: f"\033[{code}m{t}\033[0m") if color else (lambda code, t: t)
    for p in job.problems:
        tag = paint(dict(error="1;31", warning="1;33", note="36")[p.level], p.level)
        out.append(f"{name}:{p.line or 1}: {tag}: {p.text}")
        if p.line:
            out.append(f"    {p.line:>3} | {job.text[p.line - 1]}")
        if p.fix:
            out.append(f"    {paint('32', 'see' if p.level == 'note' else 'fix')}: {p.fix}")
        out.append("")
    errors = len(job.bad())
    warnings = sum(p.level == "warning" for p in job.problems)
    if errors and all(p.kind == "survive" for p in job.bad()):
        out.append(f"{name}: fine as written, but it will not survive everything it is asked to. Nothing was run.")
    elif errors:
        out.append(f"{name}: this job will fail. {errors} error{'s' * (errors > 1)}" + (f", {warnings} warning{'s' * (warnings > 1)}" if warnings else "") + ". Nothing was run.")
    elif warnings:
        out.append(f"{name}: nothing stops this job outright, but {warnings} thing{'s are' if warnings > 1 else ' is'} too close to call.")
    elif any(p.kind == "unknown" and p.text.startswith("Nothing was checked") for p in job.problems):
        out.append(f"{name}: not checked. The file reads fine, and that is all that can be said.")
    elif any(p.kind == "unknown" and p.text.startswith("Only reach") for p in job.problems):
        out.append(f"{name}: the hand can reach everything. Nothing else could be checked.")
    else:
        out.append(f"{name}: nothing stops this job from running.")
    return "\n".join(out)


def ran(found):
    """Run it anyway, once, as written, and say whether the check was right."""
    from .measure import one
    r = one(found["config"])
    if r.get("error"):
        return f"Ran it anyway: the simulator refused it ({r['error']})."
    bad = [p for p in found["problems"] if p["level"] == "error"]
    kept = "as the check said" if bool(bad) != r["passed"] else "THE CHECK WAS WRONG"
    if not bad and any(p["level"] == "warning" for p in found["problems"]):
        kept = "the check could not call it"
    return f"Ran it anyway, once, in the simulator: it {'did the job' if r['passed'] else 'failed'}, {kept}." + (f" {r['why']}" if r["why"] else "")


if __name__ == "__main__":
    files = [a for a in sys.argv[1:] if not a.startswith("-")]
    if not files:
        sys.exit(__doc__)
    worst = 0
    if "--json" in sys.argv:        # for other programs: one object per file
        out = {path: {k: v for k, v in check_text(Path(path).read_text()).items() if k != "job"} for path in files}
        print(json.dumps(out, indent=1))
        sys.exit(any(not found["ok"] for found in out.values()))
    for i, path in enumerate(files):
        found = check_text(Path(path).read_text())
        print(("\n" if i else "") + report(path, found, sys.stdout.isatty()))
        if "--run" in sys.argv and found["config"] and not any(p["kind"] in ("file", "range") for p in found["problems"]):
            print(ran(found), flush=True)
        worst |= not found["ok"]
    sys.exit(worst)
