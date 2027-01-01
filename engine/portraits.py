"""The small picture of each robot in the page's Body menu, engine/web/bodies/<key>.png, drawn from its own model.

    python -B -m engine.portraits              every robot that has no picture yet
    python -B -m engine.portraits panda g1     these again
"""
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image

from .bodies import BODIES, Arm
from .clip import dress
from .run import build, clean

FOLDER, BIG, SMALL = Path(__file__).parent / "web" / "bodies", 1200, 144


def portrait(key):
    # two arms on one table are seen best passing something; a robot with shoulders is shown as it stands at the tray, arms like a person's
    job = "tray" if BODIES[key].get("hands", 1) < 2 or key in ("g1", "rby1", "talos") else "handover"
    _, m, info = build(clean(dict(body=key, brain="watch", task=job)), dress(BIG, BIG))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    Arm(m, d, info, (0.42, 0.0, 0.28))
    mujoco.mj_forward(m, d)
    robot = np.array([(m.body(b).name or "").startswith("r_") for b in m.geom_bodyid])
    m.geom_matid[~robot], m.geom_rgba[~robot] = -1, 0      # only the robot
    seen = robot & (m.geom_group <= 2)
    low, high = d.geom_xpos[seen].min(0), d.geom_xpos[seen].max(0)
    eye = mujoco.MjvCamera()
    eye.lookat, eye.distance = (low + high) / 2, 1.9 * np.linalg.norm(high - low) + 0.5
    eye.azimuth, eye.elevation = 140, -14
    with mujoco.Renderer(m, BIG, BIG) as r:
        r.update_scene(d, eye)
        r.scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = False
        color = r.render()
        r.enable_segmentation_rendering()
        r.update_scene(d, eye)
        ids = r.render()[..., 0]
    mask = (ids >= 0) & robot[np.clip(ids, 0, None)]
    ys, xs = np.where(mask)
    side = int(max(np.ptp(xs), np.ptp(ys)) * 1.06)
    x, y = (xs.min() + xs.max() - side) // 2, (ys.min() + ys.max() - side) // 2
    picture = Image.fromarray(np.dstack([color, mask * np.uint8(255)]), "RGBA").crop((x, y, x + side, y + side))
    return picture.resize((SMALL, SMALL), Image.LANCZOS)


if __name__ == "__main__":
    FOLDER.mkdir(exist_ok=True)
    for key in sys.argv[1:] or [k for k in BODIES if not (FOLDER / f"{k}.png").exists()]:
        portrait(key).quantize(64, method=Image.Quantize.FASTOCTREE).save(FOLDER / f"{key}.png", optimize=True)
        print(key, (FOLDER / f"{key}.png").stat().st_size, "bytes", flush=True)
