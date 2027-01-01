"""A job as a short text file: body, brain, task, settings, what counts as done, what must never
happen, and which variations it has to survive.

    body: panda
    brain: watch
    task: tray
    simulator: mujoco
    seed: 0

    settings:
      size: 40 mm
      mass: 100 g

    done:
      off <= 61 mm        # leave this part empty to use the job's usual checks
    never:
      hand_z < 0 mm       # on top of what the job itself forbids
      drop                # a run that drops the thing and picks it up again does not count as done
    survive:
      shift: -60 to 60 mm
      seeds: 5
    cases:                                  # or a fixed list of runs, so that everybody's brain gets the same ones
      far 1: shift=-95 mm, seed=3           # what a line doesn't name stays as under settings
      assumed: seed=3, believed.size=40 mm  # a line can also say what the brain believes in this run,
      in drake: seed=3, simulator=drake     # and which simulator runs it

A job can name an object from the library instead of giving its width, weight and friction
(`object: stepper_17`, see engine/objects/). Its numbers come with where each is from and how far
off it may be, and the job then has to survive that range too.

A gripper whose maker gives a range for its force gets a line `force: 50 N` under `body:` (newtons per side
on a 40 mm block), with the usual value and the maker's range beside it. Change it inside that range.

A brain that asks for something (your own brain asks for its address) gets a line for each answer, right
under `brain:`. With the simulator and the seed the file then has everything the run needs: read it and run
it, and it is the same run.

Anything after # is a comment. read(text) gives a Job that remembers the line each thing was
written on, so a complaint can point at it. write(config) gives the text back.
"""
import difflib
import re

from . import motors, objects, sensors
from .eyes import moved
from .bodies import grip_force
from .run import BODIES, BRAINS, SIMS, TASKS, fields

SECTIONS = ("settings", "believed", "misplaced", "done", "never", "survive", "cases")
HEAD = ("body", "motors", "sensors", "force", "brain", "training", "task", "simulator", "seed")
NUMBER = r"[-+]?(?:\d+\.?\d*|\.\d+)"
ALWAYS = {"touch": "contacts", "hand_x": "mm", "hand_y": "mm", "hand_z": "mm", "drops": "", "slid": "mm"}     # readings every job has
NOTE = {"touch": "Gripper has let go", "drops": "Dropped what it was holding", "slid": "Slid in the hand"}
HINT = dict(shape=": 0 is a box, 1 a cylinder", depth=": 0 is the same as the width", height=": 0 is the same as the width")     # for a part with a shape
ONOFF = ("shape", "look", "knock_push")      # settings that are a choice of two
DROP = ("drop", "drops", "a drop", "dropping it")      # under never: the hand may not drop what it holds, even if it picks it up again


class Problem:
    """One complaint. level: "error" (it will fail), "warning" (it may fail) or "note"."""

    def __init__(self, level, kind, line, text, fix="", short=""):
        self.level, self.kind, self.line, self.text, self.fix = level, kind, line, text, fix
        self.refused = False    # the engine turns this down before the first step: certain, not likely
        self.changes = []       # for each fix on offer that gives a clean bill: what it changes
        # the verdict in under ten words, for a page to show first; the first sentence if none was given
        first = re.split(r"(?<=[.!?])\s", text)[0].replace("`", "")
        self.short = short or (first if len(first.split()) <= 10 else " ".join(first.split()[:9]).rstrip(",.:") + " ...")

    def dict(self):
        # changes: for each fix on offer that gives a clean bill, what it changes, in the order the sentence names them
        return dict(level=self.level, kind=self.kind, line=self.line, short=self.short, text=self.text, fix=self.fix, changes=self.changes, **(dict(refused=True) if self.refused else {}))


class Job:
    def __init__(self):
        self.name = ""
        self.body = self.brain = self.task = None
        self.seed = 0
        self.sim = "mujoco"
        self.motors = None
        self.sensors = []       # products from the sensor catalogue the robot carries
        self.puck = None        # the wrist force sensor among them, which makes the tool longer
        self.training = None    # which training of a robot model, where the model server has several for this job
        self.force = None       # the gripper's force in N per side on a 40 mm block, if the file sets one other than the usual
        self.told = {}          # the answers to what the brain asks for (its address ...), as written
        self.extra = {}         # top-level lines that may be such answers: key -> (text, line)
        self.object = None      # the object the job uses, if any: its name in the library (stepper_17), or what somebody calls their own
        self.asked = ""         # what stands after `object:`, as written
        self.rows = {}          # the lines under it, key: text. With them the object is somebody's own, not the library's
        self.thing = None       # the object whole, as objects.thing() or objects.own() give it
        self.called = ""        # what people call that object ("Sugar box"): it goes with the run, so a result can say what it was
        self.sourced = {}       # setting: where the library has it from (value, low, high, kind, source ...)
        self.outside = {}       # setting: (label, value, low, high, unit) where the object is beyond what the task takes
        self.settings = {}      # key: number, only the ones written in the file
        self.misplaced = {}     # camera: [right, up, back], how many mm it sits from where the brain takes it to be
        self.believed = {}      # key: number the brain has in mind where the world has another (a part it takes for 40 mm that is 44)
        self.assumed = {}       # the same as the file gives it for every line under `cases:`, also where it is the file's own value
        self.done = None        # [(key, op, number)], or None to use the job's usual checks
        self.never = []         # [(key, op, number)]
        self.survive = {}       # key: (low, high)
        self.cases = []         # exact runs, one per line: dict(name, settings, seed, believed, sim), on top of the settings above
        self.seeds = 5
        self.single = None      # one setting at a time: dict(names, percents) as written, then keys and steps once settled
        self.where = {}         # "body", "settings.size", "done.0" ...: line number
        self.text = []
        self.problems = []
        self.short = ""

    def line(self, key):
        return self.where.get(key)

    def config(self):
        # the same shape run.clean gives: a MuJoCo run of a brain that asks for nothing is described as it always was
        return dict(body=self.body, brain=self.brain, task=self.task, settings=dict(self.settings), seed=self.seed,
                    **(dict(object=self.called) if self.called else {}), **(dict(scan=self.thing["scan"]) if self.thing and self.thing.get("scan") else {}),
                    **(dict(believed=dict(self.believed)) if self.believed else {}), **(dict(misplaced=dict(self.misplaced)) if self.misplaced else {}), **(dict(told=dict(self.told)) if self.told else {}), **({} if self.sim == "mujoco" else dict(sim=self.sim)),
                    **(dict(motors=self.motors) if self.motors else {}), **(dict(sensors=sorted(self.sensors)) if self.sensors else {}), **(dict(training=self.training) if self.training else {}),
                    **(dict(force=self.force) if self.force else {}))

    def configs(self):
        """Every run the file names: one for each line under `cases:`, or just the job itself if there is no such part."""
        one = self.config()
        out, usual = [], {f[0]: f[2] for f in fields(self.task)} if self.cases else {}
        for c in self.cases:
            run = dict(one, settings={**one["settings"], **c["settings"]}, seed=one["seed"] if c["seed"] is None else c["seed"])
            # A line's own belief goes on top of the file's; what it believes rightly is no belief (so `believed.size=44 mm`
            # on a 44 mm part tells the brain the truth in that one run). A line's own simulator replaces the file's.
            mind = {k: v for k, v in {**self.assumed, **c.get("believed", {})}.items() if v != run["settings"].get(k, usual.get(k))}
            run = {k: v for k, v in run.items() if k != "believed"} | (dict(believed=mind) if mind else {})
            if c.get("sim"):
                run = {k: v for k, v in run.items() if k != "sim"} | ({} if c["sim"] == "mujoco" else dict(sim=c["sim"]))
            out.append(run)
        return out or [one]

    def complain(self, level, kind, where, text, fix=""):
        line = where if isinstance(where, int) or where is None else self.where.get(where)
        short, self.short = self.short, ""      # set just before complaining: the same thing in under ten words
        self.problems.append(Problem(level, kind, line, text, fix, short))

    def bad(self):
        return [p for p in self.problems if p.level == "error"]


def columns(task):
    """What can be read off a run of this job: name -> unit."""
    t = TASKS[task]({f[0]: f[2] for f in fields(task)})
    return {key: unit.split(" ")[0] for _, key, _, _, unit in t.checks()} | ALWAYS


def usual(task, settings):
    """The job's own idea of done, as (label, key, op, number, unit)."""
    full = {f[0]: f[2] for f in fields(task)} | settings
    return TASKS[task](full).checks()


def _near(word, options):
    close = difflib.get_close_matches(str(word), list(options), 1, 0.5)
    from .bodies import AWAY, GET
    if str(word) in AWAY:
        return f"Download the {AWAY[str(word)]} first: {GET} {word}"
    return f"Did you mean {close[0]}?" if close else "It can be: " + ", ".join(options) + "."


def read(text):
    """Text in, Job out. Never raises: what is wrong with the file is in job.problems."""
    job, section = Job(), None
    job.text = text.splitlines()
    for n, raw in enumerate(job.text, 1):
        body = raw.split("#")[0].rstrip()
        if not body.strip():
            continue
        inside = body[0] in " \t"
        body = body.strip()
        if not inside:
            m = re.fullmatch(r"([A-Za-z_]+)\s*:\s*(.*)", body)
            if not m:
                job.complain("error", "file", n, f"I can't read this line. A line looks like `body: panda` or starts a part like `settings:`.")
                section = None
                continue
            key, value = m[1].lower(), m[2].strip()
            if key in SECTIONS:
                section = key
                job.where[key] = n
                if key == "done":
                    job.done = []
                if value:
                    job.complain("error", "file", n, f"`{key}:` starts a part of the file. Put what belongs to it on the lines below, indented.")
                continue
            section = None
            if key in ("job", "name"):
                job.name = value
            elif key in ("body", "brain", "task"):
                options = dict(body=BODIES, brain=BRAINS, task=TASKS)[key]
                job.where[key] = n
                if value not in options:
                    fix = _near(value, options)
                    if key == "brain":
                        fix += " For your own brain, set ENGINE_BRAINS to the folder containing its trusted Python file."
                    job.complain("error", "file", n, f"There is no {key} called `{value}`.", fix)
                else:
                    setattr(job, key, value)
            elif key == "object":
                if key in job.where:
                    job.complain("error", "file", n, "Give the object line only once: a job has one part.")
                    continue
                job.where[key], job.asked, section = n, value, "object"       # settled below: the indented lines under it are its own numbers
            elif key in ("simulator", "sim"):
                job.where["simulator"] = n
                found = [k for k, v in SIMS.items() if value.lower() in (k, v["name"].lower())]
                if not found:
                    job.complain("error", "file", n, f"There is no simulator called `{value}` here.", _near(value.lower(), SIMS))
                else:
                    job.sim = found[0]
            elif key == "training":
                job.where[key] = n
                if not re.fullmatch(r"[A-Za-z0-9_.-]{1,60}", value):
                    job.complain("error", "file", n, "A training's name has letters, digits, dots or dashes, like `training: wide44-4975`.")
                else:
                    job.training = value
            elif key == "motors":
                if key in job.where:
                    job.complain("error", "file", n, "Give the motors line only once.")
                job.where[key], job.motors = n, value
            elif key == "sensors":
                if key in job.where:
                    job.complain("error", "file", n, "Give the sensors line only once.")
                job.where[key], job.sensors = n, [v.strip() for v in value.split(",") if v.strip()]
            elif key == "force":
                job.where[key] = n
                m = re.fullmatch(rf"({NUMBER})\s*(\S*)", value)
                if not m:
                    job.complain("error", "file", n, "The grip force looks like `force: 50 N`.")
                else:
                    job.asked_force = (float(m[1]), m[2])
            elif key == "seed":
                job.where[key] = n
                if not re.fullmatch(r"\d{1,6}", value):
                    job.complain("error", "file", n, f"The seed is `{value}`. It has to be a whole number from 0 to 999999.")
                else:
                    job.seed = int(value)
            else:
                job.extra[key] = (value, n)      # an answer to what the brain asks for, if it asks for this. Settled below
            continue
        if section is None:
            job.complain("error", "file", n, "This line is indented but doesn't belong to any part.", "Put it under `settings:`, `done:`, `never:` or `survive:`.")
        elif section == "object":
            # size: 38 mm, 36 to 40, measured, calipers on the bench        one number of somebody's own object
            m = re.fullmatch(r"([A-Za-z_]+)\s*:\s*(.+)", body)
            key = m and objects.ALSO.get(m[1].lower(), m[1].lower())
            if not m or key not in ("shape", "scan") and key not in objects.UNITS:
                job.complain("error", "file", n, "A line under `object:` gives one of its numbers, like `size: 38 mm, 36 to 40, measured, calipers on the bench`.",
                             "The lines are: shape (box or cylinder), size, depth, height, mass, grip, and scan for a scanned shape.")
            elif key in job.rows:
                job.complain("error", "file", n, f"`{key}` stands twice under `object:`. Give it once.")
            else:
                job.rows[key], job.where[f"object.{key}"] = m[2].strip(), n
        elif section == "settings":
            m = re.fullmatch(rf"([A-Za-z_]+)\s*:\s*({NUMBER})\s*(?:to|-|–|\.\.+)\s*({NUMBER})\s*(.*)", body)
            if m and section == "settings":      # a range: it belongs with what the job has to survive
                unit = f" {m[4]}" if m[4] else ""
                job.short = f"A range under settings: `{m[1]}` belongs under survive."
                job.complain("error", "file", n, f"`{m[1]}` is given as a range, {m[2]} to {m[3]}{unit}. Under `settings:` a setting has one value. A range says what the job has to survive, and belongs under `survive:`.",
                             f"Write one value here, for example `{m[1]}: {m[2]}{unit}`, and put `{m[1]}: {m[2]} to {m[3]}{unit}` under `survive:`.")
                continue
            m = re.fullmatch(rf"([A-Za-z_]+)\s*:\s*({NUMBER})\s*(.*)", body)      # a unit may have a space in it: N m/rad
            if not m:
                job.complain("error", "file", n, "A setting looks like `size: 40 mm`.")
                continue
            job.where[f"settings.{m[1]}"] = n
            job.settings[m[1]] = float(m[2])
            job.where[f"unit.{m[1]}"] = m[3]
        elif section == "believed":
            m = re.fullmatch(rf"([A-Za-z_]+)\s*:\s*({NUMBER})\s*(.*)", body)
            if not m:
                job.complain("error", "file", n, "A line under `believed:` looks like `size: 40 mm`: what the brain takes the setting to be.")
                continue
            job.where[f"believed.{m[1]}"] = n
            job.believed[m[1]] = float(m[2])
            job.where[f"unit.believed.{m[1]}"] = m[3]
        elif section == "misplaced":
            m = re.fullmatch(rf"([A-Za-z_]+)\s*:\s*({NUMBER})\s*,\s*({NUMBER})\s*,\s*({NUMBER})\s*mm", body)
            try:
                job.misplaced.update(moved({m[1]: [float(m[2]), float(m[3]), float(m[4])]}) if m else {})
                issue = "" if m else "A line under `misplaced:` looks like `top: 10, 0, 0 mm`: how far that camera sits to the right, up and back in its own picture."
            except ValueError as e:
                issue = str(e)
            if issue:
                job.complain("error", "file", n, issue)
        elif section == "never" and body.lower() in DROP:
            job.where[f"never.{len(job.never)}"] = n
            job.never.append(("drops", ">", 0.0, ""))
        elif section in ("done", "never"):
            m = re.fullmatch(rf"([A-Za-z_]+)\s*(<=|>=|<|>)\s*({NUMBER})\s*(\S*)", body)
            if not m:
                job.complain("error", "file", n, f"A line under `{section}:` looks like `off <= 61 mm`.")
                continue
            rows = job.done if section == "done" else job.never
            job.where[f"{section}.{len(rows)}"] = n
            rows.append((m[1], m[2], float(m[3]), m[4]))
        elif section == "cases":
            # far 3: shift=-95 mm, seed=3        the name is free, everything not named stays as under settings
            # assumed: believed.size=40 mm, simulator=drake        what the brain believes in this run, and which simulator runs it
            name, _, rest = body.rpartition(":")
            words = [w.strip() for w in rest.split(",")]
            sims = [m for w in words if (m := re.fullmatch(r"(?:simulator|sim)\s*=\s*(\S.*)", w, re.I))]
            minds = [m for w in words if (m := re.fullmatch(rf"believed(?:\.|\s+)([A-Za-z_]+)\s*=\s*({NUMBER})\s*(.*)", w, re.I))]
            pairs = [re.fullmatch(rf"([A-Za-z_]+)\s*=\s*({NUMBER})\s*(.*)", w) for w in words if not re.match(r"(simulator|sim|believed)\b", w, re.I)]
            keys, held = [m[1] for m in pairs if m], [m[1] for m in minds]
            if not all(pairs) or len(set(keys)) < len(keys) or len(set(held)) < len(held) or len(sims) > 1 or len(sims) + len(minds) + len(pairs) != len(words):
                job.complain("error", "file", n, "A line under `cases:` looks like `far 3: shift=-95 mm, seed=3`: a name, then what is different in this run, each thing once.",
                             "What the brain believes in this run is written `believed.size=40 mm`, the simulator `simulator=drake`.")
                continue
            found = {m[1]: float(m[2]) for m in pairs}
            seed = found.pop("seed", None)
            if seed is not None and (seed != int(seed) or not 0 <= seed < 10 ** 6):
                job.complain("error", "file", n, "`seed` must be a whole number from 0 to 999999.")
                continue
            job.where[f"cases.{len(job.cases)}"] = n
            job.cases.append(dict(name=name.strip() or f"case {len(job.cases) + 1}", settings=found, seed=None if seed is None else int(seed), units={m[1]: m[3] for m in pairs if m[1] != "seed"},
                                  believed={m[1]: float(m[2]) for m in minds}, minds={m[1]: m[3] for m in minds}, sim=sims[0][1].strip() if sims else None))
        elif section == "survive" and re.match(r"one\s+at\s+a\s+time\b", body, re.I):
            # one at a time: friction, weight, size by 10 20 30 percent
            # one at a time, unknown to the brain: size by 10 percent       (the world changes, the brain goes on with the job's own value)
            m = re.fullmatch(rf"one\s+at\s+a\s+time(\s*,?\s*unknown\s+to\s+the\s+brain)?\s*:\s*(.+?)\s+by\s+((?:[+-]?\s*{NUMBER}[\s,]*)+)\s*(?:percent|per\s+cent|%)", body, re.I)
            job.where["single"] = n
            if not m:
                job.short = "Can't read the `one at a time` line."
                job.complain("error", "file", n, "A line for one setting at a time looks like `one at a time: grip, mass, size by 10 20 30 percent`.",
                             "Name the settings, then `by`, the steps and `percent`. If the brain is not to know of the change: `one at a time, unknown to the brain: ...`.")
                continue
            names = [w.strip() for w in re.split(r"\s*,\s*|\s+and\s+", m[2]) if w.strip()]
            steps = [(s[0] in "+-", float(s.replace(" ", ""))) for s in re.findall(rf"[+-]?\s*{NUMBER}", m[3])]
            job.single = dict(names=names, written=steps, unknown=bool(m[1]))
        elif section == "survive" and (c := re.fullmatch(rf"misplaced\s+([A-Za-z_]+)\s+(right|up|back)\s*:\s*({NUMBER})\s*to\s*({NUMBER})\s*(.*)", body, re.I)):
            # misplaced top right: 0 to 20 mm        how far that camera may sit that way from where the brain takes it to be
            key = f"misplaced.{c[1].lower()}.{c[2].lower()}"
            job.where[f"survive.{key}"], job.where[f"unit.survive.{key}"], job.survive[key] = n, c[5], (float(c[3]), float(c[4]))
        elif section == "survive":
            m = re.fullmatch(rf"([A-Za-z_]+)\s*:\s*({NUMBER})\s*(?:to\s*({NUMBER}))?\s*(.*)", body)
            if not m:
                job.complain("error", "file", n, "A line under `survive:` looks like `shift: -60 to 60 mm` or `seeds: 5`.")
                continue
            if m[1] in ("seeds", "runs"):
                job.where["seeds"] = n
                if m[3] or float(m[2]) != int(float(m[2])) or not 1 <= float(m[2]) <= 200:
                    job.complain("error", "file", n, f"`{m[1]}` is how many attempts to make: a whole number from 1 to 200.")
                else:
                    job.seeds = int(float(m[2]))
                continue
            if m[3] is None:
                job.complain("error", "file", n, f"`{m[1]}` needs a low and a high, like `{m[1]}: {m[2]} to {m[2]}`.")
                continue
            job.where[f"survive.{m[1]}"] = n
            job.where[f"unit.survive.{m[1]}"] = m[4]
            job.survive[m[1]] = (float(m[2]), float(m[3]))
    if job.done == []:
        job.done = None     # a `done:` part with nothing written in it means the job's usual checks
    _settle(job)
    return job


def _settle(job):
    """Does the file make sense on its own: everything named exists and every number is inside its limits."""
    for key in ("body", "brain", "task"):
        if key not in job.where:
            job.complain("error", "file", None, f"The file doesn't say which {key} to use.", f"Add a line like `{key}: {next(iter(dict(body=BODIES, brain=BRAINS, task=TASKS)[key]))}`.")
    asks = {key: label for key, label, _ in BRAINS[job.brain]["ask"]} if job.brain else {}
    for key, (value, n) in job.extra.items():
        if key in asks and len(value) <= 300:
            job.told[key], job.where[key] = value, n
        elif key in asks:
            job.complain("error", "file", n, f"{asks[key]} is {len(value)} characters long. It can be 300 at most.")
        else:
            more = f" The brain `{job.brain}` also takes: {', '.join(asks)}." if asks else ""
            job.complain("error", "file", n, f"I don't know what `{key}` is.", _near(key, HEAD + SECTIONS + tuple(asks)) + more)
    if job.brain and job.told:       # the answers left out are the ones the brain starts with
        job.told = {key: job.told.get(key, start) for key, _, start in BRAINS[job.brain]["ask"]}
    if job.training and job.brain and "pairs" not in BRAINS[job.brain]:
        job.complain("error", "file", "training", f"{BRAINS[job.brain]['name']} has no trainings to choose from.", "Leave out the training line, or pick a robot model as the brain.")
        job.training = None
    if job.body and job.motors is not None:
        if issue := motors.problem(job.body, job.sim, job.motors):
            job.complain("error", "file", "motors", issue)
        else:
            job.complain("warning", "unknown", "motors", "Maker drive limits selected. The usual physical checks were measured with model limits and do not apply.")
    if job.body and job.sensors:
        if issue := sensors.problem(job.body, job.sim, job.sensors, BODIES):
            job.complain("error", "file", "sensors", issue, "The products are listed in engine/sensors/README.md.")
            job.sensors = []
        elif puck := next((sensors.CATALOGUE[k] for k in job.sensors if sensors.CATALOGUE[k]["sort"] == "force" and sensors.CATALOGUE[k]["jig"]["height_mm"]), None):
            job.puck = puck["key"]
            job.short = f"No grip check with a sensor between hand and arm: it makes the tool {puck['jig']['height_mm']:g} mm longer."
            job.complain("warning", "unknown", "sensors", f"The {puck['maker']} {puck['model']} sits between flange and gripper and makes the tool {puck['jig']['height_mm']:g} mm longer. The usual physical checks were measured without it and do not apply.")
    _force(job)
    sim, at = SIMS[job.sim], "simulator"
    if job.body and sim.get("arms") and job.body not in sim["arms"]:
        job.complain("error", "file", at, f"{sim['name']} can't run the {BODIES[job.body]['name']} yet.", f"It runs: {', '.join(sim['arms'])}. Or write `simulator: mujoco`.")
    if job.task and sim.get("jobs") and job.task not in sim["jobs"]:
        job.complain("error", "file", at, f"{sim['name']} can't run the job `{job.task}` yet.", "Write `simulator: mujoco`, or pick another job.")
    if job.task is None:
        return
    known = {f[0]: f for f in fields(job.task)}
    if "object" in job.where:
        _thing(job)
    if job.object:
        whole = job.thing
        took = {key: field for key, field in whole["fields"].items() if key in known and key not in job.settings}
        job.called = whole["name"]
        if whole["shape"] is not None and "shape" in known and "shape" not in job.settings:
            job.settings["shape"] = whole["shape"]       # a can is a cylinder: the object is a thing, not a width
        if not took:
            job.complain("error", "file", "object", f"The job `{job.task}` has nothing an object's width, weight or friction could be put on.", "Leave the object out, or use it with `task: tray` or `task: stack`.")
        for key, field in took.items():
            _, label, default, low, high, step, unit = known[key]
            job.settings[key], job.sourced[key], job.where[f"settings.{key}"] = field["value"], field, job.where["object"]
            if not low <= field["value"] <= high:
                job.outside[key] = (label, field["value"], low, high, unit)
            elif key not in job.survive and field["low"] < field["high"]:      # one reading has no range: nothing to vary
                job.survive[key] = (max(low, field["low"]), min(high, field["high"]))
    for key in list(job.settings):
        if key not in known:
            job.complain("error", "file", f"settings.{key}", f"The job `{job.task}` has no setting called `{key}`.", _near(key, known))
            del job.settings[key]
            continue
        _, label, default, low, high, step, unit = known[key]
        value, at = job.settings[key], f"settings.{key}"
        if _unit(job, at, key, job.where.get(f"unit.{key}", ""), unit):
            continue
        if not low <= value <= high and key not in job.outside:
            _outside(job, at, label, value, low, high, unit)
    for key, (a, b) in list(job.survive.items()):
        at = f"survive.{key}"
        if m := re.fullmatch(r"misplaced\.([a-z_]+)\.(right|up|back)", key):
            # A camera out of place, over a range. Only for a camera the brain looks through: moving another changes nothing.
            from . import uses
            from .eyes import REACH
            name, said = m[1], None
            if name not in REACH:
                said = (f"There is no camera called `{name}`.", "There are: " + ", ".join(REACH) + ".")
            elif job.where.get(f"unit.survive.{key}", "") not in ("", "mm"):
                said = (f"How far a camera is out of place is given in mm, not in {job.where[f'unit.survive.{key}']}.", "")
            elif a > b:
                said = (f"The range for the {name} camera runs backwards: {a:g} to {b:g}.", f"Write `misplaced {name} {m[2]}: {b:g} to {a:g} mm`.")
            elif max(abs(a), abs(b)) > REACH[name]:
                said = (f"The {name} camera can be out of place by at most {REACH[name]} mm either way, and the range asked for is {a:g} to {b:g} mm.", "")
            elif job.brain and not uses.looks(job.brain, name):
                looks = uses.takes(job.brain)["cameras"]
                said = (f"This brain does not look through the {name.replace('_', ' ')} camera, so moving it changes nothing.",
                        f"It looks through: {', '.join(looks)}." if looks else "It looks through no camera. For a brain that is told positions the matching settings are blur and shake, the position error.")
            if said:
                job.complain("error", "file", at, *said)
                del job.survive[key]
            continue
        if key not in known:
            job.complain("error", "file", at, f"The job `{job.task}` has no setting called `{key}` to vary.", _near(key, known))
            del job.survive[key]
            continue
        _, label, default, low, high, step, unit = known[key]
        _unit(job, at, key, job.where.get(f"unit.survive.{key}", ""), unit)
        if a > b:
            job.complain("error", "file", at, f"The range for {label.lower()} runs backwards: {a:g} to {b:g}.", f"Write `{key}: {b:g} to {a:g}`.")
        for value in (a, b):
            if not low <= value <= high:
                _outside(job, at, label, value, low, high, unit)
    own = {f[0] for f in TASKS[job.task].FIELDS}       # the job's own settings: where a thing stands the brain sees or doesn't, that is not a belief
    for key in list(job.believed):
        at = f"believed.{key}"
        if key not in own:
            job.short = f"A brain can't believe something else about `{key}`."
            job.complain("error", "file", at, f"`{key}` is not one of the job's own settings, so the brain has no number for it to get wrong." if key in known else f"The job `{job.task}` has no setting called `{key}`.",
                         "It can be: " + ", ".join(f"{k} ({known[k][1].lower()})" for k in known if k in own) + ".")
            del job.believed[key]
            continue
        _, label, default, low, high, step, unit = known[key]
        value = job.believed[key]
        if _unit(job, at, key, job.where.get(f"unit.believed.{key}", ""), unit):
            del job.believed[key]
        elif not low <= value <= high:
            _outside(job, at, label + ", as the brain believes it,", value, low, high, unit)
            del job.believed[key]
        else:
            # Kept for the lines under `cases:` even where it is the file's own value: "the brain believes the usual 0.5
            # turns" over cases of 0.4 to 0.7 turns is a belief in every case but one. Until 30 December 2026 it was
            # dropped here, before the cases, and every case ran with the brain knowing the truth.
            job.assumed[key] = value
            if value == job.settings.get(key, default):
                del job.believed[key]       # what is true is not a belief worth naming (as in run.clean)
    for i, c in enumerate(job.cases):
        at = f"cases.{i}"
        for key, value in list(c["settings"].items()):
            if key not in known:
                job.complain("error", "file", at, f"The job `{job.task}` has no setting `{key}`.", "It has: " + ", ".join(f"{k} ({f[1].lower()})" for k, f in known.items()) + ".")
                del c["settings"][key]
                continue
            _, label, _, low, high, _, unit = known[key]
            if _unit(job, at, key, c["units"].get(key, ""), unit) or not low <= value <= high and not _outside(job, at, label, value, low, high, unit):
                del c["settings"][key]
        for key, value in list(c["believed"].items()):       # the same rules as for the file's own part `believed:`
            if key not in own:
                job.short = f"A brain can't believe something else about `{key}`."
                job.complain("error", "file", at, f"`{key}` is not one of the job's own settings, so the brain has no number for it to get wrong." if key in known else f"The job `{job.task}` has no setting called `{key}`.",
                             "It can be: " + ", ".join(f"{k} ({known[k][1].lower()})" for k in known if k in own) + ".")
                del c["believed"][key]
                continue
            _, label, _, low, high, _, unit = known[key]
            if _unit(job, at, key, c["minds"].get(key, ""), unit) or not low <= value <= high and not _outside(job, at, label + ", as the brain believes it,", value, low, high, unit):
                del c["believed"][key]
        if c["sim"]:
            found = [k for k, v in SIMS.items() if c["sim"].lower() in (k, v["name"].lower())]
            if not found:
                job.complain("error", "file", at, f"There is no simulator called `{c['sim']}` here.", _near(c["sim"].lower(), SIMS))
            elif job.body and SIMS[found[0]].get("arms") and job.body not in SIMS[found[0]]["arms"]:
                job.complain("error", "file", at, f"{SIMS[found[0]]['name']} can't run the {BODIES[job.body]['name']} yet.", f"It runs: {', '.join(SIMS[found[0]]['arms'])}.")
            elif SIMS[found[0]].get("jobs") and job.task not in SIMS[found[0]]["jobs"]:
                job.complain("error", "file", at, f"{SIMS[found[0]]['name']} can't run the job `{job.task}` yet.", "Take the simulator out of this line, or pick another job.")
            c["sim"] = found[0] if found else None
        del c["units"], c["minds"]
    if job.single:
        _single(job, known)
        if job.single.get("unknown"):
            for key in [k for k in job.single["keys"] if k not in own]:
                job.short = f"`{key}` can't be unknown to the brain."
                job.complain("error", "file", "single", f"{known[key][1]} is not one of the job's own settings, so the brain has no number for it to keep.",
                             "Leave it out of this line, or take out `unknown to the brain`.")
            job.single["keys"] = [k for k in job.single["keys"] if k in own]
    can = columns(job.task)
    for part, rows in (("done", job.done or []), ("never", job.never)):
        for i, (key, op, limit, unit) in enumerate(rows):
            at = f"{part}.{i}"
            if key not in can:
                job.complain("error", "file", at, f"A run of `{job.task}` doesn't record anything called `{key}`.", "It records: " + ", ".join(f"{k} ({u})" if u else k for k, u in can.items()) + ".")
            elif unit and unit != can[key]:
                job.complain("error", "file", at, f"`{key}` is recorded in {can[key] or 'plain numbers'}, not {unit}.", f"Write the limit in {can[key]}." if can[key] else "Leave the unit off.")
            elif part == "done" and op in ("<", ">"):
                job.complain("error", "file", at, f"Under `done:` use <= or >=.", f"Write `{key} {op}= {limit:g}`.")
            elif part == "never" and op in ("<=", ">="):
                job.complain("error", "file", at, f"Under `never:` use < or >.", f"Write `{key} {op[0]} {limit:g}`.")


def _single(job, known):
    """`one at a time: friction, weight by 10 20 30 percent`: which settings, and which steps. A step without a sign goes
    both ways. The percent is of the job's own value for that setting, so the job as written is the control."""
    keys, steps = [], []
    for word in job.single["names"]:
        found = [word.lower()] if word.lower() in known else [k for k, f in known.items() if re.search(rf"\b{re.escape(word)}\b", f[1], re.I)]
        last = [k for k in found if known[k][1].lower().split()[-1] == word.lower()]       # "weight" is the block's weight, not "weight off centre"
        found = last if len(found) > 1 and len(last) == 1 else found
        if len(found) != 1:
            job.short = f"No one setting called `{word}`."
            job.complain("error", "file", "single", f"`{word}` names {'more than one setting' if found else 'no setting'} of the job `{job.task}`.",
                         "Write one of: " + ", ".join(f"{k} ({known[k][1].lower()})" for k in (found or known)) + ".")
            continue
        key, = found
        value = job.settings.get(key, known[key][2])
        if key in ONOFF or not value:
            job.short = f"`{key}` can't be varied in percent."
            job.complain("error", "file", "single", f"{known[key][1]} is {value:g} in this job, and a percent of that changes nothing." if key not in ONOFF else f"{known[key][1]} is on or off, so it has no percent.",
                         "Take it out of this line." if key in ONOFF else f"Give it a range of its own, like `{key}: {known[key][3]:g} to {known[key][4]:g} {known[key][6]}`.".replace(" `.", "`."))
            continue
        if key not in keys:
            keys.append(key)
    for signed, percent in job.single["written"]:
        for p in ([percent] if signed else [-percent, percent]):
            if p and p not in steps:
                steps.append(p)
    if not steps:
        job.short = "No steps for `one at a time`."
        job.complain("error", "file", "single", "The steps are all 0 percent, which is the job as written.", "Write steps like `by 10 20 30 percent`.")
    job.single.update(keys=keys, steps=sorted(steps))


def _force(job):
    """The grip force as written against what this gripper's maker allows."""
    asked = getattr(job, "asked_force", None)
    if not asked or not job.body:
        return
    (value, unit), known, name = asked, grip_force(job.body), BODIES[job.body]["name"]
    if not known or "low" not in known:
        job.short = "This gripper's force can't be set."
        return job.complain("error", "file", "force", f"The grip force of the {name} can't be changed" + (f": {known['source']}." if known else ": none is set for this hand."), "Take this line out.")
    if unit not in ("N", ""):
        job.short = f"Wrong unit: {unit}, should be N."
        return job.complain("error", "file", "force", f"The grip force is given in {unit}, but it is set in N.", "Write it in N.")
    low, high = known["low"], known["high"]
    if not low <= value <= high:
        over = value - high if value > high else low - value
        job.short = f"Grip force {value:g} N: the maker allows {low:g} to {high:g}."
        return job.complain("error", "range", "force", f"The grip force is {value:g} N. The {name}'s gripper can be set from {low:g} to {high:g} N ({known['source'].split(':')[0]}), so it is {over:g} N too {'high' if value > high else 'low'}.",
                            f"Make it {high if value > high else low:g} N or {'less' if value > high else 'more'}.")
    job.force = None if value == known["now"] else round(value, 1)       # the usual force is not a change (as in run.clean)


def _unit(job, at, key, got, unit):
    if got and got != unit:
        job.short = f"Wrong unit: {got}, should be {unit}." if unit else f"No unit wanted here, not {got}."
        job.complain("error", "file", at, f"`{key}` is given in {got}, but it is set in {unit or 'plain numbers'}.", f"Write it in {unit}." if unit else "Leave the unit off.")
        return True


def _thing(job):
    """Settle the object line. With lines under it the object is somebody's own, and every line is checked (objects.own).
    Without, it is the library's, by its key or by the name people use. A name that is neither is an error: it is never
    taken for a library entry, and never run as some cube with that name."""
    name, at = " ".join(job.asked.split()), job.where["object"]
    known = objects.find(name)
    if not job.rows:
        if known:
            job.object, job.thing = known, objects.thing(known)
        else:
            called = [objects.thing(k)["name"] for k in objects.names()]
            job.short = f"No object called `{name}`, and no numbers under it."
            job.complain("error", "file", at, f"There is no object called `{name}` in the library, and the file gives no numbers for it.",
                         _near(name, objects.names() + called) + " Or give its own numbers on the lines below it, indented: shape, size, mass and grip, each with `measured`, `published` or `guessed`.")
        return
    if known:
        job.short = f"The library has a `{objects.thing(known)['name']}` already."
        job.complain("error", "file", at, f"The library already has an object called `{objects.thing(known)['name']}`, with numbers of its own, and this file gives other numbers under the same name.",
                     "Give yours another name, or take the lines under it out to use the library's.")
        return
    fields, unread = {}, set()
    for key in objects.UNITS:
        if key in job.rows:
            fields[key] = objects.read_line(key, job.rows[key])
            if isinstance(fields[key], str):
                job.complain("error", "file", job.where[f"object.{key}"], fields.pop(key))
                unread.add(key)
    whole, errors = objects.own(name, job.rows.get("shape", "").lower() or None, fields, job.rows.get("scan"))
    if whole and whole.get("scan"):
        # A scan that is not kept here would run as the box around it and say nothing: the file says so on its own line.
        from . import scans
        known_scans = scans.names()
        if whole["scan"] not in known_scans:
            job.short = f"No scan called `{whole['scan']}`."
            job.complain("error", "file", job.where.get("object.scan", at), f"There is no scanned shape with the key `{whole['scan']}` here.", _near(whole["scan"], list(known_scans)))
            whole = None
    for key, said in errors.items():
        if key in unread:
            continue        # said already, with the line as it stands
        if key == "shape" and "shape" not in job.rows:
            said = "Say whether it is a box or a cylinder, on a line `shape: box` under the object."
        job.complain("error", "file", job.where.get(f"object.{key}", at), said)
    if whole and not unread:
        job.object, job.thing = whole["name"], whole


def _outside(job, at, label, value, low, high, unit):
    u = f" {unit}" if unit else ""
    over = value - high if value > high else low - value
    job.short = f"{label} {value:g}{u}: the job takes {low:g} to {high:g}."
    job.complain("error", "range", at, f"{label} is {value:g}{u}. This job takes {low:g} to {high:g}{u}, so it is {over:g}{u} too {'high' if value > high else 'low'}.",
                 f"Make it {high if value > high else low:g}{u} or {'less' if value > high else 'more'}.")


def write(config, name="", survive=None, seeds=1, done=None, never=(), cases=(), assumed=None):
    """A job file for one choice of body, brain, task and settings. cases: exact runs, dict(name, settings, seed).
    assumed: what the brain believes for every one of those runs (a read job's `assumed`), which can be the file's own
    value; without it only config["believed"] is written, what the brain has wrong in the job itself."""
    task = config["task"]
    given = config.get("settings") or {}
    out = [f"# {TASKS[task].name}. {BODIES[config['body']]['name']}, brain: {BRAINS[config['brain']]['name']}."]
    if name:
        out.append(f"job: {name}")
    out += ["", f"body: {config['body']}"]
    if "motors" in config:
        out.append(f"motors: {config['motors']}")
    if config.get("sensors"):
        out.append(f"sensors: {', '.join(config['sensors'])}")
    grip = grip_force(config["body"])
    if grip and "low" in grip:      # a force the maker lets you set: the line is always there, so the file says what the run used
        out += _tidy([(f"force: {config.get('force') or grip['now']:g} N", f"Grip force per side on a 40 mm block. Usual {grip['now']:g} N. {grip['source']}")])
    out += [f"brain: {config['brain']}"] + ([f"training: {config['training']}"] if config.get("training") else [])
    said = config.get("told") or {}
    out += _tidy([(f"{key}: {said.get(key, start)}".rstrip(), label) for key, label, start in BRAINS[config["brain"]]["ask"]])
    sim = config.get("sim", "mujoco")
    out += [f"task: {task}"]
    # The part by its name: the library's thing as one line, somebody's saved thing with its numbers under it. Its
    # settings then come from that line, and only what was changed since stands under settings. A name that is neither
    # is kept as a remark: the file never makes a library entry of it.
    called, has = config.get("object"), {}
    whole = called and (objects.thing(objects.find(called)) if objects.find(called) else next((t for t in objects.saved() if t["name"].lower() == called.lower()), None))
    if whole and whole.get("yours"):
        out += objects.lines(whole)
    elif whole:
        out += _tidy([(f"object: {whole['name']}", "from the object library: its sizes, weight and friction, each with where it is from")])
    elif called:
        out.append(f"# The part is called {called}. It is not in the object library, so its numbers stand under settings.")
    if whole:
        has = dict({} if whole["shape"] is None else dict(shape=whole["shape"]), **{k: f["value"] for k, f in whole["fields"].items()})
    out += [f"simulator: {sim}", f"seed: {config.get('seed', 0)}", "", "settings:"]
    rows, shaped = [], any(f[0] == "shape" for f in fields(task))
    for key, label, default, low, high, step, unit in fields(task):
        if key in has and given.get(key, has[key]) == has[key]:
            continue        # the object's own number
        ways = getattr(TASKS[task], "CHOICES", {}).get(key)       # one of several ways: the number stands in the file, so what each number means stands beside it
        named = ": " + "; ".join(f"{n} {name}" for n, name in enumerate(ways)) if ways else ""
        rows.append((f"  {key}: {given.get(key, default):g} {unit}".rstrip(), label + named + (HINT.get(key, "") if shaped else "")))
    full = {f[0]: given.get(f[0], has.get(f[0], f[2])) for f in fields(task)}
    out += _tidy(rows)
    minds = {**(assumed or {}), **(config.get("believed") or {})}
    if minds:      # what the brain takes a setting to be, where the world has another number
        units = {f[0]: (f[6], f[1]) for f in fields(task)}
        out += ["", "believed:"] + _tidy([(f"  {key}: {value:g} {units[key][0]}".rstrip(), f"{units[key][1]}, as the brain has it") for key, value in minds.items()])
    if config.get("misplaced"):
        out += ["", "misplaced:"] + _tidy([(f"  {name}: " + ", ".join(f"{v:g}" for v in off) + " mm", f"how far the {name.replace('_', ' ')} camera sits to the right, up and back in its picture; the brain isn't told") for name, off in config["misplaced"].items()])
    # What counts as done. The job's usual checks are shown as comments, so the file reads whole and still
    # follows the job when its checks change. Lines written here without the # replace them.
    theirs = [(key, op, limit, unit.split(" ")[0], label) for label, key, op, limit, unit in usual(task, full)]
    line = lambda key, op, limit, unit: f"{key} {op} {limit:g} {'' if unit == 'contacts' else unit}".rstrip()
    out += ["", "done:"]
    if done is None:
        out += ["  # the job's usual checks. Write your own lines here to replace them."]
        out += _tidy([("  # " + line(k, op, l, u), lab) for k, op, l, u, lab in theirs if op != "never >"], "  ")
    else:
        out += _tidy([("  " + line(k, op, l, u), lab) for k, op, l, u, lab in done])
    out += ["", "never:"]
    mine = _tidy([("  " + line(*n[:4]), n[4] if len(n) > 4 else "") for n in never])
    out += _tidy([("  # " + line(k, ">", l, u), lab) for k, op, l, u, lab in theirs if op == "never >"], "  ") + mine or ["  # nothing listed. For example:   drop    (dropping the thing and picking it up again then counts as failed)"]
    out += ["", "survive:"]
    units = {f[0]: (f[6], f[1]) for f in fields(task)}
    if not survive:     # nothing is assumed: a saved choice only has to do what it says
        out += ["  # nothing listed. For example:   shift: -60 to 60 mm"]
    spot = lambda key: re.fullmatch(r"misplaced\.([a-z_]+)\.(right|up|back)", key)
    rows = [(f"  misplaced {spot(key)[1]} {spot(key)[2]}: {a:g} to {b:g} mm", f"how far the {spot(key)[1].replace('_', ' ')} camera may sit that way from where the brain takes it to be") if spot(key)
            else (f"  {key}: {a:g} to {b:g} {units[key][0]}".rstrip(), units[key][1]) for key, (a, b) in (survive or {}).items()]
    rows.append((f"  seeds: {seeds}", "attempts. The seed only changes a run where chance comes in: camera errors, a model that samples"))
    out += _tidy(rows)
    if cases:
        out += ["", "cases:"]
        for c in cases:
            said = [f"{k}={v:g}{' ' + units[k][0] if units[k][0] else ''}" for k, v in c["settings"].items()] + ([] if c.get("seed") is None else [f"seed={c['seed']}"])
            said += [f"believed.{k}={v:g}{' ' + units[k][0] if units[k][0] else ''}" for k, v in (c.get("believed") or {}).items()] + ([f"simulator={c['sim']}"] if c.get("sim") else [])
            out.append(f"  {c['name']}: " + ", ".join(said))
    return "\n".join(out) + "\n"


def _tidy(rows, mark="#"):
    wide = max((len(a) for a, _ in rows), default=0)
    return [f"{a:<{wide}}   {mark} {b}".rstrip() if b else a for a, b in rows]
