"""The small picture of each job, engine/web/tasks/<key>.png, drawn from the job's own scene.

    python -B -m engine.task_pictures              every job that has no picture yet
    python -B -m engine.task_pictures tray pour    these again
    python -B -m engine.task_pictures --sheet      look/task-pictures.png: all of them at 52 and 200 px, on light and on dark

It runs the job once with the brain “Script, live tracking”, stops at the moment that explains it, and
draws the job's things and the gripper, nothing else: no arm, no table, no background. A job that is
not in MOMENTS gets the usual moment, so a new job has a picture as soon as the script is run.
"""
import base64
import sys
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageFilter

from .bodies import BODIES
from .clip import dress
from .run import build, clean, run
from .tasks import TASKS

FOLDER, BIG, SMALL = Path(__file__).parent / "web" / "tasks", 1200, 400
USUAL = dict(at=0.5, turn=None, tilt=-24, near=None)
# Where a job's picture differs from the usual. at: a share of the run (0 to 1), or the name of a step
# (the picture is taken as that step begins; "+0.3" after the name means 0.3 s later). turn and tilt: the camera.
# "Lower it#2" is the second step of that name. near: draw only what lies within so many metres of a gripper,
# for a job whose things are spread over the table. without: bodies that are left out.
# Without a turn the camera stands where both fingers are seen, a little to one side, across the table from the arm.
MOMENTS = {
    "crank": dict(at="Wind to 91 degrees", turn=158, tilt=-36),
    "pushturn": dict(at="Let the spring lift the cap+0.42", turn=143, tilt=-38),
    "battery": dict(at="Lower the button end+0.2", near=0.13, turn=112, tilt=-34),
    "clamp": dict(at="Let go+0.4", near=0.17, turn=112, tilt=-30),
    "tray": dict(at="Lower it+0.3"),
    "stack": dict(at="Lower it+0.6"),
    "drawer": dict(at="Pull+1.25", turn=320, tilt=-35),
    "pour": dict(at="Pour+2.0"),
    "button": dict(at="Press and hold+0.5"),
    "peg": dict(at="Push it in+0.3"),
    "push": dict(at="Push towards the cross+1.2"),
    "switch": dict(at="Tip the rocker+0.5"),
    "door": dict(at="Swing the door in+0.5"),
    "sequence": dict(at="Press green+0.5"),
    "bolt": dict(at="Slide the bolt+0.5"),
    "nut": dict(at="Turn clockwise#2+0.5", near=0.17, turn=120, tilt=-28),
    "cap": dict(at="Fit it over the neck+0.3"),
    "carry": dict(at="Carry it across+1.5", turn=200, tilt=-45),
    "cups": dict(at="Lower it inside#2+0.3"),
    "handover": dict(at="Grip with both hands+0.4", near=0.2, turn=180, tilt=-25),
    "jar": dict(at="Lift the lid+0.6"),
    "key": dict(at="Turn the key+0.7", near=0.12),
    "knob": dict(at="Turn+1.0"),
    "lever": dict(at="Pull towards the middle+0.4"),
    "lid": dict(at="Fit the lip inside the rim+0.5"),
    "loosejar": dict(at="Lift the lid+0.6"),
    "mug": dict(at="Slide it onto the peg+0.5"),
    "plug": dict(at="Push both pins in+0.2", near=0.12),
    "rack": dict(at="Lower the plate+0.4"),
    "scoop": dict(at="Tip into the bowl+1.0"),
    "sort": dict(at="Lower it", near=0.22),
    "table": dict(at="Carry the knife into place+0.5", tilt=-40),
    "wipe": dict(at="Wipe across+0.6"),
}
HAND = (0.42, 0.47, 0.46)       # the gripper's own colours give way to one quiet grey, so the job's things are what you see
GHOST = 0.65                    # and it is see-through, so it never hides what it holds
REACH = 0.42                    # how far up the hand it is drawn: the fingers, and less than half of what carries them
EDGE = (0.20, 0.25, 0.24)       # a thin edge around everything: light things stay visible on a light page, dark ones on a dark page


def place(key):
    """Where a job's picture lies."""
    return FOLDER / f"{key}.png"


def body_for(key):
    """The Panda, or its two-armed sister for a job that takes two hands."""
    return MOMENTS.get(key, {}).get("body") or ("panda" if TASKS[key].HANDS < 2 else "duo")


def frame(out, at):
    """Which recorded frame a moment means."""
    if isinstance(at, str):
        name, _, later = at.partition("+")
        name, _, which = name.partition("#")
        begins = [t for t, label in out["steps"] if label == name.strip()][int(which or 1) - 1:]
        if not begins:
            raise SystemExit(f"no step called {name.strip()!r}; the run had: " + ", ".join(label for _, label in out["steps"]))
        return min(int((begins[0] + float(later or 0)) * out["fps"]), out["frames"] - 1)
    return min(int(at * out["frames"]), out["frames"] - 1)


def picture(key, big=BIG):
    how = dict(USUAL, **MOMENTS.get(key, {}))
    config = clean(dict(body=body_for(key), brain="watch", task=key, settings=dict(shift=0)))
    out = run(config)
    _, m, info = build(config, dress(big, big))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    pose = np.frombuffer(base64.b64decode(out["poses"]), np.float32).reshape(out["frames"], m.nbody, 7)[frame(out, how["at"])].astype(float)
    d.xpos[:], d.xquat[:] = pose[:, :3], pose[:, 3:]
    local = np.empty((m.ngeom, 3, 3))
    for g in range(m.ngeom):
        mujoco.mju_quat2Mat(local[g].reshape(9), m.geom_quat[g])
    for b in range(m.nbody):
        mujoco.mju_quat2Mat(d.xmat[b], d.xquat[b])
    turn = d.xmat.reshape(-1, 3, 3)[m.geom_bodyid]
    d.geom_xpos[:] = d.xpos[m.geom_bodyid] + np.einsum("gij,gj->gi", turn, m.geom_pos)
    d.geom_xmat[:] = (turn @ local).reshape(-1, 9)

    names = [m.body(b).name or "" for b in range(m.nbody)]
    robot = np.array([names[b].startswith("r_") for b in m.geom_bodyid])
    hands, palms = set(), set()                                               # each gripper: the body its grip point sits on, and all below it
    for one in (info, info.get("other", {})):
        if "site" in one:
            root = m.site_bodyid[m.site(one["site"]).id]
            hands |= {b for b in range(m.nbody) if _under(m, b, root) and names[b].startswith("r_")}      # a tool fixed to the hand is the job's
            palms.add(root)
    hand = np.isin(m.geom_bodyid, list(hands)) & (m.geom_group <= 2)
    finger = hand & ~np.isin(m.geom_bodyid, list(palms))
    things = ~robot & (m.geom_bodyid != 0) & (m.geom_group <= 2)
    things &= ~np.isin([names[b] for b in m.geom_bodyid], how.get("without", ()))
    if how["near"]:
        away = np.linalg.norm(d.geom_xpos[:, None] - d.xpos[list(palms)][None], axis=-1).min(1) - m.geom_rbound
        things &= away < how["near"]
    shown = hand | things
    m.geom_group[~shown], m.geom_group[hand] = 5, 4             # group 5 is never drawn, so nothing hidden covers what is shown
    alone, both = mujoco.MjvOption(), mujoco.MjvOption()
    alone.geomgroup[:], both.geomgroup[:] = (1, 1, 1, 0, 0, 0), (1, 1, 1, 0, 1, 0)

    reach = m.geom_rbound[shown]
    low = (d.geom_xpos[shown] - reach[:, None]).min(0)
    high = (d.geom_xpos[shown] + reach[:, None]).max(0)
    eye = mujoco.MjvCamera()
    eye.lookat, eye.distance = (low + high) / 2, 1.5 * np.linalg.norm(high - low) + 0.15
    eye.azimuth, eye.elevation = facing(m, d, root) if how["turn"] is None else how["turn"], how["tilt"]
    with mujoco.Renderer(m, big, big) as r:
        def take(option):
            r.disable_segmentation_rendering()
            r.update_scene(d, eye, option)
            r.scene.flags[mujoco.mjtRndFlag.mjRND_SHADOW] = False
            colour = r.render().astype(float) / 255
            r.enable_segmentation_rendering()
            r.update_scene(d, eye, option)
            return colour, r.render()[..., 0].copy()
        things_colour, things_ids = take(alone)                 # the job's things, whole
        colour, ids = take(both)                                # and with the gripper where it is in front of them
    front = (ids >= 0) & hand[np.clip(ids, 0, None)]
    grey = np.array(HAND) * (0.55 + 0.9 * colour[front].mean(-1, keepdims=True))
    under = (things_ids >= 0).astype(float)
    over = np.zeros(ids.shape)
    for palm in palms:                                          # each gripper fades by itself
        one = front & np.array([_under(m, b, palm) and names[b].startswith("r_") for b in m.geom_bodyid])[np.clip(ids, 0, None)]
        over[one] = GHOST * fade(one, one & finger[np.clip(ids, 0, None)])
    alpha = over + under * (1 - over)
    out = things_colour * (under * (1 - over))[..., None]
    out[front] += np.clip(grey, 0, 1) * over[front][:, None]
    out /= np.maximum(alpha, 1e-6)[..., None]
    ys, xs = np.where(alpha > 0.1)
    side = int(max(np.ptp(xs), np.ptp(ys)) * 1.08)
    x, y = (xs.min() + xs.max() - side) // 2, (ys.min() + ys.max() - side) // 2
    whole = Image.fromarray((np.dstack([out, alpha]) * 255).round().astype(np.uint8), "RGBA")
    square = Image.new("RGBA", (side, side))
    square.paste(whole, (-x, -y))
    return edged(square.resize((SMALL, SMALL), Image.LANCZOS))


def facing(m, d, hand, aside=25):
    """The camera angle that shows a gripper's two fingers side by side."""
    fingers = [b for b in range(m.nbody) if m.body_parentid[b] == hand]
    if len(fingers) < 2:
        return 140
    across = d.xpos[fingers[1]] - d.xpos[fingers[0]]
    turn = np.degrees(np.arctan2(across[1], across[0])) + 90        # looking square on to the line between the fingers
    if np.cos(np.radians(turn)) > 0:                                # of the two sides, the one across the table
        turn += 180
    return turn + aside


def fade(hand, fingers):
    """How much of the gripper is drawn where: all of it at the fingers, less and less further up the hand."""
    ys, xs = np.where(hand)
    if not fingers.any() or not len(ys):
        return 1.0
    fy, fx = (v.mean() for v in np.where(fingers))
    up = np.array([ys.mean() - fy, xs.mean() - fx])                 # in the picture, from the fingers towards the wrist
    if not up.any():
        return 1.0
    along = ((ys - fy) * up[0] + (xs - fx) * up[1]) / np.linalg.norm(up)
    return np.clip(1.3 - along / (REACH * along.max()), 0, 1)


def _under(m, body, root):
    while body:
        if body == root:
            return True
        body = m.body_parentid[body]
    return False


def edged(image, width=3):
    """The picture with a thin dark edge around its outline, fainter around what is faint."""
    alpha = image.getchannel("A")
    wider = alpha.filter(ImageFilter.MaxFilter(2 * width + 1)).filter(ImageFilter.GaussianBlur(0.8))
    ring = np.asarray(wider, float) * 0.8 * (1 - np.asarray(alpha, float) / 255)
    under = Image.new("RGBA", image.size, tuple(int(255 * c) for c in EDGE) + (0,))
    under.putalpha(Image.fromarray(ring.astype(np.uint8)))
    return Image.alpha_composite(under, image)


def sheet(keys, across=8):
    """All pictures at four sizes on a light and a dark panel, to judge whether they read."""
    pages = ((255, 255, 255), (24, 33, 30))
    cell, tall, rows = 270, 220, -(-len(keys) // across)
    whole = Image.new("RGB", (cell * min(across, len(keys)), 2 * tall * rows))
    for n, page in enumerate(pages):
        whole.paste(page, (0, n * tall * rows, whole.width, (n + 1) * tall * rows))
        for i, key in enumerate(keys):
            p = Image.open(place(key)).convert("RGBA")
            x, y = (i % across) * cell, (n * rows + i // across) * tall
            for size, at in ((200, (x, y + 10)), (64, (x + 204, y + 10)), (40, (x + 204, y + 84)), (28, (x + 204, y + 134))):
                small = p.resize((size, size), Image.LANCZOS)
                whole.paste(small, at, small)
    Path("look").mkdir(exist_ok=True)
    whole.save("look/task-pictures.png")
    print("look/task-pictures.png")


if __name__ == "__main__":
    FOLDER.mkdir(exist_ok=True)
    said = [a for a in sys.argv[1:] if not a.startswith("--")]
    if "--sheet" in sys.argv:
        sheet(said or [k for k in TASKS if place(k).exists()])
        sys.exit()
    for key in said or [k for k in TASKS if not place(k).exists()]:
        place(key).parent.mkdir(exist_ok=True)
        picture(key).quantize(256, method=Image.Quantize.FASTOCTREE).save(place(key), optimize=True)     # a sixth of the size, no difference to the eye
        print(key, place(key).stat().st_size, "bytes", flush=True)
