"""See a run without opening the page: a strip of pictures, or a table of what each setting does.

    python -m engine.look tray                         pictures of one run -> look/tray-panda-watch.png
    python -m engine.look tray body=ur5e brain=routine shift=60 mass=900
    python -m engine.look tray from=2 to=5 near=0.6    only seconds 2 to 5, camera 0.6 m away (0.95 if not said)
    python -m engine.look tray body=g1 view=side       the whole robot from the side, to judge how it holds its arms
    python -m engine.look tray body=g1 view=front      the same from the front; view=angle from the front quarter;
                                                       view=hand is the side view close to the hands
    python -m engine.look tray body=g1 view=side shots=3   start, middle and end only
    python -m engine.look tray sweep                   pass or fail at the low, usual and high end of every setting
"""
import base64
import sys
from pathlib import Path

import mujoco
import numpy as np

from .run import build, clean, fields, run


# Whole-robot views: where the camera looks, how far away at least, which way round, how far from above.
VIEWS = dict(side=((0.3, 0, 0.3), 2.2, 90, -5), front=((0.3, 0, 0.3), 2.2, 180, -5), angle=((0.3, 0, 0.3), 2.4, 135, -15),
             hand=((0.45, 0, 0.12), 0, 90, -5))


def strip(config, start=0, stop=1e9, near=0.95, shots=8, size=(480, 360), side=False):
    out = run(config)
    _, m, _ = build(clean(config))
    m.vis.headlight.ambient[:], m.vis.headlight.diffuse[:] = 0.45, 0.65
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    poses = np.frombuffer(base64.b64decode(out["poses"]), np.float32).reshape(out["frames"], m.nbody, 7)
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = (0.5, 0, 0.08), near, 140, -28
    if side:    # level with the shoulders, square on: an arm that looks level in the side view is level
        at, far, turn, tip = VIEWS["side" if side is True else side]
        cam.lookat[:], cam.distance, cam.azimuth, cam.elevation = at, max(near, far), turn, tip
    quat, mat, tiles = np.zeros(4), np.zeros(9), []
    with mujoco.Renderer(m, size[1], size[0]) as r:
        for f in np.linspace(min(start * out["fps"], out["frames"] - 1), min(stop * out["fps"], out["frames"] - 1), shots).astype(int):
            for g in range(m.ngeom):
                b = m.geom_bodyid[g]
                mujoco.mju_mulQuat(quat, poses[f, b, 3:].astype(float), m.geom_quat[g])
                mujoco.mju_quat2Mat(mat, quat)
                d.geom_xmat[g] = mat
                mujoco.mju_rotVecQuat(d.geom_xpos[g], m.geom_pos[g], poses[f, b, 3:].astype(float))
                d.geom_xpos[g] += poses[f, b, :3]
            r.update_scene(d, cam)
            tiles.append(r.render().copy())
    half = len(tiles) // 2
    if len(tiles) < 6:      # a few pictures stay in one row
        return out, np.hstack(tiles)
    return out, np.vstack([np.hstack(tiles[:half]), np.hstack(tiles[half:])])


def sweep(task, body, brain):
    print(f"{task} on {body}, {brain}: pass (P) or fail (-) at shift 0 / 60 / -60 / knock 40")
    cases = [dict(shift=0), dict(shift=60), dict(shift=-60), dict(shift=0, knock=40)]
    for key, label, default, low, high, step, unit in fields(task)[:-3]:
        row = []
        for value in (low, default, high):
            marks = "".join("P" if run(dict(body=body, brain=brain, task=task, settings=dict(c, **{key: value})), False)["passed"] else "-"
                            for c in cases)
            row.append(f"{value:g} {unit}: {marks}")
        print(f"  {label:<28}" + "   ".join(row))


if __name__ == "__main__":
    task, rest = sys.argv[1], sys.argv[2:]
    said = dict(a.split("=") for a in rest if "=" in a)
    body, brain = said.pop("body", "panda"), said.pop("brain", "watch")
    seed = int(said.pop("seed", 0))
    window = [float(said.pop(k, v)) for k, v in (("from", 0), ("to", 1e9), ("near", 0.95))]
    side = said.pop("view", "")
    side = side if side in VIEWS else False
    shots = int(said.pop("shots", 8))
    if "sweep" in rest:
        sweep(task, body, brain)
        sys.exit()
    config = dict(body=body, brain=brain, task=task, seed=seed, settings={k: float(v) for k, v in said.items()})
    out, picture = strip(config, *window, shots=shots, side=side)
    from PIL import Image
    Path("look").mkdir(exist_ok=True)
    name = Path("look") / ("-".join([task, body, brain] + [f"{k}{v}" for k, v in said.items()] + ([side] if side else [])) + ".png")
    Image.fromarray(picture).save(name)
    print("PASSED" if out["passed"] else "FAILED: " + out["why"], f"in {out['seconds']} s, try {out['tries']}")
    for c in out["checks"]:
        print(f"  {'ok ' if c['passed'] else 'NO '} {c['label']}: {c['got']} {c['unit']} (need {c['need']})")
    print("  steps:", ", ".join(f"{t} {s}" for t, s in out["steps"]))
    print("picture:", name)
