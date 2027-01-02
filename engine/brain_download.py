"""The main trained controller and its training record, without the comparison models."""
import io
import json
import re
import zipfile
from pathlib import Path

from .use_brain import Brain


def reference(about):
    """Reuse the same task definitions as the controller reference, without simulating at download."""
    from .bodies import BODIES, spots
    from .task_pages import checks, readings
    from .tasks import COMMON, TASKS

    key, body = about.get("task"), about.get("body")
    if key not in TASKS or body not in BODIES:
        return "The task reference is unavailable in this installation."
    kind = TASKS[key]
    task = kind({k: default for k, _, default, *_ in [*kind.FIELDS, *COMMON]})
    task.body, task.spots = body, spots(body, key)
    return "\n".join([
        "## Which points to supply", "",
        "Use the named points below. The coordinates are for the default scene before",
        "any shift or sensor error. The shift setting moves `" + task.MOVES + "` along y in millimetres.",
        "", "| Input | Landmark | Default position (m) |", "| --- | --- | --- |",
        *[line.replace("now.seen", "seen") for line in readings(key, task)], "",
        "## What counts as a pass in the simulator", "",
        "Every check must hold at every reading in its time window. These are the current",
        "task defaults. Different settings can change the limits. Custom grading rules",
        "are recorded under own in about.json when present.", "",
        *checks(task), "",
        "In state.json, a result of 0 means failed, 1 means passed with trouble",
        "and 2 means a clean pass. A clean pass took at most one try, with no drops",
        "and no more than 5 mm of slip in the hand.",
    ])


def guide(about, names, tilts=False):
    from .train import still

    versions = about["made_with"]
    frame = ("For the Panda the origin is at the base. The hand point sits between the fingers, "
             "0.1034 m along the hand frame's local z axis. At zero yaw the hand points down "
             "and the fingers open along y." if about.get("body") == "panda" else
             "Use the simulated tool centre point of this hand. The base pose depends on the robot and task.")
    last = ("5. The largest tilt asked for so far in this attempt, in radians, whichever way, initially zero.\n\n"
            "Tilt tips the hand about the line between its fingers, and the hand point stays where it is. At zero the hand points down, at a quarter turn it is level.\n"
            "At zero yaw a positive tilt swings the fingertips towards -x. That direction turns with the yaw. Jig moves towards the tilt at 0.7 radians per second at most.\n" if tilts else "")
    return f"""# {about['robot']} — {about['job']}

This controller learned from simulated runs of one job in Jig {versions.get('jig', 'not recorded')}
with MuJoCo {versions.get('mujoco', 'not recorded')}. It takes positions from the simulator.
Its scores describe simulation only. It has not been tested on a real robot.

## Try one move

Unzip the folder. In Python with NumPy installed, run `python use_brain.py`.
The example uses average positions from training to illustrate the input format.
It is not a recorded start. The program prints a hand target, not joint angles.
Compare its first command with expected.json. It does not connect to a robot.
A stop flag ends the command sequence. It says nothing about whether the job
passed. The reader has no way to check the outcome from frozen inputs.

## One reading every 0.02 seconds

Create a new `Brain("weights.npz")` for each attempt. On each step call
`brain.move(hand, seen)` with the current hand point and a dictionary of named
positions like example.json. Every point is x, y, z in metres in Jig's world frame.
The tabletop is at z = 0. In the reference pose x is forward, y left and z up.
Positive yaw rotates from x towards y about the upward axis, in radians.
{frame} Supply fresh positions after each simulated movement.

The network reads these values in order.

1. Hand position followed by these object positions in order — {', '.join(names)}.
2. The previous {"seven" if tilts else "six"} commands in the order below, initially all zero.
3. Age in readings, initially zero. A change above 0.01 in any command resets it to one.
4. Previous target minus current hand position in metres, then log(1 + distance in mm).
{last}
Subtract mean, divide by scale and convert to float32. The network picks one row
of actions. The row contains an anchor index (0 for hand, then the objects above),
x and y offsets from it in metres, absolute z in metres, yaw in radians, grip,
speed limit in metres per second{", tilt in radians" if tilts else ""} and a stop flag.

The reader returns absolute x, y, z in metres, yaw in radians, grip from 0 open to
1 closed, speed limit in metres per second{", tilt in radians" if tilts else ""}, then done. Stop on done, including at
the reading limit stored in the weights. A separate motion controller would have to
move the hand to the target.

## What to check

about.json lists the teacher, robot, settings and starts. state.json is a snapshot
of learning and tests at download time. Some tests may still be running. Compare
the main brain with the teacher and the second training on the same starts.
Only the main brain's weights are included.

{still(about.get("task"), about.get("runs", ()))}

{reference(about)}
"""


def archive(home, name):
    if not re.fullmatch(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{4}", name):
        raise FileNotFoundError(name)
    folder = home / name
    key = f"trained-{name}"
    paths = [folder / file for file in ("about.json", "state.json", key + ".npz")]
    if any(p.resolve() != home.resolve() / name / p.name for p in paths):
        raise FileNotFoundError(name)
    about, state = (json.loads(p.read_bytes()) for p in paths[:2])
    if not state.get("ready") or about["key"] != key:
        raise FileNotFoundError(name)
    weights = paths[2].read_bytes()
    brain = Brain(io.BytesIO(weights))
    points = brain.net["mean"].ravel()[:3 * (1 + len(brain.names))].reshape(-1, 3).tolist()
    example = dict(hand=points[0], seen=dict(zip(brain.names, points[1:])))
    out = io.BytesIO()
    with zipfile.ZipFile(out, "w", compression=zipfile.ZIP_DEFLATED) as z:
        for file, data in (("about", about), ("state", state), ("example", example),
                           ("expected", brain.move(**example))):
            z.writestr(file + ".json", json.dumps(data, indent=2) + "\n")
        z.writestr("weights.npz", weights)
        z.write(Path(__file__).with_name("use_brain.py"), "use_brain.py")
        z.writestr("README.md", guide(about, brain.names, brain.net["actions"].shape[1] == 9))
    return out.getvalue()
