"""Inside the import worker only. Describe a fixed arm with one pair of linked slides."""
import base64
import itertools
import json
import math

import mujoco as mj
import numpy as np

from .run import Arm, BODIES, build, clean, geoms, meshes, run, _place

CORNERS = np.array(list(itertools.product((-1, 1), repeat=3)))


def pad(m, d, body, palm, frame):
    """Bounds in the hand frame, using only the shapes the simulator touches."""
    shapes, pads = [], []
    for g in np.where(m.geom_bodyid == body)[0]:
        if not (m.geom_contype[g] or m.geom_conaffinity[g]):
            continue
        if m.geom_type[g] == mj.mjtGeom.mjGEOM_BOX:
            vertices = CORNERS * m.geom_size[g]
        elif m.geom_type[g] == mj.mjtGeom.mjGEOM_MESH:
            mesh = m.geom_dataid[g]
            start = m.mesh_vertadr[mesh]
            vertices = m.mesh_vert[start:start + m.mesh_vertnum[mesh]]
        else:
            continue
        world = np.einsum("ij,kj->ki", d.geom_xmat[g].reshape(3, 3), vertices)
        points = np.einsum("ki,ij->kj", world + d.geom_xpos[g] - d.xpos[palm], frame)
        if not np.isfinite(points).all():
            raise ValueError("Check the units and coordinates of the finger meshes.")
        shapes.append((points.min(0), points.max(0)))
        if "pad" in m.geom(g).name.lower():
            pads.append(shapes[-1])
    if not shapes:
        raise ValueError("Each finger needs a box or mesh that touches the block.")
    end = max(hi[2] for lo, hi in shapes)
    # A tip may be several pads. Include adjacent boxes with the same inner face.
    tips = [(lo, hi) for lo, hi in shapes if hi[2] >= end - .001]
    low, high = np.min([lo for lo, _ in tips], 0), np.max([hi for _, hi in tips], 0)
    depth = high[2] - low[2]
    for lo, hi in shapes:
        if abs(hi[2] - low[2]) < .001 and np.allclose([lo[1], hi[1]], [low[1], high[1]], atol=.001):
            low[2] = min(low[2], lo[2])
    span = (min(lo[2] for lo, _ in pads), max(hi[2] for _, hi in pads)) if pads else None
    return low, high, depth, span


def grip_depth(left, right, end, length):
    """Use the middle of the region where both named pads meet, relative to the actual tip."""
    if left[3] and right[3]:
        near = max(left[3][0], right[3][0])
        far = min(left[3][1], right[3][1])
        offset = end - (near + far) / 2
        if near < far and .002 <= offset <= length - .001:
            return offset, "pads"
    return min(.015, .4 * length, min(left[2], right[2]) / 2), "fingers"


def describe(folder):
    m = mj.MjModel.from_xml_path(str(folder.resolve() / "arm.xml"))
    slides = list(np.where(m.jnt_type == mj.mjtJoint.mjJNT_SLIDE)[0])
    hinges = list(np.where(m.jnt_type == mj.mjtJoint.mjJNT_HINGE)[0])
    if len(slides) != 2:
        raise ValueError("Use exactly two fingers that slide towards each other.")
    if len(hinges) not in (6, 7) or len(hinges) + 2 != m.njnt or m.body_parentid.tolist().count(0) != 2:
        raise ValueError("Use a single fixed arm with six or seven turning joints and no wheels.")
    if not all(m.jnt_limited) or not all(m.joint(j).name for j in range(m.njnt)):
        raise ValueError("Give every joint a name and travel limits.")
    fingers = m.jnt_bodyid[slides]
    palm, other = m.body_parentid[fingers]
    if palm != other or not m.body(palm).name or not m.body(1).name:
        raise ValueError("Both fingers must slide on the same named hand. Give the base a name too.")
    if (m.neq != 1 or m.eq_type[0] != mj.mjtEq.mjEQ_JOINT or not m.eq_active0[0]
            or set((m.eq_obj1id[0], m.eq_obj2id[0])) != set(slides)
            or not np.allclose(m.eq_data[0, [0, 2, 3, 4]], 0) or not np.isclose(abs(m.eq_data[0, 1]), 1)):
        raise ValueError("Finger 2 isn’t linked to finger 1. Link the two slides for equal travel.")
    drives = {int(m.actuator_trnid[i, 0]): i for i in range(m.nu) if m.actuator_trntype[i] == mj.mjtTrn.mjTRN_JOINT}
    for j in hinges:
        if j not in drives:
            raise ValueError(f"{m.joint(j).name} has no motor.")
        a = drives[j]
        if m.actuator_biasprm[a, 1] >= 0 or not np.isclose(m.actuator_gainprm[a, 0], -m.actuator_biasprm[a, 1]):
            raise ValueError(f"{m.joint(j).name} needs a motor that takes a position.")
    motors = set(range(m.nu)) - {drives[j] for j in hinges}
    if len(motors) != 1:
        raise ValueError("Use one shared motor for the two fingers.")
    grip = motors.pop()
    if m.ntendon:
        if (m.ntendon != 1 or m.actuator_trntype[grip] != mj.mjtTrn.mjTRN_TENDON
                or m.nwrap != 2 or set(m.wrap_objid) != set(slides) or not np.allclose(m.wrap_prm, .5)
                or m.eq_data[0, 1] != 1 or not np.allclose(m.actuator_ctrlrange[grip], (0, 255))
                or not np.allclose(m.jnt_range[slides], (0, .04))):
            raise ValueError("Jig only supports the Panda-style equal-split tendon with 40 mm slides.")
        motor_joint = slides[0]
    else:
        motor_joint = next((j for j in slides if drives.get(j) == grip), None)
        if motor_joint is None or not np.isclose(m.actuator_gear[grip, 0], 1):
            raise ValueError("Give one finger a direct motor and link the other to it.")
    d = mj.MjData(m)
    mj.mj_forward(m, d)
    y = d.xmat[palm].reshape(3, 3).T @ d.xaxis[slides[0]]
    if abs(d.xaxis[slides[0]] @ d.xaxis[slides[1]]) < .999:
        raise ValueError("Use two fingers that slide along parallel axes.")
    # The finger bases can project along any palm axis. Remove motion across the gap.
    y /= np.linalg.norm(y)
    if y[np.argmax(abs(y))] < 0:
        y *= -1
    z = m.body_pos[fingers].mean(axis=0)
    z -= y * (z @ y)
    if np.linalg.norm(z) < 1e-5:
        raise ValueError("Jig can’t tell which way the fingers point from the palm.")
    z /= np.linalg.norm(z)
    rot = np.column_stack((np.cross(y, z), y, z))
    quat = np.zeros(4)
    mj.mju_mat2Quat(quat, rot.flatten())
    limits = m.jnt_range[slides].copy()
    if m.eq_data[0, 1] < 0:
        limits[1] = limits[1, ::-1]
    if not np.allclose(limits[0], limits[1] * m.eq_data[0, 1], atol=1e-6):
        raise ValueError("The linked fingers have different travel limits.")

    def measure(q):
        d.qpos[m.jnt_qposadr[slides]] = q
        mj.mj_forward(m, d)
        frame = d.xmat[palm].reshape(3, 3) @ rot
        left, right = sorted((pad(m, d, f, palm, frame) for f in fingers), key=lambda r: r[0][1])
        return right[0][1] - left[1][1], q, left, right

    (small, shut, _, _), (gap, opened, left, right) = sorted(map(measure, limits.T), key=lambda r: r[0])
    if gap < .023 or small < -.002 or gap - small < .004:
        raise ValueError("The fingers don’t leave a usable gap for the practice block.")
    end = min(left[1][2], right[1][2])
    length = end - max(left[0][2], right[0][2])
    tip, basis = grip_depth(left, right, end, length)
    if tip < .002:
        raise ValueError("Jig can’t find matching pads at the ends of both fingers.")
    centre = np.array([0., (right[0][1] + left[1][1]) / 2, end])
    info = []
    for j in range(m.njnt):
        lo, hi = m.jnt_range[j]
        text = f"{math.degrees(lo):.1f}° to {math.degrees(hi):.1f}°" if j in hinges else f"{lo * 1000:g} to {hi * 1000:g} mm"
        motor = m.actuator(drives[j]).name if j in drives else m.actuator(grip).name if m.ntendon else "Linked"
        info.append(dict(name=m.joint(j).name, limits=text, motor=motor))
    # Short forearms benefit from a raised mount. These are adjustable starting guesses.
    short = len(hinges) == 6
    height = 160 if short and m.jnt_range[hinges[2], 1] <= 0 else 20 if short else 0
    shift = .16 if height == 160 else .18 if short else 0.
    ix = slides.index(motor_joint)
    return dict(gripBasis=basis, joints=info, motors=m.nu, grip=m.actuator(grip).name, base=m.body(1).name, palm=m.body(palm).name,
                fingers=[m.body(i).name for i in fingers], arm=[m.joint(i).name for i in hinges],
                opened={m.joint(j).name: float(v) for j, v in zip(slides, opened)},
                shut={m.joint(j).name: float(v) for j, v in zip(slides, shut)},
                open=opened[ix], close=shut[ix], centre=(rot @ centre).round(7).tolist(), forward=z.tolist(), split=bool(m.ntendon), quat=quat.round(7).tolist(),
                gap=round(gap * 1000, 2), minimum=max(0., round(small * 1000, 2)), tip=round(tip * 1000, 1),
                maxTip=round(length * 1000 - 1, 1), shift=shift, height=height, turn=0)


def setup(scene, arm, row, home):
    # A force-only slide is driven as a position servo. Gains and pad stiffness are estimates.
    if "squeeze" in row:  # Jig already handles equal-split tendon drives.
        return
    servo = arm.actuator(row["grip"])
    servo.biastype = mj.mjtBias.mjBIAS_AFFINE
    servo.ctrlrange = sorted((row["open"], row["close"]))
    servo.gainprm[0], servo.biasprm[1:3] = 8000, (-8000, -45)
    servo.forcelimited = True
    both = 2 * row["force"]["now"]
    servo.forcerange = (-both, both)
    arm.equalities[0].solref[:2] = (.002, 1)
    for body in row["pads_on"]:
        for g in arm.body(body).geoms:
            g.solref[:2], g.solimp[:3], g.priority, g.condim = (.004, 1), (.95, .99, .001), 1, 4
    for i, joint in enumerate(row["joints"]):
        motor = next(a for a in arm.actuators if a.target == joint)
        kp, kv = [(1200, 55), (1200, 55), (800, 32), (250, 6), (250, 6), (150, 2), (100, 2)][i]
        if motor.gainprm[0] < kp:
            motor.gainprm[0], motor.biasprm[1:3] = kp, (-kp, -kv)


def install(folder, key, data, settings):
    depth = settings.get("tip", data["tip"])
    height = settings.get("height", data["height"])
    turn = math.radians(settings.get("turn", 0)) / 2
    grip = settings.get("force", {}).get("value", 10)
    per = grip if settings.get("sharing", {}).get("value") == "each" else grip / 2
    speed = settings.get("speed", {}).get("value", 50)
    tip = depth / 1000
    tcp = np.array(data["centre"]) - np.array(data["forward"]) * tip
    row = dict(file=str(folder.resolve() / "arm.xml"), name=data["name"], about="Yours, not counted yet", setup=setup,
               start=(.42, 0, .22), tcp=(data["palm"], tcp), quat=data["quat"], grip=data["grip"],
               joints=data["arm"], pads_on=data["fingers"], open=data["open"], close=data["close"],
               tip=tip, opening=(data["gap"] / 1000, 2 * (data["maxTip"] + 1 - depth) / 1000, data["minimum"] / 1000),
               closing=(data["gap"] - data["minimum"]) / (2 * speed), fingers_open=data["opened"],
               force=dict(now=per, ours=True, source="Entered for this robot"), unmeasured=True)
    if data["split"]:
        row.update(squeeze=(7000, 120, 2 * per), open=255, close=0, start=(.42, 0, .28))
    if height or turn or data["shift"]:
        row["stand"] = (data["base"], (data["shift"], 0, height / 1000), (math.cos(turn), 0, 0, math.sin(turn)),
                        (0, 0), (.075, .067))
    BODIES[key] = row
    width = 40 if data["gap"] >= 44 and data["minimum"] < 38 else round((data["gap"] + data["minimum"]) / 2)
    width = max(20, width)
    tall = min(width, max(2, math.floor(2 * (data["maxTip"] - depth))))
    return dict(body=key, task="tray", brain="watch", settings=dict(size=width, height=tall, shift=0))


def preview(folder, key, data, settings, first=False):
    conf = clean(install(folder, key, data, settings))
    task, m, info = build(conf)
    d = mj.MjData(m)
    mj.mj_forward(m, d)
    _place(m, d, task.MOVES, np.zeros(3))
    arm = Arm(m, d, info, (.42, 0., .22))
    point = d.site_xpos[arm.site].copy()
    frame = d.site_xmat[arm.site].reshape(3, 3).copy()
    if frame[2, 2] > -.95 or np.linalg.norm(point - BODIES[key]["start"]) > .012:
        raise ValueError("The hand can’t point down here. Adjust the base.")
    poses = []
    for pose in ("opened", "shut") if first else ("opened",):
        for joint, value in data[pose].items():
            d.joint("r_" + joint).qpos[0] = value
        mj.mj_forward(m, d)
        poses.append(np.hstack([d.xpos, d.xquat]))
    scene = dict(config=conf, frames=len(poses), seconds=0, fps=1, steps=[], geoms=geoms(m, key),
                 poses=base64.b64encode(np.array(poses, dtype="<f4").tobytes()).decode())
    if first:
        index, blob = meshes(key)
        (folder / "mesh.bin").write_bytes(blob)
        (folder / "mesh.json").write_text(json.dumps(index))
    return dict(scene=scene, point=point.tolist(), axis=frame[:, 1].tolist(), down=frame[:, 2].tolist())
