"""Does any robot start a run already inside something the job has put there? A pass from such a start is no pass.

    python -m engine.check_starts               every robot on every job at its 20 starts (about 20 minutes on one core)
    python -m engine.check_starts 0 4           every fourth pair, from the first: four such shares side by side take five minutes
    python -m engine.check_starts door so101    one job, one robot

Nothing is simulated: the scene is built, the start is placed, the arm takes its starting pose, and MuJoCo is asked what
overlaps. Run it after adding a robot or a job and after changing where one stands. The table is left out."""
import sys

import mujoco
import numpy as np

from .bodies import BODIES, inside, standing_clear


def overlaps(task, body):
    """{shift in mm: {robot part: how deep, mm}} for the job's starts where the robot is inside something. None: this robot can't have this job."""
    from .run import _place, build, clean
    from .sims.table import starts
    try:
        config = clean(dict(body=body, brain="watch", task=task))
    except ValueError:
        return None
    job, m, info = build(config)
    out = {}
    for shift in sorted({s["shift"] for s in starts(task)}):
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        _place(m, d, job.MOVES, np.array([0, shift / 1000, 0]))
        cuts = inside(m, d, standing_clear(m, d, info, (0.42, 0.0, 0.28)))
        if cuts:
            out[shift] = {k: round(v, 1) for k, v in cuts.items()}
    return out


def main(ask):
    from .run import TASKS
    pairs = [(t, b) for b in BODIES for t in TASKS]
    if len(ask) == 2:
        pairs = pairs[int(ask[0])::int(ask[1])] if ask[0].isdigit() else [tuple(ask)]
    looked = bad = 0
    for task, body in pairs:
        found = overlaps(task, body)
        looked += found is not None
        if found:
            bad += 1
            print(f"{task} {body}: inside at {len(found)} places, deepest {max(max(v.values()) for v in found.values()):g} mm: {found}", flush=True)
    print(f"{looked} pairs looked at, {bad} start inside something", flush=True)
    return bad


if __name__ == "__main__":
    sys.exit(bool(main(sys.argv[1:])))
