"""Write the controller reference with python -m engine.task_pages. No robot models or runs needed."""
import argparse
import os
from pathlib import Path

if __name__ == "__main__":
    os.environ["ENGINE_DRAFTS"] = "1"  # include unfinished tasks in their own section, only in this process

from . import job
from .bodies import BODIES, HANDS, spots
from .run import TICK, clean
from .tasks import COMMON, TASKS

FOLDER = Path(__file__).parent / "task-pages"

# The task gives the names and coordinates. Explain where each origin is on the object.
# Match by name, so a new or renamed reading needs a description before the pages can be rebuilt.
JAR = dict(jar="Point on the jar axis where the lid starts. It follows the jar even after the lid comes off")
BOARD = "Centre of the underside of the board"
POINTS = {
    "battery": dict(cell="Midpoint between the ends, including the button", holder="Desired midpoint of the seated cell"),
    "bolt": dict(plate="Fixed grip point at the knob’s starting position"),
    "button": dict(button="Top of the housing under the centre of the moving cap"),
    "cap": dict(cap="Centre of the orange grip", bottle="Centre of the mouth at the top of the neck"),
    "carry": dict(tray="Centre of the tray base", mat="Centre of the green mat"),
    "clamp": dict(clamp="Centre of the hinge", board="Middle of the edge that faces the robot"),
    "crank": dict(stand="Shaft axis at the height of the handle centre"),
    "cups": {colour: f"Centre of the {colour} cup at the grip band around its rim" for colour in ("blue", "orange", "green")},
    "door": dict(cupboard="Hinge axis at table level"),
    "drawer": dict(drawer="Fixed point at table level under the closed drawer front", handle="Middle of the handle's bar",
                   slider="Point under the moving front at table level"),
    "dustpan": dict(brush="Centre of the orange grip", pan="Middle of the front edge of the pan floor at its underside"),
    "handover": dict(block="Centre of the block", mark="Centre of the green pad"),
    "jar": JAR,
    "key": dict(key="Centre of the orange grip", lock="Centre of the slot entrance"),
    "knob": dict(dial="Fixed centre of the dial at grip height"),
    "lever": dict(base="Centre of the pivot"),
    "lid": dict(lid="Grip point on the axis of the orange knob", pot="Centre of the rim plane"),
    "loosejar": JAR,
    "mug": dict(mug="Centre of the cup body, excluding the handle", rack="Root of the peg on its axis"),
    "nut": dict(nut="Centre of the hex nut", bolt="Centre of the seating face at the foot of the bolt"),
    "peg": dict(peg="Centre of the peg", hole="Centre of the opening at the top face"),
    "plug": dict(plug="Centre of the orange grip", socket="Midpoint between the holes at the top face",
                 stripe="Base of the stripe on the socket face"),
    "pour": dict(jug="Grip point on the handle", bowl="Centre of the bowl footprint at table level"),
    "push": dict(block="Geometric centre of the part", mark="Centre of the cross at table level"),
    "pushturn": dict(bottle="Fixed centre of the cap before pressing"),
    "rack": dict(plate="Centre of the plate", rack="Middle of the slot on the rack floor"),
    "scoop": dict(scoop="Grip point on the handle", tub="Centre of the tub footprint at table level",
                  bowl="Centre of the bowl footprint at table level"),
    "sequence": dict(panel="Top of the panel under the blue button"),
    "shelf": dict(book="Centre of the book", shelf="Centre of the gap on the shelf surface"),
    "stack": dict(block="Centre of the orange block", base="Centre of the blue block"),
    "switch": dict(switch="Centre of the rocker pivot"),
    "table": dict(mug="Centre of the mug body, excluding the handle", fork="Grip point along the fork handle", knife="Grip point along the knife handle"),
    "tray": dict(block="Geometric centre of the part", tray="Centre of the tray base, halfway through its thickness"),
    "wipe": dict(sponge="Centre of the yellow grip", patch="Centre of the rectangle at table level"),
}


def coordinates(point):
    return "(" + ", ".join(f"{v:g}" for v in point) + ")"


def readings(key, task):
    points = task.usual()
    if key == "sort":
        labels = {name: f"Centre of the {colour} block" for name, colour, *_ in task.blocks()}
        labels.update({name: f"Centre of the {name} tray base" for name in task.TRAYS})
    else:
        labels = POINTS[key]
    if labels.keys() != points.keys():
        raise ValueError(f"Update the descriptions for {key}: {labels.keys() ^ points.keys()}")
    return [f'| `now.seen["{name}"]` | {labels[name]} | `{coordinates(point)}` |' for name, point in points.items()]


# Name the target a controller should use. Fixed destinations come from the task itself.
GOALS = {
    "battery": 'Line up `cell` with `holder`, button towards +x. Compress the spring at the −x end before lowering the button.',
    "bolt": 'Slide the knob along +x from `plate`. The reading stays put as the bolt moves.',
    "button": 'Press straight down over `button` by `travel` mm from first contact. The sensor reports the housing.',
    "cap": 'Centre the cap over `bottle` and press down along the neck.',
    "carry": 'Centre `tray` over `mat` and lower both ends together. There is no separate reading for the ball.',
    "clamp": 'Push the open jaws over the edge at `board` along +x, one on each side along y.',
    "crank": 'The handle starts and finishes `radius` mm along +x from `stand`. Turn towards +y.',
    "cups": 'Line up the rim centres in x and y. Lower orange into blue, then green into orange.',
    "door": 'Use `cupboard` as the hinge. Swing the knob towards −x until the door runs along −y from the hinge.',
    "drawer": 'Pull towards −x. Measure opening in metres with `now.seen["drawer"][0] - now.seen["slider"][0]`.',
    "dustpan": 'Sweep along +y past `pan`. Keep the pan flat. There are no individual crumb readings.',
    "handover": 'Pass the block in midair, then centre it on `mark` with its long side along y.',
    "key": 'Align the blade with `lock` and turn around the vertical axis by `turn` degrees.',
    "knob": 'Turn about `dial` from +x towards +y by `angle` degrees. The mark has no separate reading.',
    "lever": 'Pull towards −x about `base` through `swing` degrees to the opposite stop.',
    "lid": 'Align the knob with `pot` in x and y and lower the lip inside the rim.',
    "mug": 'The peg extends from `rack` along its local −y direction for `length` mm. Use `self.task.YAW` for the rack angle in radians.',
    "nut": ('The bolt moves half the shift in the opposite direction. Only the nut gets knocked. '
            'Centre the nut over the bolt, then lower its centre to 16 mm plus one pitch above the seat. '
            'Turn clockwise in three strokes, opening and resetting the wrist between strokes. '
            'On the standard starts the xArm 7 missed twice when its last grip pushed the nut just beyond '
            'the assumed 1 mm of vertical play. Hold your nut against each side of the thread in turn '
            'without rotating it and measure the change in height with calipers. See [the model and limits](../NUT.md).'),
    "peg": 'Centre the lower end over `hole` and insert it by `depth` mm.',
    "plug": 'Aim at `socket`. The vector `now.seen["stripe"] - now.seen["socket"]` gives the direction of the marked pin.',
    "pour": 'Pour over `bowl` and return the grip to `self.usual["jug"]`. There are no individual bead readings.',
    "push": 'Match `block` to `mark` in x and y. The mark is the part that moves with `shift`.',
    "pushturn": 'Press down at `bottle` and turn the inner disc from +x to +y. There is no reading for the disc angle.',
    "rack": 'Centre the plate above `rack` with its faces pointing along y. Lower it between the green prongs.',
    "scoop": 'Take beads from `tub` and tip them over `bowl`. There are no individual bead readings.',
    "shelf": 'Centre the upright book over `shelf`, with its thickness along y.',
    "stack": 'Match the x and y of `base` and set `block` one block height above it.',
    "switch": 'Press the +x end of the rocker down. Only its pivot is in `now.seen`.',
    "tray": 'Match the x and y of `tray`. Lower the part until its underside rests on the tray floor.',
    "wipe": 'Sweep every crumb beyond the edges around `patch`, then lift the sponge. There are no individual crumb readings.',
}


def goal(key, task):
    if key in ("jar", "loosejar"):
        return (f'Set the lid down at **(x, y) = `{coordinates(task.SPOT)}` m** on the table. '
                'In Python use `x, y = self.task.SPOT`. The spot stays fixed when the jar moves. '
                '`now.seen` gives neither the lid position nor a signal that it has come free.')
    if key == "table":
        places = ", ".join(f"{name} `{coordinates(xy)}`" for name, xy in task.PLACES.items())
        return f'Use `self.task.PLACES[name]` for the fixed (x, y) targets in metres, {places}. Point the tines and blade along +x.'
    if key == "sequence":
        buttons = ", ".join(f"{colour} {x:g}" for colour, x in zip(task.COLORS, task.offsets()))
        return f'Use `self.task.offsets()` for the x offsets from `panel` in metres. At these settings they are {buttons}, in press order.'
    if key == "sort":
        maximum = next(high for name, _, _, _, high, *_ in task.FIELDS if name == "count")
        last = list(type(task)(task.s | {"count": maximum}).blocks())[-1][0]
        return ('Use `self.task.blocks()` for each name, colour and usual x and y. Aim at `now.seen[colour]`. '
                f'The names run from `{task.MOVES}` up to `{last}` according to `count`, alternating from orange.')
    return GOALS[key]


def settings(fields, choices={}):
    rows = ["| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |",
            "| --- | --- | --- | ---: | --- | ---: | --- |"]
    shaped = any(f[0] == "shape" for f in fields)
    for key, label, default, low, high, step, unit in fields:
        between = "No" if key in job.ONOFF else "Yes"
        if key in ("count", "fill", "crumbs"):
            between = "Yes, rounded to a whole number"
        if key in ("firm", "clamp", "still") and not unit:
            between = "Yes, nonzero means on"
        if key == "stroke" and not unit:
            between = "Yes, rounded down"
        if shaped and key in job.HINT:
            label += " (" + job.HINT[key].removeprefix(": ") + ")"
        if key in choices:      # the form shows the names, a job file the numbers
            label += " (" + "; ".join(f"{n} {name[0].lower()}{name[1:]}" for n, name in enumerate(choices[key])) + ")"
        rows.append(f"| `{key}` | {label} | {unit or '—'} | {default:g} | {low:g} to {high:g} | {step:g} | {between} |")
    return rows


def checks(task):
    # Identify adjustable thresholds from the task, including those computed from several dimensions.
    defaults = task.checks()
    changes = {}
    for field, _, _, low, high, step, unit in task.FIELDS:
        # A zero depth follows the width. Only a positive depth below that width changes the tray limit.
        for value in (low, min(low + step, high), high):
            changed = type(task)(task.s | {field: value}).checks()
            for check in defaults:
                if check not in changed:
                    changes.setdefault(check[1], set()).add(field)

    rows = ["| Check | Required at the defaults | When |", "| --- | --- | --- |"]
    for label, name, op, limit, unit in defaults:
        when = "Whole run" if op == "never >" else f"Last {task.HOLD:g} s"
        how = "At least" if op == ">=" else "At most"
        need = f"{how} {limit:g} {unit}".rstrip()
        if name in changes:
            need += " (depends on " + ", ".join(f"`{f}`" for f in sorted(changes[name])) + ")"
        rows.append(f"| {label} (`{name}`) | {need} | {when} |")
    if task.MOVES == "jar":
        rows += ["", "The angle is the turn reached on the thread. The lift is the greatest height reached above the jar "
                 "once the lid is free. Set the lid down, let it settle and move clear of both parts. "
                 "The lift still counts after you put the lid down."]
    if any(f[0] == "shape" for f in task.FIELDS):
        rows += ["", "A cylinder takes its depth from its diameter. Keep the weight offset strictly inside the part, "
                 "less than half the longer horizontal dimension from the centre."]
    return rows


def header(key, task, body):
    lines = [f"job: {key}", f"body: {body}", "brain: watch", f"task: {key}", "settings:"]
    for field, label, default, low, high, step, unit in task.FIELDS[:3]:
        lines.append(f"  {field}: {default:g} {unit}".rstrip())
    text = "\n".join(lines)
    spec = job.read(text)
    if spec.bad():
        raise ValueError(f"{key}: {spec.bad()}")
    clean(spec.config())
    return text


def example(key, kind):
    """The robot a job's page is written for."""
    return "duo" if kind.HANDS == 2 else "panda" if key == "clamp" else "ur5e"


def page(key, kind):
    body = example(key, kind)
    robot = BODIES[body]
    about = robot["about"]
    equipment = f"{robot['name']}. {about.rstrip('.')}" if kind.HANDS == 2 else f"{robot['name']} with {HANDS[robot['gripper']]}"
    task = kind({k: default for k, _, default, *_ in [*kind.FIELDS, *COMMON]})
    task.body, task.spots = body, spots(body, key)
    lines = [f"# {task.name} (`{key}`)", "", task.about, ""]
    if task.DRAFT:
        lines += ["**Draft.** Set `ENGINE_DRAFTS=1` before starting Jig.", ""]
    lines += ["## What the controller sees", "",
              "In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. "
              f"The last column gives `self.usual` for the {robot['name']} before any shift or sensor error.", "",
              "| Reading | Point on the object | Usual position (m) |", "| --- | --- | --- |",
              *readings(key, task), "",
              f"`shift` moves `{task.MOVES}` along y by {task.s['shift']:g} mm by default. "
              "`blur` and `shake` affect the reported x and y.", "",
              "**Where to aim.** " + goal(key, task), "",
              "## What passes", "",
              f"Every check must hold at every reading in the stated time, {1 / TICK:g} readings per second.", "",
              *checks(task), "",
              "## Copy this job", "",
              f"{equipment}. Omitted settings keep their defaults.", "",
              "```text", header(key, task, body), "```", "",
              "## Settings", "",
              "Limits include both ends. The step is for the slider. A dash means no unit. "
              "A Python brain can read the values it was given in `self.task.s`.", "",
              *settings(task.FIELDS, task.CHOICES), "",
              "### Shared settings", "",
              *settings(COMMON), "",
              "[All tasks](README.md) · [Job files](../jobs/README.md) · "
              f"[Task source](../tasks/{key}.py) · [Page generator](../task_pages.py)", ""]
    return "\n".join(lines)


def destination(key, task):
    """A separate place to aim for, as opposed to operating something in place."""
    if hasattr(task, "SPOT"):
        return "`self.task.SPOT`"
    if hasattr(task, "PLACES"):
        return "`self.task.PLACES`"
    if key == "sort":
        return " and ".join(f"`{name}`" for name in task.TRAYS)
    target = dict(battery="holder", cap="bottle", carry="mat", clamp="board", cups="blue",
                  dustpan="pan", handover="mark", key="lock", lid="pot",
                  mug="rack", nut="bolt", peg="hole", plug="socket", pour="bowl", push="mark",
                  rack="rack", scoop="bowl", shelf="shelf", stack="base",
                  tray="tray", wipe="patch").get(key)
    if target is None:
        return "No"
    if target not in task.usual():
        raise ValueError(f"Unknown destination {target} for {key}")
    return f"`{target}`"


def index():
    lines = ["# Task reference", "",
             "Choose a task for a copyable job, the positions a controller can read, where to aim and what counts as a pass. "
             "The example robot shows which gripper the job uses. Results depend on the robot and its settings.", "",
             "See [how to plug in a controller](../OWN-BRAIN.md) or [how to write a job](../jobs/README.md).", "",
             "Five example jobs were run as written in MuJoCo. All passed — [jar](jar.md), [button](button.md), "
             "[peg](peg.md), [tray](tray.md) and [handover](handover.md).", "",
             "Readings count the names in `now.seen` at the default settings. The destination column names the reading "
             "or task field to aim for. “No” means the job is done in place.", "",
             "| Task | What to do | Readings | Destination |", "| --- | --- | ---: | --- |"]
    group = lambda kind: "draft" if kind.DRAFT else ""
    for which, title in (("", ""),
                         ("draft", "| **Draft tasks** | **Set `ENGINE_DRAFTS=1` to use these.** | | |")):
        if title and any(group(kind) == which for kind in TASKS.values()):
            lines.append(title)
        for key, kind in sorted(TASKS.items()):
            if group(kind) == which:
                task = kind({k: default for k, _, default, *_ in [*kind.FIELDS, *COMMON]})
                summary = ". ".join(kind.about.split(". ")[:2]).rstrip(".")
                lines.append(f"| [{kind.name}]({key}.md) (`{key}`) | {summary}. | {len(task.usual())} | {destination(key, task)} |")
    lines += ["", "## Updating these pages", "",
              "Run `python -m engine.task_pages` from the repository root. "
              "The [generator](../task_pages.py) reads the tasks directly. "
              "When adding a new reading or changing what it represents, update its description in the generator too.", ""]
    return "\n".join(lines)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="report missing, outdated or obsolete pages without writing")
    args = parser.parse_args()
    pages = {"README.md": index(), **{f"{key}.md": page(key, kind) for key, kind in TASKS.items() if example(key, kind) in BODIES}}
    away = {f"{key}.md" for key, kind in TASKS.items() if example(key, kind) not in BODIES}       # its robot isn't downloaded
    if args.check:
        existing = {p.name: p.read_text() for p in FOLDER.glob("*.md")}
        stale = sorted(k for k in (pages.keys() | existing.keys()) - away if pages.get(k) != existing.get(k))
        if stale:
            raise SystemExit("Run python -m engine.task_pages and remove obsolete pages. Check " + ", ".join(stale))
    else:
        FOLDER.mkdir(exist_ok=True)
        for name, text in pages.items():
            (FOLDER / name).write_text(text)


if __name__ == "__main__":
    main()
