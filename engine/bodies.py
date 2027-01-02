"""Robot arms. Each entry says which model files to load and how to work the gripper.

opening is how wide the open hand is between the pads and how tall a thing it can reach around, in metres.

To add an arm see OWN-ROBOT.md. It needs position-controlled joints, a point between
the fingers (tcp) whose z axis points out of the hand, and open and closed grip targets.
"""
import os
from pathlib import Path

import mujoco
import numpy as np

from . import dg5f
from .eyes import CARRIED, add_wrist

MODELS = Path(os.environ.get("ENGINE_MODELS", Path(__file__).resolve().parents[1] / "models"))
# Raise this when a gripper's force or speed changes, so runs from before and after are never taken for the same.
# None: before 28 December 2026, when the hands closed too fast. 2: the makers' figures (see hands.py). 3: 2 January 2027, a held thing no longer resists turning
# on the spot by 10 mm, a number nobody had measured (props/__init__.py, NO_TWIST).
GRIPPERS = 3
# Robotiq manual p. 102: stock 46 N is near the low end of 20–235 N. Set the midpoint, 127.5 N per side on a 40 mm block.
# Grip force in newtons per side on a 40 mm block. low and high only where the maker gives a range you can set; the sources are in hands.py.
FRANKA_FORCE = dict(now=50, low=30, high=70, source="Franka Hand manual, p. 12: 30 to 70 N")
ROBOTIQ_FORCE = dict(now=127.5, low=20, high=235, source="Robotiq 2F-85 manual, p. 102: 20 to 235 N")
def _ours(now, low, high, top, maker="", motors=None):
    """A grip force where the maker gives none, or gives one figure and no range. now: what the simulated hand presses with
    on a 40 mm block, per side, as it carries it (a thumb against two fingers counts as one side
    each). low: a quarter of that. high: what `top` says. ours marks it for the page: these are not the maker's numbers.
    maker: what was found when the makers' papers were searched. No maker gives a range in newtons for any of these hands.
    motors: what the hand presses with under the real servos' limits (a job file's `motors: maker`), where that was
    measured; the page reads it as maker_motors and need not look for it in the words of source."""
    return dict(now=now, low=low, high=high, ours=True, **(dict(maker_motors=motors) if motors else {}),
                source=f"Our estimate, not the maker's figure{maker}: measured in the simulator on a 40 mm block; the top is {top}")


AT_LIMIT, HEADROOM = "where the model's gripper motor reaches its torque limit", "where the model's finger motors would reach their torque limit"
ROBOTIQ = dict(force=ROBOTIQ_FORCE, opening=(0.085, 0.114), file="robotiq_2f85/2f85.xml", site="pinch", grip="fingers_actuator", open=0, close=255,
               closing=0.0425 / 0.1, most=14.16, tip=0.0177)
# Arms with a flange a hand is bolted to, and the hands. A pair of the two is a body with a key of its own (pairs() lists
# them), so job files, the check, scores and the never-passed list need to know nothing about parts: a new pair is simply
# a body nobody has measured yet. A row says which parts it is made of with `arm` and `gripper`.
ARMS = dict(ur5e="UR5e", gen3="Kinova Gen3", iiwa="KUKA iiwa 14", panda="Franka Panda", xarm7="xArm 7")
OWN = dict(ur5e="robotiq_2f85", gen3="robotiq_2f85", iiwa="robotiq_2f85", panda="franka_hand", xarm7="xarm_gripper")      # the gripper each arm is shown with first
HANDS = dict(robotiq_2f85="Robotiq 2F-85", franka_hand="Franka Hand", allegro="Allegro Hand", leap="LEAP Hand", xarm_gripper="xArm Gripper",
             dg5f="Tesollo DG-5F-M")
# The Franka Hand as a part of its own, for an arm it does not come with: the first hand taken from a catalogue and put
# on another maker's flange. Force, closing speed and pads as on the Panda.
# Its own frame is the flange plane (on the Panda 107 mm past the last link, as Franka gives it) and is put exactly on the
# other arm's mount, so the grip point is 103.4 mm past the flange on every arm. Its housing is drawn to wrap round the
# Panda's wrist and so reaches 26 mm behind that plane: on another arm it sinks into the wrist as seen. Nothing touches there.
FRANKA_HAND = dict(force=FRANKA_FORCE, opening=(0.08, 0.078), file="franka_emika_panda/hand.xml", tcp_on=("hand", (0, 0, 0.1034)),
                   grip="actuator8", open=255, close=0, closing=0.04 / 0.05, squeeze=(7000, 120, 100), pads="finger", tip=0.0089)
ALLEGRO = dict(
    opening=(0.068, 0.155),
    file="wonik_allegro/right_hand.xml", palm=("palm", (0.045, 0, 0.030)), tip=0.0126,
    tcp=(0.105, 0.020, 0.010), quat=(0, 1, 0, 1),  # local x points out of this palm
    # Joint targets in model order: index, middle, ring, thumb. Pinch with the first two against the thumb.
    open=(-0.12, 0.81, 0.55, 0.38,   0.047, 0.79, 0.62, 0.33,   0, 0.5, 1, 0.45,   0.82, 1.13, 1.30, -0.16),
    close=(-0.095, 0.918, 0.958, 0.106, 0.047, 0.912, 1.006, 0.067, 0, 0.5, 1, 0.45, 0.986, 0.791, 1.238, -0.125),
    # Allegro V3: no maker pinch force or closing speed found. Keep both settings.
    kp=2.5,  # simulated joint stiffness in N m per radian
    force=_ours(5, 1.5, 10, "twice the usual, the model's finger motors have no limit of their own",
                " (Wonik gives none; a lab at NYU measured a thumb-to-index pinch of 1.6 N on a newer Allegro, RUKA paper, table III)"),
    pads="_tip")  # the four fingertips count as pads, like the grippers' fingers


def _stand(scene, arm, row, home):
    # Bring the table edge up to the hips. Leave all the work in its usual place.
    table = scene.geom("table")
    table.pos[0], table.size[0] = 0.60, 0.35
    arm.body("pelvis").pos = row["pelvis"]
    # Freeze the legs, waist and any idle arm in the standing pose with a slight forward lean.
    for sensor in list(arm.sensors):
        arm.delete(sensor)  # the pelvis and torso no longer move
    home.update(waist_yaw_joint=row["turn"], waist_pitch_joint=row["lean"], left_shoulder_pitch_joint=0)
    home.update(row.get("idle", {}))        # a stance may say how the arm with nothing to do is held
    joints, grip = row["joints"], row["grip"]
    if "other" in row:
        joints = joints + row["other"]["joints"]
        grip = grip + row["other"]["grip"]
    for joint in list(arm.joints):
        if joint.name in joints or joint.name in grip:
            continue
        if joint.name in home:
            q = np.zeros(4)
            mujoco.mju_axisAngle2Quat(q, joint.axis, home[joint.name])
            mujoco.mju_mulQuat(joint.parent.quat, joint.parent.quat.copy(), q)
            arm.delete(arm.actuator(joint.name))
        arm.delete(joint)
    home.update(zip(row["joints"], row["rest"]))
    # Softer finger servos, retaining the model's torque limits.
    for name in grip:
        joint, servo = arm.joint(name), arm.actuator(name)
        joint.armature, joint.frictionloss = 0.001, 0.01
        servo.gainprm[0], servo.biasprm[1], servo.biasprm[2] = 6, -6, -0.16


def _hand_level(low, rate, most, least=0.0, side=None, jaws=False):
    """Palm or jaws down at the table (or tipped forward by least), tipping further forward as the hand rises, so the
    wrist stays straight while the forearm comes up.
    side (from, rate, most): past this y the hand also turns inwards with the forearm as it reaches across the body.
    jaws: two flat jaws stay level only while they close across the lean. Turned a quarter to take a long part by its
    narrow side they would come down slanted, one jaw on top of the part, so a turned hand points straight down."""
    def reach(pos, yaw):
        turn = 0.0 if side is None else float(np.clip(side[1] * (pos[1] - side[0]), 0, side[2]))
        c, s = np.cos(turn), np.sin(turn)
        lean = float(np.clip(least + rate * (pos[2] - low), least, most)) * (np.cos(yaw) ** 2 if jaws else 1)
        return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ _lean_forward(yaw, lean)
    return reach


def _g1(row):
    if "level" in row:      # a one-handed stance like a person's at a table
        row = dict(row, reach=_hand_level(*row["level"], side=row.get("side")))
    if "start" not in row:
        return row

    # Face the work squarely. Mirror the right hand through the middle of the body.
    left = lambda names: [n.replace("right_", "left_") for n in names]
    w, x, y, z = row["quat"]
    a, b, c = row["tcp"][1]
    other = dict(joints=left(row["joints"]), grip=left(row["grip"]),
                 rest=np.array(row["rest"]) * [1, -1, -1, 1, -1, 1, -1],
                 tcp=("left_wrist_yaw_link", (a, -b, c)), quat=(z, y, x, w),
                 open=-row["open"], close=-row["close"], pinch=-row["pinch"])
    row.update(pads="_hand_", other=other, reach=None, pair=_g1_pair)
    other["start"] = row["left"]
    if "elbow" in row:
        # Keep the elbows out and lean each hand in as its handle crosses the chest.
        other["elbow"] = tuple(np.array(row["elbow"]) * [1, -1, -1, 1, -1, 1, -1])
        mid = row["pelvis"][1]
        row["reach"] = lambda pos, yaw: _roll(yaw, np.clip(2 * (pos[1] - mid + 0.14), 0, 0.85))
        other["reach"] = lambda pos, yaw: _roll(yaw, -np.clip(2 * (mid - pos[1] + 0.14), 0, 0.85))
    if "left_elbow" in row:
        # Start with the left elbow out and the fingers pointing across the table.
        other["rest"][0] += np.pi / 4
        other.update(elbow=row["left_elbow"],
                     reach=lambda pos, yaw: np.array([[1, 0, 0], [0, 0, 1], [0, -1, 0]]) @ Arm.down(yaw))
    return row


def _g1_pair(arm, row, home):
    def hand(side, part):
        name, pos = part["tcp"]
        arm.body(name).add_site(name=side, pos=pos, quat=part["quat"], rgba=(0, 0, 0, 0))
        return dict(body="g1", joints=["r_" + j for j in part["joints"]], home=part["rest"],
                    site="r_" + side, grip=["r_" + g for g in part["grip"]], tip=row["tip"],
                    open=part["open"], close=part["close"], pinch=part["pinch"], reach=part.get("reach"),
                    start=part["start"], elbow=part.get("elbow"),
                    fingers=[f"r_{side}_hand_{tip}_link" for tip in ("thumb_2", "index_1", "middle_1")])

    return dict(hand("right", row), other=hand("left", row["other"]))


def _reach_across(pos, yaw):
    # Turn the palm in near the chest, lean across to the left, level the fingertips near the table.
    turn = yaw + np.clip(12 * (pos[2] - 0.20), 0, 1)
    roll = 1.5 * max(0, pos[1]) * np.clip((pos[2] - 0.06) / 0.10, 0, 1)
    return _roll(turn, roll)


def _roll(turn, roll):
    c, s = np.cos(roll), np.sin(roll)
    return np.array([[1, 0, 0], [0, c, -s], [0, s, c]]) @ Arm.down(turn)


def _aloha(arm, row, home):
    hands = []
    for side, x in (("left/", 0.11), ("right/", 0.86)):
        arm.body(side + "base_link").pos = (x, 0, 0)
        grip = side + "gripper"
        # The ALOHA grasp sites point along local x. The controller expects z.
        arm.site(grip).quat = (0.707107, 0, 0.707107, 0)
        joints = [a.target for a in arm.actuators if a.name.startswith(side) and a.name != grip]
        # Stiffer position tracking with the model's original torque limits and damping.
        for j, kp in zip(joints, (350, 900, 800, 250, 250, 80)):
            servo = arm.actuator(j)
            servo.gainprm[0], servo.biasprm[1] = kp, -kp
        for name, most in row.get("torque", {}).get("most", {}).items():
            # As on the small arms: a row may cap a joint at what its real servos give. This file keeps the limit on the joint.
            arm.joint(side + name).actfrcrange = (-most, most)
        if "squeeze_n" in row:
            # One motor drives both jaws. The joint limit covers their combined force.
            drive = arm.actuator(grip)
            # Match the published force while keeping the old 36.5 ms to touch the block.
            drive.gainprm[0], drive.biasprm[1], drive.biasprm[2] = 2300, -2300, -170
            force = 2 * row["squeeze_n"]
            arm.joint(drive.target).actfrcrange = (-force, force)
        hands.append(dict(body="aloha", joints=["r_" + j for j in joints], home=[home[j] for j in joints],
                          site="r_" + grip, grip="r_" + grip, open=row["open"], close=row["close"], tip=row["tip"],
                          fingers=[f"r_{side}{jaw}_finger_link" for jaw in ("left", "right")]))
    return dict(hands[0], other=hands[1])


def _talos_stand(scene, arm, row, home):
    table = scene.geom("table")
    table.pos[0], table.size[0] = 0.60, 0.35
    arm.body("base_link").pos = row["base"]
    if "hip_roll" in row:
        # Lean over the supporting hand. Bend the lower hip's knee to keep both feet level.
        roll = row["hip_roll"]
        arm.body("base_link").quat = (np.cos(roll / 2), -np.sin(roll / 2), 0, 0)
        # The hips are 170 mm apart and the thigh and shin total 705 mm.
        bend = np.arccos(1 - 0.17 * np.sin(roll) / 0.705)
        row["pose"] = dict(row["pose"], leg_right_2_joint=roll, leg_left_2_joint=roll,
                           leg_left_3_joint=-bend, leg_left_4_joint=2 * bend, leg_left_5_joint=-bend)
    for servo in list(arm.actuators):
        if not servo.target.startswith(("arm_", "gripper_")):
            arm.delete(servo)
    for joint in list(arm.joints):
        if not joint.name.startswith(("arm_", "gripper_")):
            if joint.name in row["pose"]:
                mujoco.mju_axisAngle2Quat(joint.parent.quat, joint.axis, row["pose"][joint.name])
            arm.delete(joint)
        elif joint.name.startswith("gripper_"):
            joint.frictionloss, joint.damping[0], joint.armature = 0.01, 0.03, 0.001


def _lean_forward(yaw, angle, roll=0):
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, 0, -s], [0, 1, 0], [s, 0, c]]) @ _roll(yaw, roll)


def _talos_idle(pos, yaw):
    # The waiting left hand: closed, pointing forward and down and turned a little towards the middle.
    c, s = np.cos(-0.35), np.sin(-0.35)
    return np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]) @ _lean_forward(yaw, 1.15)


def _talos_reach(pos, yaw):
    # Keep each palm angled inwards, tipping forward only above the handover.
    return _lean_forward(yaw, max(0, 1.7 * (pos[2] - 0.11)), -np.sign(pos[1]) * 0.32)


def _talos_lift(height, rate, angle=0, limit=0.45):
    # Hold the grip steady near the bench, then bend the wrist as the load comes up.
    def reach(pos, yaw):
        return _lean_forward(yaw, min(limit, angle + rate * max(0, pos[2] - height)))
    return reach


# Things are held 14 mm higher in the working hand. With the usual grip point the lower edge of the wide pad came down on
# the table as the fingers closed and leaned on it with 130 to 380 N until the lift (in pushing, as the closed fingers
# slid along). For the jobs where that happened: tray, stack, wipe, handover, push.
TALOS_HIGH = dict(grip_at=0.257)
# Stand with the right shoulder facing the work. Keep the angle steady while
# picking up and putting down, then tip the hand forward to lift from the elbow.
TALOS_CARRY = dict(base=(0.043, 0.19, 0.411), pose=dict(torso_1_joint=0.018, torso_2_joint=0.213, head_1_joint=0.5),
                   start=((0.51, -0.13, 0.11), (0.45, 0.46, 0.11)),
                   rest=((0.39, -0.3, -0.4, -0.61, -1.2, -1.14, 0.05), (-1.2, 0.34, 1.1, -1.4, 1.6, 1.22, 0.2)),
                   reach=_talos_lift(0.13, 5, 0.55, 1.15),
                   left_neutral=-np.pi / 2)
TALOS_BLOCK = dict(TALOS_CARRY, spots=dict(neutral=0))
# Work at a bench the way a person does: the table 15 cm higher against the body, upper arms beside the body and a
# little out, elbows bent 60 to 95 degrees, forearms sloping gently down, the hand tipped forward at the wrist and
# further forward as it rises. The last wrist joint only bends 39 degrees each way, which is what sets these numbers:
# a steeper hand at the table needs a steeper forearm, a flatter one puts the fingertips into the table.
# Both hands wait in front of the body; the idle one stays there, closed and turned a little inwards.
TALOS_BENCH = dict(base=(0.0, 0.19, 0.26), pose=dict(torso_1_joint=0.0, torso_2_joint=0.10, head_1_joint=0.5),
                   start=((0.36, -0.10, 0.22), (0.40, 0.42, 0.18)),
                   rest=((-0.639, -0.357, 0.817, -1.909, -0.226, -0.227, 0.443), (0.478, 0.21, -0.586, -1.618, 0.123, -0.239, 0.247)),
                   reach=_talos_lift(0.03, 3.5, 0.5, 1.25), idle_reach=_talos_idle, shut=True, spots=dict(neutral=0), careful=True,
                   **TALOS_HIGH)
TALOS_PRESS = dict(TALOS_CARRY, base=(0.01, 0.21, 0.40), start=((0.48, -0.08, 0.115), (0.45, 0.46, 0.11)),
                   reach=_talos_lift(0.09, 3, limit=0.65))


def _talos_hook(y, height):
    # Start clear of the fixture, with the paired fingers facing the handle.
    return dict(TALOS_PRESS, base=(0.028, y, 0.408), pose=dict(torso_1_joint=0.259, torso_2_joint=0.1, head_1_joint=0.5),
                start=((0.52, -0.04, 0.205), (0.36, 0.55, 0.08)),
                rest=((0.47, -0.36, -0.61, -0.98, 1.30, 1.09, 0.07), TALOS_PRESS["rest"][1]),
                reach=_talos_lift(height, 2.37, limit=0.9))


def _talos(arm, row, home):
    hands = []
    for side, rest, start in zip(("right", "left"), row["rest"], row["start"]):
        # Freezing the torso makes the shoulder socket collide with its own joint.
        arm.add_exclude(bodyname1="torso_2_link", bodyname2=f"arm_{side}_1_link")
        joints = [f"arm_{side}_{i}_joint" for i in range(1, 8)]
        # Stiffer tracking with the stock torque limits. Wrist inertia smooths each turn under load.
        for joint in joints[-3:]:
            arm.joint(joint).armature = 0.03
        for joint, kp in zip(joints, (4000, 4000, 3000, 3000, 1200, 1000, 800)):
            servo = arm.actuator(joint + "_position")
            servo.gainprm[0], servo.biasprm[1] = kp, -kp
        grip = f"gripper_{side}_joint"
        servo = arm.actuator(grip + "_position")
        servo.gainprm[0], servo.biasprm[1], servo.biasprm[2] = 15, -15, -0.5
        fingers = [f"gripper_{side}_fingertip_{i}" for i in (1, 2, 3)]
        # Link each fingertip to the drive to keep the pads parallel.
        for finger in fingers:
            arm.add_equality(type=mujoco.mjtEq.mjEQ_JOINT, name1=finger + "_joint", name2=grip,
                             data=[0, -1] + [0] * (mujoco.mjNEQDATA - 2))
        # One flat pad spans the two fingers opposite the single finger.
        for finger, x, width in ((fingers[0], -0.032, 0.043), (fingers[2], 0, 0.014)):
            arm.body(finger + "_link").add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, pos=(x, -0.007, -0.008),
                                               size=(width, 0.002, 0.021), rgba=(0.30, 0.31, 0.33, 1))
        site = side + "_tcp"
        length = 0.265 if side == "left" and "support" in row else 0.243
        if side == "right":
            length = row.get("grip_at", length)     # how far from the wrist the working hand holds things
        arm.body(f"arm_{side}_7_link").add_site(name=site, pos=(0, 0, -length), quat=(0, 1, 0, 0), rgba=(0, 0, 0, 0))
        hands.append(dict(body="talos", joints=["r_" + j for j in joints], home=rest, start=start, reach=row.get("reach"),
                          site="r_" + site, grip="r_" + grip + "_position", open=0, close=-0.61, tip=row["tip"],
                          fingers=["r_" + f + "_link" for f in fingers], careful=row.get("careful", False)))
    for link in arm.equalities:
        link.solref[0], link.solimp[:2] = 0.003, (0.999, 0.9999)
    if "left_neutral" in row:
        hands[1].update(neutral=row["left_neutral"], reach=None)
    hands[1]["shut"] = row.get("shut", False)
    if "idle_reach" in row:        # the hand with nothing to do may hold itself differently from the working one
        hands[1]["reach"] = row["idle_reach"]
    if "support" in row:
        # Grip the near edge with the left fingertips, leaving the lid clear for the right.
        c, s = np.cos(row["support"]), np.sin(row["support"])
        hands[1]["reach"] = lambda pos, yaw: np.array([[1, 0, 0], [0, c, s], [0, -s, c]]) @ Arm.down(yaw)
    return dict(hands[0], elbow=row.get("elbow"), other=hands[1])


def _duo(arm, row, home):
    arm.body("base").pos[0] = row.get("stands_at", 0.04)
    hands = []
    for mount in ("right", "left"):
        side = mount + "_"
        hand, _ = _load(row["gripper"])
        hand.body("hand").quat = (0.92388, 0, 0, -0.382683)
        hand.body("hand").add_site(name="tcp", pos=(0, 0, 0.1034), rgba=(0, 0, 0, 0))
        for jaw in ("left", "right"):
            finger = hand.body(jaw + "_finger")
            # One flat rubber pad replaces the five overlapping contact boxes.
            pads = [g for g in finger.geoms if g.type == mujoco.mjtGeom.mjGEOM_BOX]
            pads[0].pos[1], pads[0].size[1] = 0.00475, 0.00475
            for pad in pads[1:]:
                hand.delete(pad)
        servo = hand.actuator("actuator8")
        kp, kv, most = BODIES["panda"]["squeeze"]
        most *= row.get("squeeze_more", 1)
        servo.gainprm[0], servo.biasprm[1], servo.biasprm[2] = 0.04 * kp / 255, -kp, -kv
        servo.forcerange = (-most, most)
        arm.attach(hand, prefix=side, site=arm.site(mount + "_attachment_site"))
        joints = [a.target for a in arm.actuators if a.name.startswith(mount + "_fr3v2_")]
        hands.append(dict(body="duo", joints=["r_" + j for j in joints], home=[home[j] for j in joints],
                          site="r_" + side + "tcp", grip="r_" + side + "actuator8",
                          open=255, close=0, tip=row["tip"],
                          fingers=[f"r_{side}{jaw}_finger" for jaw in ("left", "right")]))
    # A run's record says where it stood, if that isn't the usual place.
    away = round(1000 * (0.04 - arm.body("base").pos[0]))
    return dict(hands[0], other=hands[1], **(dict(stands=f"{away} mm further back than for the other jobs") if away else {}))


def _park(scene, arm, row, home):
    # Stand at the near edge, facing the work. Lock the wheels, torso and head.
    table = scene.geom("table")
    table.pos[0], table.size[0] = 0.60, 0.35
    if "table" in row:          # for a job done from the table's end: how far the top reaches, left and right
        near, far = row["table"]
        table.pos[1], table.size[1] = (near + far) / 2, (far - near) / 2
    base = arm.body("base")
    base.pos, base.quat = row["base"], row["rotation"]
    for servo in list(arm.actuators):
        if not servo.target.startswith(("left_arm", "right_arm", "gripper")):
            arm.delete(servo)
    for joint in list(arm.joints):
        if joint.name.startswith(("left_arm", "right_arm", "gripper")):
            continue
        if joint.name in row["pose"]:
            mujoco.mju_axisAngle2Quat(joint.parent.quat, joint.axis, row["pose"][joint.name])
        arm.delete(joint)
    # Keep the opposing sliders in step so closing the jaws doesn't shove the jar sideways.
    for link in arm.equalities:
        link.solref[0], link.solimp[:2] = 0.004, (0.99, 0.9999)


def _rainbow_pose(turn):
    # Turn the shoulders towards the work, keeping the eyes on the table.
    return dict(torso_2=0.74, torso_3=-0.52, torso_5=turn, head_0=-turn, head_1=0.48)


def _rainbow_stand(scene, arm, row, home):
    # Stand with the legs nearly straight under the body. The stances were found in a half-crouch (a reader called that
    # trunk a zigzag), so each is kept as written and the knee straightened here: the chest leans as it did, and the
    # base moves by what the thigh, 0.35 m from knee to hip, no longer carries forward, so the shoulders stay in place.
    if row.get("crouch"):
        return _park(scene, arm, row, home)
    pose, knee = row["pose"], 0.15
    was = pose.get("torso_2", 0.0)
    along, up = 0.35 * (np.sin(was) - np.sin(knee)), 0.35 * (np.cos(was) - np.cos(knee))
    turn = 2 * np.arctan2(row["rotation"][3], row["rotation"][0])
    base = np.array(row["base"]) + (along * np.cos(turn), along * np.sin(turn), up)
    _park(scene, arm, dict(row, base=base, pose=dict(pose, torso_2=knee, torso_3=was + pose.get("torso_3", 0.0) - knee)), home)


def _rainbow_tuck(arm, q, pull):
    # Use the spare joint to tuck the elbow in and down, leaving room to bend the wrist.
    side = arm.info["side"]
    elbow = arm.scratch.xanchor[arm.jnt[3]] - arm.scratch.xanchor[arm.jnt[0]]
    pull[0] += 2 * max(0, elbow[2] + 0.12)
    pull[1] += side * (6 * max(0, -side * elbow[1] - 0.132) - max(0, side * q[1] + 0.015))
    pull[5] -= max(0, q[5] - 1.89)


def _rainbow_reach(pos, yaw):
    # Let a high hand tip forward. Keep the jaws level down at the work.
    return _lean_forward(yaw, max(0, 3.5 * (pos[2] - 0.18)))


def _rainbow_square(base, start=(0.52, -0.10, 0.14), left=(0.43, 0.39, 0.16), **kw):
    # Face the work squarely for two-handed grips and straight pushes.
    return dict(base=base, pose=_rainbow_pose(0), reach=None, start=start, left=left,
                rest=((-1, -0.8, 0.75, -1.55, -1.12, 1.55, 0.5), (-0.2, 0.42, -0.3, -1.7, 0.5, 1.55, 1.9)), **kw)


def _rainbow(arm, row, home):
    hands = []
    reach = [row["reach"]] * 2
    if "level" in row:      # a stance like a person's at a table: the hand tipped forward; the right one turns with its forearm across the body
        reach = [_hand_level(*row["level"], side=row.get("side"), jaws=True), _hand_level(*row["level"], jaws=True)]
    for side, rest, elbow, hold in zip(("right", "left"), row["rest"], row.get("elbows", (None, None)), reach):
        # The shoulder housing overlaps its fixed socket at every angle.
        arm.add_exclude(bodyname1="link_torso_5", bodyname2=f"link_{side}_arm_0")
        joints = [f"r_{side}_arm_{i}" for i in range(7)]
        # As on TALOS, a little simulated wrist inertia limits slip during a lift.
        for i in (4, 5, 6):
            arm.joint(f"{side}_arm_{i}").armature = 0.03
        fingers = [f"ee_finger_{side[0]}{i}" for i in (1, 2)]
        # The file reuses one finger mesh on both jaws. Face the pads inwards on both hands.
        for name, sign in zip(fingers, (1, -1)):
            finger = arm.body(name)
            finger.pos[0] = sign * 0.003
            if sign < 0:
                finger.quat = (0, 0, 0, 1)
                finger.joints[0].axis[0] = -1
            for geom in finger.geoms:
                if geom.contype:
                    geom.type = mujoco.mjtGeom.mjGEOM_MESH
        # Use the actual wrist surfaces. The oversized spherical covers collide during a pass.
        wrist = arm.body(f"link_{side}_arm_5")
        for geom in list(wrist.geoms):
            if geom.contype:
                if geom.meshname:
                    geom.type = mujoco.mjtGeom.mjGEOM_MESH
                else:
                    arm.delete(geom)
        # Track a turn and release with less damping, keeping the original torque limits.
        for i in range(1, 8):
            arm.actuator(f"{side}_arm_{i}_act").biasprm[2] = -45 if i == 7 else -120
        arm.actuator(side + "_finger_act").biasprm[2] = -60
        # Angle the second hand in for clearance, but press with both fingertips flat.
        angle = row.get("inward", 0.30)
        c, s = np.cos(angle / 2), np.sin(angle / 2)
        quat = (s, -c, c, s) if side == "left" else (0, 1, 1, 0)
        site = side + "_tcp"
        arm.body(f"link_{side}_arm_6").add_site(name=site, pos=(0, 0, row["tip"] - 0.2606),
                                               quat=quat, rgba=(0, 0, 0, 0))
        hands.append(dict(body="rby1", joints=joints, home=rest, elbow=elbow, reach=hold, posture=row.get("posture"),
                          side=1 if side == "right" else -1,
                          site="r_" + site, grip=f"r_{side}_finger_act",
                          open=row["open"], close=0, tip=row["tip"], fingers=["r_" + f for f in fingers]))
    return dict(hands[0], start=row["start"], other=dict(hands[1], start=row["left"]))


# The small arms' wrist turns about 160 degrees each way (SO-ARM100 160 and 160, SO-101 157 and 163). Carrying towards the
# blue block with the hand a quarter turn the usual way runs it into its stop (traced on the SO-ARM100) and the block lands
# 17 to 19 mm off. On the stack and the sort they take the quarter turn the other way: with blocks deeper than wide the
# stack goes from none to all of its starts, the sort from none to all with 30 by 45 mm. The tray lies where the usual way is free.
SO_TURN = dict(spots=dict(quarter=np.pi / 2))


def _so_lean(radius, z):
    return max(0, 8 * (z - 0.15), 6 * (radius - 0.26) + 2 * max(0, z - 0.1))


def _koch_lean(radius, z):
    # The short forearm needs more tilt both down at the table and high over it.
    outward = 9 * (radius - 0.21) + 4 * max(0, z - 0.09) + 3 * max(0, 0.07 - z)
    return min(np.pi / 2, max(0, 4 * (z - 0.15), outward))


def _bench(arm, frame, row, joints, job):
    # Bring a short arm up to the work, facing along the table.
    base, frame.pos, frame.quat, centre, size = row["stand"]
    # Set the stand farther back for jobs with a large fixture.
    frame.pos[0] = row.get("stand_x", {}).get(job, frame.pos[0])
    h = frame.pos[2] / 2
    if h > 0:
        arm.body(base).add_geom(type=mujoco.mjtGeom.mjGEOM_BOX, pos=(*centre, -h),
                                size=(*size, h), rgba=(0.35, 0.38, 0.42, 1))
    if "tracking" in row:
        # Keep the model's original torque limits.
        kp, kv = row["tracking"]
        for j in joints:
            servo = arm.actuator(j)
            servo.gainprm[0], servo.biasprm[1], servo.biasprm[2] = kp, -kp, -kv
    for name, most in row.get("torque", {}).get("most", {}).items():
        # The model file allows a servo more torque than the real one has.
        arm.actuator(name).forcerange = (-most, most)
        if "joints_assumed" in row:
            arm.joint(name).armature, arm.joint(name).frictionloss = row["joints_assumed"]["inertia"], row["joints_assumed"]["friction"]


def other_stance(key, job, settings):
    """The second way a robot may stand for a job, or None. A hand tipped forward like a person's holds a cube well, but turned
    to the narrow side one jaw comes down on top, and a tall block tips. So a stance may name another one that is only good
    at the job: "odd" for blocks longer than wide or 100 mm and taller, "tall" with the height in mm from which it counts.
    Returns the smallest change to the usual job that calls for it, and the stance."""
    stance = BODIES[key].get("stance", {}).get(job, {})
    size, depth, height = ((settings or {}).get(k) or 0 for k in ("size", "depth", "height"))
    if "odd" in stance and depth and depth != size:
        return dict(depth=41), stance["odd"]
    if "odd" in stance and height >= 100:
        return dict(height=100), stance["odd"]
    if "tall" in stance and height >= stance["tall"][0]:
        return dict(height=stance["tall"][0]), stance["tall"][1]
    return None


# The G1 at a table the way a person stands at one: upright with a slight lean, upper arms beside the body and a little
# out, elbows at about a right angle, forearms forward, palms down, wrists straight. The hand tips forward as it rises
# (level), and turns inwards with the forearm when it reaches across the body (side). The arm with nothing to do is held
# the same way in front of the body, fingers only slightly curled (curled more they read as a claw).
# Both hands start with the forearm about level, the grip point some 15 cm over the table: the fingers hang 4 cm below it
# and must clear whatever stands there (a button 6 cm high can be right under the hand). The idle arm is drawn back a
# little further, so its hand stays at the near edge of the work.
G1_REST = (0.0, -0.18, 0.03, -0.32, -1.41, 0, 0.05)
G1_IDLE = dict({"left_shoulder_pitch_joint": 0.25, "left_shoulder_roll_joint": 0.14, "left_shoulder_yaw_joint": -0.01,
                "left_elbow_joint": -0.32, "left_wrist_roll_joint": 1.43, "left_wrist_pitch_joint": 0, "left_wrist_yaw_joint": -0.1},
               **{f"left_hand_{j}_joint": q for j, q in (("index_0", -0.3), ("index_1", -0.25), ("middle_0", -0.3),
                                                         ("middle_1", -0.25), ("thumb_0", 0.0), ("thumb_1", 0.2), ("thumb_2", 0.1))})
G1_TABLE = dict(pelvis=(0.15, 0.10, 0.10), lean=0.2, turn=0.0, rest=G1_REST, idle=G1_IDLE,
                elbow=(0.0, -0.24, 0.03, -0.07, -1.41, 0, 0.05),     # a little further out than at rest, or the upper arm brushes the chest
                level=(0.03, 3.5, 0.6), side=(-0.06, 3.0, 1.0))
# Block on the right, tray or base on the left: the chest is turned a little towards them, or the right arm cannot reach across.
# Tipped further (5 a metre, up to 1.2) the fingers stay in line with the forearm when the hand is high, which looks best,
# but a carried block then slides 6 to 7 mm in the hand and the tray job drops it twice in 60. This is as far as it goes cleanly.
G1_ACROSS = dict(G1_TABLE, turn=0.3, level=(0.03, 4.0, 0.9))
# For the tray the upper arm is held a little further from the chest: at the far end of the range it leaned on it with
# 54 to 131 N. The stack keeps the usual elbow: with this one its block slides 5 mm in the fingers where it slid 3.
# Its hand points straight down up to 14 cm over the table and tips forward only above that. Tipping from 3 cm up, a block
# 100 mm or taller slid 10 to 20 mm in the fingers and tipped over in the tray. The stack keeps the early tip: with the late
# one it lost two of 60 fresh starts and leaned on the chest more often.
G1_TRAY = dict(G1_ACROSS, level=(0.14, 4.0, 0.9), elbow=(0.0, -0.40, 0.03, -0.07, -1.41, 0, 0.05))
# The drawer is pulled straight towards the right shoulder, so the elbow passes beside the body and not into the chest.
# Nothing is carried here, so the hand can tip all the way and stay in line with the forearm when it backs away.
# It stands 4 cm further left than first tried: with the drawer far to the right the forearm came back against the chest.
# The hand takes the handle 15 mm lower and 6 mm nearer than first tried. Higher up the fingers closed over the top of the
# pull and slid off as soon as the drawer was heavy (2.3 kg inside: three tries, none held).
G1_PULL = dict({k: v for k, v in G1_TABLE.items() if k != "side"}, pelvis=(0.13, 0.17, 0.10), level=(0.03, 5.0, 1.2),
               spots=dict(hook=(0.2 - np.pi / 2, (-0.008, -0.0347, -0.010))))
# Wiping sweeps 45 cm across the table, so the idle hand is held out at the left, clear of the sponge's path, and the
# robot stands closer and lower. Not finished: with the sponge starting more than about 50 mm to the right the arm still
# straightens and the wrist meets its stop. On 60 fresh starts 40 pass (live 20) and it presses on itself in 26 (live 45).
G1_WIPE = dict({k: v for k, v in G1_PULL.items() if k != "spots"}, pelvis=(0.18, 0.10, 0.05),
               idle=dict(G1_IDLE, left_shoulder_pitch_joint=-0.103, left_shoulder_roll_joint=0.081, left_shoulder_yaw_joint=0.411,
                         left_elbow_joint=-0.176, left_wrist_roll_joint=1.459, left_wrist_pitch_joint=0, left_wrist_yaw_joint=0))


# The RB-Y1 at a table like a person: the shoulders 9 cm lower against the table and 10 cm further back than before, the chest turned
# a little towards the work, upper arms beside the body, elbows near a right angle. The hand is tipped forward 52 degrees
# at the table and further as it rises, so the wrist stays nearly straight (it was bent a right angle, the hand pointing
# straight down from a level forearm). The right hand turns with its forearm when it reaches across the body. The idle
# hand is held in front of the body the same way. Both start where their rest pose puts them.
# The idle hand is held low at the left, 8 cm over the table and some 30 cm from the working hand.
# The tilt stays the same up to 14 cm over the table and grows only above that. A tall block is put down higher than it
# was picked up; with a tilt that grew from 3 cm the hand was tipped a few degrees further there, twisted the block
# against the tray floor and threw it out when the jaws opened (blocks 70 and 80 mm tall). Growing at 3.5 rad per metre
# and no faster: at 8 a 2.9 kg block slid out of the jaws on the way up.
# Not cured: blocks 100 mm and taller. The tipped fingers reach less far down a block's side and the palm lands on top.
RBY1_TABLE = dict(base=(-0.32, 0.19, -0.76), pose=_rainbow_pose(0.25),
                  level=(0.14, 3.5, 1.3, 0.9), side=(-0.08, 2.5, 0.9), posture=None, start="rest", left=(0.33, 0.52, 0.08),
                  rest=((0.10, -0.14, -0.29, -1.85, -0.1, 0.37, -1.6), (0.105, 0.42, -0.33, -1.9, -0.1, 0.05, 1.84)))


def _piper(scene, arm, row, home):
    # Table mount. Keep the model's travel where it is narrower than the maker's.
    for j, gains in enumerate(((1200, 55), (1200, 55), (800, 32), (250, 6), (250, 6), (150, 2)), 1):
        motor = arm.actuator(f"joint{j}")
        kp, kv = gains
        motor.gainprm[0], motor.biasprm[1:3] = kp, (-kp, -kv)
    arm.joint("joint4").range[0] = np.deg2rad(-100)
    arm.joint("joint6").range = np.deg2rad((-170, 170))
    # One drive shared by the linked fingers. Assume the rated force is per side.
    servo = arm.actuator(row["grip"])
    servo.gainprm[0], servo.biasprm[1:3] = 8000, (-8000, -45)
    servo.forcerange = (-80, 80)
    arm.equalities[0].solref[:2] = (0.002, 1)
    for name in ("link7", "link8"):
        for g in arm.body(name).geoms:
            if g.type == mujoco.mjtGeom.mjGEOM_BOX:
                g.solref[:2], g.solimp[:3], g.priority, g.condim = (0.004, 1), (0.95, 0.99, 0.001), 1, 4


BODIES = {
    "panda": dict(arm="panda", gripper="franka_hand", force=FRANKA_FORCE, opening=(0.08, 0.078), name="Franka Panda", about="7 joints, 80 mm gripper", file="franka_emika_panda/panda.xml",
                  tcp=("hand", (0, 0, 0.1034)), grip="actuator8", open=255, close=0,
                  # Franka Hand manual p. 12: set the middle of 30–70 N. A 40 mm block gets 50 N per side.
                  closing=0.04 / 0.05, squeeze=(7000, 120, 100), tip=0.0089),
    "ur5e": dict(arm="ur5e", gripper="robotiq_2f85", name="UR5e", about="6 joints, Robotiq 85 mm gripper", file="universal_robots_ur5e/ur5e.xml",
                 mount="attachment_site", hand=ROBOTIQ),
    # A pair no maker sells: the UR5e's arm and flange with the Panda's hand. 20 starts on each of its 30 one-armed jobs:
    # 574 of 600 pass. 28 jobs pass all 20, the crank 14, the door none (never.json). Since the crank's hold rule was
    # put right on 29 December (a dip in the force reading no longer counts as letting go) the crank passes 20 too.
    "ur5e_franka": dict(arm="ur5e", gripper="franka_hand", name="UR5e with Franka Hand", about="6 joints, the Panda's 80 mm gripper on another maker's arm",
                        file="universal_robots_ur5e/ur5e.xml", mount="attachment_site", hand=FRANKA_HAND),
    "allegro": dict(arm="ur5e", gripper="allegro", name="UR5e with Allegro Hand", about="Three fingers and a thumb. Pinches with two fingers against the thumb.",
                    file="universal_robots_ur5e/ur5e.xml", mount="attachment_site", hand=ALLEGRO,
                    # The crank stays on its never list (about 40 trials with both fingered hands on the centred start, 30 December
                    # 2026). In its usual pinch the thumb doesn't reach the 18 mm handle: the index alone touches it, with 0.4 N.
                    # With finger angles fitted to put three tips round the handle's middle it turns 175 degrees in one grip and
                    # slides 20 mm (5 allowed): the fingers push the handle round on its pin as they close. Two or three fingertips
                    # on soft joints don't hold a thin round handle that turns freely, it rolls in the grip. A grip with the
                    # fingers wrapped round the handle is the thing to try; it would help at the key and the bolt too.
                    # The side of the thumb leads the push. Hook the pull between index and middle fingers.
                    # keep_grip=0: this hand turns for every block that is not square, as it always did. Keeping its grip on a
                    # block 30 percent off square it sorted 3 and 4 of 20 where turned it sorts 20 (29 Dec, 20 starts).
                    spots=dict(grip_across_x=True, push=(0, 0.073), hook=(np.pi / 2, (0, 0.014, 0)), keep_grip=0),
                    poses=dict(
                        # Point the index straight down, allowing for give under load.
                        button=dict(tcp=(0.1194, 0.045, 0.015), tip=0.012,
                                    close=(0, 1.57, 0, 0,  0, 0.4, 1.35, 1.4,  0, 0.4, 1.35, 1.4,  0.82, 1.13, 1.30, -0.16)),
                        # Spread three tips around the dial and curl slightly in the direction of the turn.
                        knob=dict(tcp=(0.099, 0.020, 0.008),
                                  close=(-0.056, 1.097, 0.961, 0.103,  0.088, 1.014, 0.928, 0.04,
                                         0, 0.5, 1, 0.45,  1.052, 0.888, 1.268, -0.114)),
                        drawer=dict(open=(0.2,) + ALLEGRO["open"][1:], close=(-0.35,) + ALLEGRO["close"][1:]))),
    "leap": dict(arm="iiwa", gripper="leap", name="KUKA iiwa 14 with LEAP Hand",
                 about="Three fingers and a thumb. Pinches with the index finger and thumb.",
                 file="kuka_iiwa_14/iiwa14.xml", mount="attachment_site",
                 # The crank stays on its never list (30 December 2026, see the Allegro's entry). Its usual pinch presses the
                 # 18 mm handle with 0.5 to 1.3 N, where it presses a 40 mm block with 4 N, and takes it at its top edge.
                 # Closed 1.5 to 3 times as far it winds the full turn and stops at the mark but slides 6 to 14 mm (5 allowed).
                 # Finger angles fitted to put two or three pads opposite each other on the handle's middle lose it after 89 to
                 # 349 degrees, at 4, 6, 8 and 12 N, and with joints three times as stiff. What slides: the handle turns about
                 # its own axis inside the fingertips when the push points along the pinch and one pad unloads.
                 hand=dict(file="leap_hand/right_hand.xml", opening=(0.057, 0.199), palm=("palm", (0.05, -0.035, 0.015)), tip=0.017,
                           tcp=(-0.033, 0.008, -0.141), quat=(0, 1, 1, 0), kp=3, pads="_ds",
                           force=_ours(4, 1, 7.5, "twice the usual, the model's finger motors have no limit of their own",
                                       " (its makers give none; a lab at NYU measured a thumb-to-index pinch of 2.45 N, RUKA paper, table III)"),
                           # Index, middle, ring, thumb. Keep the two spare fingers clear of the rim.
                           open=(1, 0, 0.7, -0.24,  0.45, 0, 0.7, 0.3,  0.45, 0, 0.7, 0.3,  1.495, 0, 0.25, -0.25),
                           close=(1.476, 0.001, 0.482, -0.272,  0.45, 0, 0.7, 0.3,  0.45, 0, 0.7, 0.3,  1.492, 0, 0.64, -0.572))),
    "xarm7": dict(arm="xarm7", gripper="xarm_gripper", force=_ours(32, 8, 32, "the usual 32 N", " (UFACTORY's gripper manual, p. 34, gives 30 N at most; on this gripper position and speed can be set, force cannot)"), opening=(0.0888, 0.141), name="xArm 7", about="7 joints, xArm gripper", file="ufactory_xarm7/xarm7.xml",
                  # A 40 mm block holds near 32 N per side. No maker speed in mm/s found, so keep the close command.
                  site="link_tcp", grip="gripper", open=0, close=255, tip=0.001, most=3.2, hinge=0, damping=0.5),
    "gen3": dict(arm="gen3", gripper="robotiq_2f85", name="Kinova Gen3", about="7 joints, Robotiq 85 mm gripper", file="kinova_gen3/gen3.xml",
                 # The drawer: with the hand over the middle of the bar its inner finger came down on the cabinet with 84 to 195 N, 6 of 20. 1, 2 and 3 mm
                 # further in it touches nothing (1 January 2027).
                 mount="pinch_site", hand=ROBOTIQ, spots=dict(peg_speed=0.02, hook=(np.pi / 2, (0.002, 0, 0)))),
    "iiwa": dict(arm="iiwa", gripper="robotiq_2f85", name="KUKA iiwa 14", about="7 joints, Robotiq 85 mm gripper", file="kuka_iiwa_14/iiwa14.xml",
                 mount="attachment_site", hand=ROBOTIQ, spots=dict(scoop_tilt=-0.1, plug_turn_time=1.2)),
    # The Franka Hand on the other two arms with a bolted hand. The real Gen3 needs an adapter plate for a 50 mm flange;
    # none is modelled, the hand sits where the Robotiq does. 20 starts on each of the 30 one-armed jobs: Gen3 577 of 600
    # (pour 4, crank 13, the rest 20), KUKA 580 of 600 (the crank never, as with its own gripper; the rest 20).
    # With the crank's hold rule put right the same day, the Gen3 pair's crank passes 20 of 20.
    "gen3_franka": dict(arm="gen3", gripper="franka_hand", name="Kinova Gen3 with Franka Hand", about="7 joints, the Panda's 80 mm gripper on another maker's arm",
                        file="kinova_gen3/gen3.xml", mount="pinch_site", hand=FRANKA_HAND, spots=dict(peg_speed=0.02)),
    "iiwa_franka": dict(arm="iiwa", gripper="franka_hand", name="KUKA iiwa 14 with Franka Hand", about="7 joints, the Panda's 80 mm gripper on another maker's arm",
                        file="kuka_iiwa_14/iiwa14.xml", mount="attachment_site", hand=FRANKA_HAND, spots=dict(scoop_tilt=-0.1, plug_turn_time=1.2)),
    "so100": dict(force=_ours(66, 16.5, 66, AT_LIMIT, " (its makers give none; with motors: maker, the real servo's limit, it presses with about 35 N, so the model is the stronger)", motors=35), opening=(0.048, 0.087), name="SO-ARM100", about="The SO-101's predecessor, 5 joints and one moving jaw", file="trs_so_arm100/so_arm100.xml",
                  tcp=("Fixed_Jaw", (-0.016, -0.091, 0)), grip="Jaw", open=0.85, close=-0.15, tip=0.0154,
                  stand=("Base", (0.2598, 0, 0.10), (0.707107, 0, 0, 0.707107), (0, -0.023), (0.056, 0.05)),
                  tracking=(350, 12), quat=(0.5, 0.5, -0.5, 0.5), pads="_Jaw", jaw=(0, -0.04, -0.016), lean_out=_so_lean,
                  # Turned a little so the fixed jaw pushes straight.
                  stance=dict(stack=SO_TURN, sort=SO_TURN),
                  # keep_grip=42: it keeps its grip on a 40 mm side, but on 44 mm in its 48 mm jaw it sorted 9 of 20 where
                  # turned it sorts 15, and lost 2 of 20 on the tray (29 Dec, 20 starts). The SO-101 holds 44 mm and has no line.
                  spots=dict(push=(0, 0.044), push_turn=1.65, jar_clear=0.052, jar_aside=0.006, cupboard_x=0.52, door_approach=1.3, keep_grip=42,
                             # drawer_free: as it lets go the hand moves 4 mm back, to the middle of the bar. Its moving jaw opens towards
                             # the drawer's front and hit it with 94 N when the drawer stood 51 to 53 mm to the side (1 January 2027).
                             drawer_free=0.004)),
    "so101": dict(force=_ours(55.5, 14, 55.5, AT_LIMIT, " (its makers give none; with motors: maker, the real servo's limit, it presses with about 35.5 N, so the model is the stronger)", motors=35.5), opening=(0.048, 0.086), name="SO-101", about="Successor of the SO-ARM100, 5 joints and one moving jaw",
                  file="robotstudio_so101/so101.xml",
                  stand=("base", (0.266, 0, 0.10), (1, 0, 0, 0), (0.015, 0), (0.056, 0.055)),
                  # door=0.125: at 0.165 its shoulder stood 15 mm inside the cupboard and it opened the door in none of 20 starts.
                  stand_x=dict(door=0.125, table=0.245),
                  tcp=("gripper", (0.016, 0, -0.09)), quat=(0, 1, -1, 0), grip="gripper", open=0.85, close=-0.15,
                  tip=0.0141, jaw=(0, 0.04, 0.016), lean_out=_so_lean, tracking=(350, 12),
                  stance=dict(stack=SO_TURN, sort=SO_TURN),
                  # sort_release: it lets a sorted block go 15 mm above the tray floor, not 25: from higher a block 52 mm
                  # high still touched its one moving jaw as the hand left (0 -> 20 of 20 starts, 30 Dec; fell-short piece).
                  spots=dict(push=(0, 0.044), push_turn=1.65, jar_clear=0.052, jar_aside=0.006, sort_release=0.015)),
    "koch": dict(force=_ours(12.5, 6, 12.5, "where its gripper servo stalls (0.52 N m at 5 V, ROBOTIS)", " (no maker gives a grip force; servo torque over jaw length gives about 10 N)"), opening=(0.048, 0.044), name="Koch low-cost arm", about="Small arm with 5 joints and one moving jaw. Its grip is weak: we estimate 12.5 N on a 40 mm block.",
                 file="low_cost_robot_arm/low_cost_robot_arm.xml",
                 stand=("base_link", (0.39, -0.005, 0.11), (0, 0, 0, 1), (0.04, 0), (0.04, 0.05)),
                 stand_x=dict(door=0.205, carry=0.33, lever=0.36, scoop=0.36, table=0.31),
                 tcp=("gripper_static_finger", (-0.068, -0.015, 0)), quat=(0, 1, 0, -1), grip="gripper", open=-1.05,
                 close=0.03, tip=0.001, jaw=(1, 0.022, -0.015), lean_out=_koch_lean, tracking=(450, 28),
                 pads="finger", start=(0.47, 0, 0.22),
                 # From the maker. The model file allows 87 Nm on the first three joints and 12, 10 and 5 on the others. The real
                 # arm has small hobby servos; each joint gets its servo's stall torque, the most it gives at a standstill.
                 torque=dict(most=dict(base_rotation=1.5, pitch=1.5, elbow=0.52, wrist_pitch=0.52, wrist_roll=0.52, gripper=0.52),
                             source="ROBOTIS e-Manual: the XL430-W250 stalls at 1.5 Nm at 12 V (its own page); the XL330-M288 at 0.52 Nm "
                                    "at 5 V (the comparison table of the XL330 and XC330 family). LeRobot's koch_follower puts an "
                                    "XL430-W250 on each of the first two joints and an XL330-M288 on the other four."),
                 # Assumed by us, no maker's figure. The model file adds 0.5 kg m2 of inertia and 0.2 Nm of friction to every
                 # joint: a flywheel some fifty times heavier than the 0.23 kg arm, which only the file's 87 Nm could turn.
                 # With these the real servos move the arm about as fast as before. Scored on 29 December 2026: 203 passes of
                 # 520 (the 26 jobs for one arm, 20 starts, Script, live tracking), against 216 with the file's strength. It stacks nothing
                 # any more and is worse at the drawer, bolt, cap, knob, plug and wiping; key and sorting got better.
                 # With real limits on the file's flywheel only 41 of 400 passed (20 of those jobs).
                 joints_assumed=dict(inertia=0.005, friction=0.02),
                 # keep_grip=0: this arm turns for every block that is not square, as it always did. Keeping its grip it stacked
                 # none of 20 where turned it stacks 18 and 15 (blocks 10 and 30 percent shallower, 29 Dec, 20 starts).
                 # sort_overlap: on a sorting block lower than the usual 40 mm its fingers keep the 18 mm they have on the usual one
                 # (blocks 28 and 32 mm high: 0 -> 19 and 18 of 20 starts, 30 Dec).
                 spots=dict(neutral=np.pi / 2, push=(0, 0.049), push_turn=0, jar_clear=0.052, keep_grip=0, sort_overlap=0.018)),
    "aloha": dict(force=_ours(27.9, 7, 27.9, "the 27.9 N its designers measured at the tips", " (ALOHA 2 paper, Fig. 4: one figure measured by its designers, no range)"), opening=(0.058, 0.15), name="ALOHA", hands=2, about="Two arms facing each other, each with a 58 mm gripper",
                  # ALOHA 2: 28 N per side on a 40 mm block. No maker speed found, so keep the close command.
                  squeeze_n=27.9, file="aloha/aloha.xml", pair=_aloha, open=0.037, close=0.002, tip=0.0162,
                  spots=dict(drawer_x=0.54)),
    "talos": dict(force=_ours(29.5, 7.5, 65.5, HEADROOM, " (PAL's data sheet names one motor with a current limit and no force)"), opening=(0.084, 0.136), name="PAL TALOS", hands=2, posed=True, about="Fixed hips and two three-finger grippers with simulated flat pads",
                  file="pal_talos/talos_position.xml", setup=_talos_stand, pair=_talos, pads="_fingertip_",
                  base=(0.06, 0.095, 0.47), pose=dict(torso_1_joint=0.53, torso_2_joint=0.23, head_1_joint=0.5),
                  start=((0.48, -0.14, 0.135), (0.4, 0.43, 0.10)),
                  rest=((0.55, -1.15, 1.2, -1.4, -0.9, 0, 0.4), (-1.2, 0.34, 1.1, -1.4, 1.6, 1.22, 0.2)),
                  stance=dict(tray=TALOS_BENCH,
                             
                              # Stacking stands 6 cm further left: with the block far to the right the right elbow struck the hip.
                              # keep_grip: for a block deeper than wide the task turns the hand a quarter, and turned this hand loses
                              # the block in this stance (0 of 18). It keeps its usual grip while the deeper side fits (18 of 18).
                              stack=dict(TALOS_BLOCK, base=(0.043, 0.25, 0.411), spots=dict(neutral=0, keep_grip=80), **TALOS_HIGH),
                              lid=dict(TALOS_CARRY, reach=_talos_lift(0.13, 5, 0.44, 1.15)),
                              cups=TALOS_CARRY, bolt=TALOS_CARRY,
                              peg=dict(TALOS_CARRY, start=((0.51, -0.13, 0.17), (0.45, 0.46, 0.11)), reach=_talos_lift(0.14, 5, 0.55, 1.15)),
                              button=TALOS_PRESS, switch=TALOS_PRESS,
                              # Put the pair of fingers behind the drawer pull.
                              drawer=dict(TALOS_PRESS, rest=((0.39, -0.3, -0.4, -0.61, 1.95, 1.14, -0.05), TALOS_PRESS["rest"][1]),
                                          spots=dict(hook=(-np.pi / 2, (0, 0.001, 0)))),
                              sequence=dict(TALOS_PRESS, spots=dict(neutral=np.pi / 2)),
                              knob=dict(TALOS_PRESS, spots=dict(dial=(-1.57, -1.27))),
                              door=_talos_hook(0.27, 0.105), lever=_talos_hook(0.32, 0.115),
                              push=dict(TALOS_BLOCK, base=(0.05, 0.125, 0.40), pose=dict(torso_2_joint=0.20, head_1_joint=0.5),
                                        start=((0.48, -0.18, 0.15), (0.45, 0.46, 0.11)), reach=_talos_lift(0.055, 4, 0.155, 0.65), **TALOS_HIGH),
                              wipe=dict(TALOS_BLOCK, start=((0.44, -0.18, 0.10), (0.45, 0.46, 0.11)), **TALOS_HIGH),
                              scoop=dict(TALOS_CARRY, reach=_talos_lift(0.13, 5, 0.59, 1.15)),
                              handover=dict(TALOS_HIGH, base=(0.01, 0, 0.385), pose=dict(torso_2_joint=0.18, head_1_joint=0.5),
                                            start=((0.49, -0.21, 0.10), (0.49, 0.21, 0.10)), reach=_talos_reach,
                                            rest=((1.15, -0.2, -1.1, -1.55, -1.57, -1.2, 0), (-1.15, 0.2, 1.1, -1.55, 1.57, 1.2, 0))),
                              loosejar=dict(base=(0.075, 0.1449, 0.463), hip_roll=0.26,
                                            pose=dict(torso_1_joint=-0.26, torso_2_joint=0.388, head_1_joint=0.5),
                                            start=((0.45, -0.18, 0.19), (0.44, 0.09, 0.15)), support=0.923,
                                            # Turn the lid upright, then lean out to put it down beside the jar.
                                            reach=lambda pos, yaw: _roll(yaw, 2 * min(0, pos[1] + 0.18)),
                                            rest=((1.15, -0.2, -1.1, -1.55, -1.57, -1.2, 0), (-1, 1, -0.4, -1.2, 0.3, -0.6, -0.4)))),
                  spots=dict(neutral=-np.pi / 2, jar_side=True, peg_speed=0.02, far=(0.46, 0.28), meet=(0.46, 0, 0.11),
                             push_turn=0, push=(0, 0.06), hook=(-np.pi / 2, (0, 0, 0))), tip=0.0155),
    "duo": dict(force=FRANKA_FORCE, opening=(0.08, 0.078), name="Franka FR3 Duo", hands=2, about="Two arms on one stand, each with a Panda gripper",
                file="franka_fr3_duo/fr3_duo.xml", pair=_duo, gripper="franka_emika_panda/hand.xml",
                # The knife's handle lies 350 mm out. From its usual place the right hand was still 100 mm off after two seconds and came down on the blade.
                stance=dict(table=dict(stands_at=-0.02)),
                closing=0.04 / 0.05, pads="finger", tip=0.0089),      # the Panda's hand, so its force and speed
    "rby1": dict(force=_ours(15, 4, 40, HEADROOM, " (Rainbow gives 30 N typical for a heavier gripper it sells as an option, none for this one)"), opening=(0.08, 0.09), name="Rainbow RB-Y1", hands=2, about="Fixed base and torso, two arms with parallel grippers",
                 file="rainbow_robotics_rby1/rby1a_1.2.xml", setup=_rainbow_stand, pair=_rainbow, pads="ee_finger_",
                 base=(-0.255, 0.14, -0.672), rotation=(1, 0, 0, 0), pose=_rainbow_pose(0.34),
                 reach=_rainbow_reach, posture=_rainbow_tuck,
                 start=(0.52, -0.05, 0.14), left=(0.42, 0.43, 0.13),
                 stance=dict(table=dict(base=(-0.18, 0.19, -0.725), pose=_rainbow_pose(0.4)),
                             sort=dict(base=(-0.18, 0.19, -0.725), pose=_rainbow_pose(0.4)),
                             button=dict(RBY1_TABLE, spots=dict(closed_tip=0.0159)),      # its fingers, closed on nothing, end 1.9 mm further down than round a part
                              stack=RBY1_TABLE,
                             tray=dict(RBY1_TABLE,
                                       odd=dict(base=(-0.216, 0.23, -0.675), pose=_rainbow_pose(0.30), crouch=True)),
                             # The lid keeps the half-crouch for now. It slides 11 to 13 mm in the jaws on every run, and whether it
                             # then lands level hangs on a hair: with the base moved 0.02 mm, 15 of the 20 starts pass, not 20.
                             # Straight legs move the shoulders by less than that, and 14 passed.
                             lid=dict(base=(-0.205, 0.15, -0.70), pose=_rainbow_pose(0.24), crouch=True),
                             cap=dict(base=(-0.255, 0.16, -0.66), pose=_rainbow_pose(0.27), reach=None),
                             scoop=dict(base=(-0.22, 0.155, -0.69)),
                             door=_rainbow_square((-0.11, 0.05, -0.68)), lever=_rainbow_square((-0.12, 0.06, -0.722)),
                             dustpan=_rainbow_square((-0.205, 0.06, -0.72)),
                             handover=_rainbow_square((-0.19, 0.04, -0.68), left=(0.46, 0.33, 0.13)),
                             loosejar=_rainbow_square((-0.185, -0.11, -0.675), (0.51, -0.16, 0.14), (0.44, 0.30, 0.13)),
                             steady=_rainbow_square((-0.16, 0, -0.72), inward=0),
                             # Carrying the tray keeps the stance from before the upright posture: with the new one a handle slips.
                             carry=dict(base=(-0.286, -0.07, -0.695), rotation=(0.9993, 0, 0, 0.0375),
                                        pose=dict(torso_2=0.9, torso_3=-0.42, torso_4=-0.24, head_1=0.3),
                                        rest=((-1.6, -0.8, 0.75, -1.45, -1.15, 1.6, 0.45), (-1.1, 1.12, -0.5, -1.85, 1.25, 1.65, 2.1)),
                                        reach=None, posture=None, start=(0.54, 0, 0.23), left=(0.43, 0.39, 0.16),
                                        spots=dict(far=(0.48, 0.41), tray_along_y=0.285))),
                 # Grip the near side of the jar to leave space between the palm and the glass.
                 spots=dict(far=(0.48, 0.41), tray_along_y=0.285, tray_motion=(0.18, 1.5, 5.7), scoop_tilt=-0.1,
                            jar_grip=((0, 1, 0), -np.pi / 2, -0.85, 0.018)),
                 rest=((-0.51, -0.57, -0.01, -1.32, -0.47, 1.66, 1.19), (-0.75, 0.14, -0.33, -1.12, 0.35, 1.22, 1.67)),
                 open=-0.04, tip=0.014),
    "g1": dict(other_grip=np.pi / 2, force=_ours(8.5, 2, 19.5, HEADROOM, " (Unitree gives joint torques for this hand and no grip force)"), opening=(0.060, 0.091), name="Unitree G1", hands=2, about="Fixed hips and two three-finger hands", file="unitree_g1/g1_with_hands.xml",
               # Blocks of 90 mm and more tip over in the new tray pose (20 of 50 passed, 34 in the old one), so they keep the old one.
               stance=dict(tray=dict(G1_TRAY, tall=(85, {})), stack=G1_ACROSS, button=G1_TABLE, drawer=G1_PULL, wipe=G1_WIPE, bolt=G1_WIPE, door=dict(pelvis=(0.042, 0.028, 0.14)),
                           handover=dict(pelvis=(0.055, 0, 0.087), turn=0, start=(0.42, -0.18, 0.21), left=(0.42, 0.18, 0.21)),
                           # Steady and loose jar stand 2 and 4 cm further left than first set: with the work far to one side the right upper arm leaned on the chest.
                           steady=dict(pelvis=(0.055, 0.02, 0.065), turn=0, start=(0.44, -0.29, 0.185), left=(0.51, 0.15, 0.19)),
                           carry=dict(pelvis=(0.055, 0.04, 0.075), turn=0, start=(0.5, -0.14, 0.15), left=(0.5, 0.22, 0.15),
                                      elbow=(-1, -1.5, 2.4, 0, -1, 0, 1)),
                           loosejar=dict(pelvis=(0.055, 0.0, 0.054), turn=0, start=(0.46, -0.255, 0.19),
                                         left=(0.44, 0.135, 0.12), left_elbow=(-1.2, 1, -1.5, 1, -0.5, 0, 0))),
               # keep_grip: turned a quarter to take a block by its narrower side, this hand loses it (a block 44 by 40 mm: 2 of 5
               # starts, and none before the new poses). It keeps its usual grip while the wider side still fits its 60 mm.
               spots=dict(neutral=-np.pi / 2, pinch=0.75, far=(0.46, 0.18), end=0.046, jar_side=True, keep_grip=60,
                          push=(-0.02, 0.076), lever_y=-0.01, jar_turn=-np.pi / 2 + 0.4, tray_along_y=0.25,
                          tray_motion=(0.30, 0.9, 3.3),
                          hook=(-np.pi / 2 - 0.55, (-0.025, -0.024, 0.005)), dial=(0.4 - np.pi / 2, 0.5 - np.pi / 2)),
               setup=_stand, reach=_reach_across, pelvis=(0.042, 0.028, 0.087), lean=0.47, turn=0.65,
               joints=["right_" + j + "_joint" for j in ("shoulder_pitch", "shoulder_roll", "shoulder_yaw", "elbow",
                                                         "wrist_roll", "wrist_pitch", "wrist_yaw")],
               rest=(-1, -0.45, 0.25, 0, -1.4, 0, 1),
               # Palm down, fingers opening along y at zero turn. Read the index bend as the grip position.
               tcp=("right_wrist_yaw_link", (0.120, 0.07965, 0)), quat=(0.8237, -0.5671, 0.8237, 0.5671),
               pads="right_hand_",
               grip=["right_hand_" + j + "_joint" for j in ("thumb_1", "thumb_2", "thumb_0", "index_0", "index_1",
                                                             "middle_0", "middle_1")],
               open=np.array([-0.21, -0.05, 0, 1.05, 0.05, 1.05, 0.05]),
               pinch=np.array([-0.43, -0.18, 0, 1.23, 0.14, 1.23, 0.14]),
               close=np.array([-0.40, -0.16, 0, 1.40, 0.23, 1.40, 0.23]), tip=0.018),
}
# See PIPER.md for the maker's numbers and our assumptions.
BODIES["piper"] = dict(name="AgileX PiPER", about="70 mm gripper. Our 160 mm stand lets the wrist point down over the tray. Jig does not check the 1.5 kg payload limit.", file="agilex_piper/piper.xml",
                       setup=_piper, unmeasured=True, start=(0.42, 0, 0.22), tcp=("link6", (0, 0, 0.12003)), quat=(1, 0, 0, 0),
                       opening=(0.070, 0.090), tip=0.015, grip="gripper", open=0.035, close=0, closing=0.7,
                       stand=("base_link", (0.16, 0, 0.16), (1, 0, 0, 0), (-0.01, 0), (0.055, 0.055)),
                       fingers_open={"joint7": 0.035, "joint8": -0.035},
                       force=dict(now=40, ours=True, source="AgileX PiPER quick manual (2024), rated 40 N, assumed per finger"))

# A body marked draft stays off the page until it is right, unless ENGINE_DRAFTS is set (the same rule as for jobs).
BODIES = {k: v for k, v in BODIES.items() if not v.get("draft") or os.environ.get("ENGINE_DRAFTS")}
dg5f.register(BODIES, MODELS)


def _files(row):
    """Every model file a robot's row names."""
    return [v for x in (row, row.get("hand", {})) for k, v in x.items() if isinstance(v, str) and v.endswith(".xml")]


ROWS = BODIES       # every robot Jig knows, downloaded or not
# A robot whose files aren't in the models folder can't be run. It is kept by name, so that the page and the error can say what to do.
AWAY = {k: v["name"] for k, v in BODIES.items() if not all((MODELS / f).is_file() for f in _files(v))}
BODIES = {k: v for k, v in BODIES.items() if k not in AWAY}
GET = "python -m engine.get_models"


def _load(path):
    # A lighter copy made by engine/light.py is used where the models folder has one: the same physics, with the shapes
    # that are only seen thinned. ENGINE_SHAPES=maker loads the maker's own file.
    light = (MODELS / path).with_name(Path(path).stem + "_light.xml")
    spec = mujoco.MjSpec.from_file(str(light if light.exists() and os.environ.get("ENGINE_SHAPES") != "maker" else MODELS / path))
    model = spec.compile()
    home = {}
    if model.nkey:
        for j in range(model.njnt):
            if model.jnt_type[j] in (2, 3):
                home[model.joint(j).name] = float(model.key_qpos[0][model.jnt_qposadr[j]])
    for key in list(spec.keys):
        spec.delete(key)
    return spec, home


# Hands whose fingers don't meet when they close: where the tip of the one that presses is, seen from the middle of the hand, in m (x, y on the table,
# with the hand at its comfortable angle). Read from the real button's runs, 30 December 2026. A person presses a small button with one finger too.
ONE_FINGER = dict(g1=(-0.0139, -0.0027))


def spots(key, job=None):
    """Where this body wants a job laid out and how it holds its hand. A job's stance can change some of it."""
    row = BODIES[key]
    return {**({"one_finger": ONE_FINGER[key]} if key in ONE_FINGER else {}), **row.get("spots", {}), **row.get("stance", {}).get(job, {}).get("spots", {})}


def _squeeze(arm, servos, more, capped=()):
    """A hand whose maker gives no force setting gets ours: each of its motors pulls towards its target `more` times as
    hard and may give `more` times its usual torque, so what the fingers press with changes in the same proportion
    whether the motor is at its limit or not. A motor in `capped` already runs at its maker's limit and never gets more
    than that. Measured per hand on a 40 mm block."""
    for name in servos:
        servo, most = arm.actuator(name), min(more, 1) if name in capped else more
        servo.gainprm[0] *= more
        servo.biasprm[1] *= more
        servo.forcerange = np.array(servo.forcerange) * most
        joint = arm.joint(servo.target)
        if joint is not None:       # a motor that pulls a tendon has no joint of its own
            joint.actfrcrange = np.array(joint.actfrcrange) * most


def pairs():
    """{arm: [bodies]} for every arm with more than one gripper to choose from, the pair it is usually shown as first.
    Drafts are in it only when drafts are shown."""
    found = {}
    for key, row in BODIES.items():
        if "arm" in row:
            found.setdefault(row["arm"], []).append(key)
    return {arm: sorted(keys, key=lambda k: BODIES[k]["gripper"] != OWN[arm]) for arm, keys in found.items() if len(keys) > 1}


def grip_force(key):
    """What is known about a body's grip force: now, source, and low and high where it can be set. ours=True where the
    numbers are our own estimate and not the maker's. None for a body with no entry at all."""
    row = BODIES[key]
    return row.get("hand", row).get("force")


def add_body(scene, key, job=None, force=None, settings=None, carries=()):
    """Attach the arm to the scene. force: newtons per side, if not the usual. settings: the job's. carries: products from the
    sensor catalogue (engine/sensors). Returns what the controller needs."""
    from . import sensors
    row = BODIES[key]
    carried = {sensors.CATALOGUE[k]["sort"]: sensors.CATALOGUE[k] for k in carries}
    if force:
        more = force / grip_force(key)["now"]
        if "most" in row.get("hand", {}):
            row = dict(row, hand=dict(row["hand"], most=row["hand"]["most"] * more))
        elif "squeeze" in row.get("hand", {}):
            row = dict(row, hand=dict(row["hand"], squeeze=(*row["hand"]["squeeze"][:2], row["hand"]["squeeze"][2] * more)))
        elif "squeeze" in row:
            row = dict(row, squeeze=(*row["squeeze"][:2], row["squeeze"][2] * more))
        elif "squeeze_n" in row:
            row = dict(row, squeeze_n=row["squeeze_n"] * more)
        elif "most" in row:
            row = dict(row, most=row["most"] * more)
        else:
            row = dict(row, squeeze_more=more)      # the Franka pair sets it in its own function, every other hand in _squeeze
    if job in row.get("poses", {}):
        row = dict(row, hand=dict(row["hand"], **row["poses"][job]))
    if "stance" in row:
        other = other_stance(key, job, settings)
        row = dict(row, **(other[1] if other else row["stance"].get(job, {})))
    if key == "g1":
        row = _g1(row)
    arm, home = _load(row["file"])
    if "setup" in row:
        row["setup"](scene, arm, row, home)
    joints = row.get("joints") or [a.target for a in arm.actuators if a.name != row.get("grip")]
    if "pair" in row:
        pair = row["pair"](arm, row, home)
    elif "hand" in row:
        spec = row["hand"]
        hand, _ = _load(spec["file"])
        opened, closed = spec["open"], spec["close"]
        if "palm" in spec:
            name, pos = spec["palm"]
            palm = hand.body(name)
            palm.pos = pos
            palm.add_site(name="tcp", pos=spec["tcp"], quat=spec["quat"], rgba=(0, 0, 0, 0))
            for servo in hand.actuators:
                servo.gainprm[0], servo.biasprm[1] = spec["kp"], -spec["kp"]
            grip, site = ["r_g_" + a.name for a in hand.actuators], "g_tcp"
            opened, closed = np.array(opened), np.array(closed)
        else:
            site = "g_" + spec.get("site", "tcp")
            grip = (["r_g_" + name for name in spec["grip"]] if isinstance(spec["grip"], tuple)
                    else "r_g_" + spec["grip"])
            if "tcp_on" in spec:        # this hand's file names no grip point of its own
                name, pos = spec["tcp_on"]
                hand.body(name).add_site(name="tcp", pos=pos, rgba=(0, 0, 0, 0))
            if "squeeze" in spec:       # the Panda's tendon drive, as below
                kp, kv, most = spec["squeeze"]
                servo = hand.actuator(spec["grip"])
                servo.gainprm[0], servo.biasprm[1], servo.biasprm[2] = 0.04 * kp / 255, -kp, -kv
                servo.forcerange = (-most, most)
            if "most" in spec:
                # Positive drive closes these hands. Keep the stock opening limit.
                hand.actuator(spec["grip"]).forcerange[1] = spec["most"]
        flange = arm.site(row["mount"])
        arm.attach(hand, prefix="g_", site=sensors.puck(arm, flange, carried["force"]) if "force" in carried else flange)
    else:
        grip, opened, closed = row["grip"], row["open"], row["close"]
        grip = ["r_" + g for g in grip] if isinstance(grip, list) else "r_" + grip
        site = row.get("site")
        if site is None:
            name, pos = row["tcp"]
            point = arm.body(name).add_site(name="tcp", pos=pos)
            site = "tcp"
            if "quat" in row:
                point.quat = row["quat"]
                point.rgba[3] = 0
    if "most" in row:
        # Limit xArm squeeze and damp the finger hinges independently of the arm.
        arm.actuator(row["grip"]).forcerange = (-row["most"], row["most"])
        for joint in arm.joints:
            if any(part in joint.name for part in ("driver", "finger", "knuckle")):
                joint.frictionloss = row["hinge"]
                if "damping" in row:
                    joint.damping[0] = row["damping"]
    if "squeeze" in row:
        # The Panda tendon splits the motor force equally between two fingers.
        kp, kv, most = row["squeeze"]
        servo = arm.actuator(row["grip"])
        servo.gainprm[0], servo.biasprm[1], servo.biasprm[2] = 0.04 * kp / 255, -kp, -kv
        servo.forcerange = (-most, most)
    pads = row.get("pads") or row.get("hand", {}).get("pads")
    if "squeeze" in row or key == "aloha" or pads:
        # Rubber pads: the same contact stiffness the Robotiq and xArm models use, so held parts don't creep.
        for body in arm.bodies:
            if (pads or "finger") in body.name:
                for geom in body.geoms:
                    geom.solref[:2], geom.solimp[:3], geom.priority, geom.condim = (0.004, 1), (0.95, 0.99, 0.001), 1, 4
    for body in arm.bodies[1:]:
        body.gravcomp = 1  # the arm's own controller carries its weight
    frame = scene.worldbody.add_frame()
    if "stand" in row:
        _bench(arm, frame, row, joints, job)
    if row.get("squeeze_more", 1) != 1 and key != "duo":
        both = [pair, pair["other"]] if "pair" in row else [dict(grip=grip)]
        _squeeze(arm, [g.removeprefix("r_") for hand in both for g in np.atleast_1d(hand["grip"])], row["squeeze_more"],
                 row.get("torque", {}).get("most", {}))
    scene.attach(arm, prefix="r_", frame=frame)
    add_wrist(scene.site(pair["site"] if "pair" in row else "r_" + site), key)
    if "camera" in carried:     # where the wrist camera is, seeing as wide as the product does top to bottom
        add_wrist(scene.site(pair["site"] if "pair" in row else "r_" + site), key, CARRIED, carried["camera"]["jig"]["fov_v_colour"])
    neutral = spots(key, job).get("neutral", 0.0)
    if "pair" in row:
        return dict(pair, neutral=neutral, other=dict(neutral=neutral) | pair["other"], **(dict(carries=carried) if carried else {}))
    info = dict(body=key, neutral=neutral, joints=["r_" + j for j in joints], home=[home.get(j, 0.0) for j in joints],
                site="r_" + site, grip=grip, open=opened, close=closed,
                tip=row.get("hand", row).get("tip", 0.01), **(dict(carries=carried) if carried else {}))
    if "level" in row:      # a stance that holds the hand its own way: the arm starts in its rest pose and keeps the elbow near it
        info.update(reach=row["reach"], elbow=row.get("elbow"), start=row.get("begin", "rest"))
    return info


def inside(m, d, arm):
    """What the robot cuts into before anything has moved: {robot body: deepest cut in mm}. The table is left out: hands rest on it."""
    out = {}
    for i in range(d.ncon):
        a, b = int(d.contact.geom1[i]), int(d.contact.geom2[i])
        if m.body_rootid[m.geom_bodyid[a]] == m.body_rootid[m.geom_bodyid[b]]:       # a tool fixed to the hand
            continue
        if d.contact.dist[i] < 0 and (a in arm.robot_geoms) != (b in arm.robot_geoms) and "table" not in (m.geom(a).name, m.geom(b).name):
            name = m.body(m.geom_bodyid[a if a in arm.robot_geoms else b]).name
            out[name] = max(out.get(name, 0.0), -float(d.contact.dist[i]) * 1000)
    return out


def standing_clear(m, d, info, start):
    """The arm at its start. A hand that would start inside something the job has put there starts higher, 20 mm at a time, until
    it is clear; a hand that is clear starts where it always did. Call it once everything stands in its place."""
    before = d.qpos.copy(), d.ctrl.copy()
    arm = Arm(m, d, info, start)
    mujoco.mj_forward(m, d)
    cuts = inside(m, d, arm)
    if not cuts:
        return arm
    rise = [0.0, 0.0]
    for _ in range(15):
        for hand in {int(bool(arm.other) and arm.moving(name) is arm.other) for name in cuts}:      # only the hand whose part it is
            rise[hand] = round(rise[hand] + 0.02, 3)
        d.qpos[:], d.ctrl[:] = before
        try:
            arm = Arm(m, d, info, start, tuple(rise))
        except RuntimeError:        # too high to reach
            break
        mujoco.mj_forward(m, d)
        cuts = inside(m, d, arm)
        if not cuts:
            return arm
    # No height helps: something other than the hand is in the way, and that is for the robot's own entry.
    d.qpos[:], d.ctrl[:] = before
    arm = Arm(m, d, info, start)
    mujoco.mj_forward(m, d)
    return arm


class Arm:
    """Moves the hand towards a requested point. Joint targets come from inverse kinematics."""

    def __init__(self, model, data, info, start, rise=(0.0, 0.0)):
        """rise: how much higher than usual each hand starts, in metres (see standing_clear)."""
        self.m, self.d, self.info = model, data, info
        self.site = model.site(info["site"]).id
        self.jnt = [model.joint(j).id for j in info["joints"]]
        self.qadr = np.array([model.jnt_qposadr[j] for j in self.jnt])
        self.vadr = np.array([model.jnt_dofadr[j] for j in self.jnt])
        self.act = np.array([next(a for a in range(model.nu) if model.actuator_trnid[a][0] == j
                                  and model.actuator_trntype[a] == 0) for j in self.jnt])
        if isinstance(info["grip"], list):
            self.drives = np.array([model.actuator(name).id for name in info["grip"]])
            # The brain gets a single drive reading. Use the joint with the largest commanded travel.
            self.grip = self.drives[np.argmax(abs(info["close"] - info["open"]))]
            fingers = model.actuator_trnid[self.drives, 0]
            data.qpos[model.jnt_qposadr[fingers]] = info["open"]
        else:
            self.grip = self.drives = model.actuator(info["grip"]).id
        row = BODIES[info["body"]]
        self.reach = info.get("reach", row.get("reach"))
        self.jaw, self.lean_out = row.get("jaw"), row.get("lean_out")
        self.closing = row.get("hand", row).get("closing")
        self.careful = info.get("careful", row.get("careful", False))    # a stance may ask for it
        self.posture = info.get("posture", row.get("posture"))      # a stance may switch it off for one job
        self.grip_target = 0.0
        self.drive = None       # how the joint motors are asked. None: Jig's own way, they follow the joint targets. A job may put an object with a step() here
        self.sim = None         # the simulator this arm runs in, once the runner has said so (runs_in)
        self.scratch = mujoco.MjData(model)
        # upright: how far the hand is tipped sideways, one finger lower than the other, whenever it stands straight for this job (Task.UPRIGHT).
        # It holds for the whole job, so a brain says where the hand goes as always and needs to know nothing of it.
        self.tilt, self.roll, self.lean = 0.0, info.get("upright", 0.0), None
        self.other = None                   # the second hand, on a body that has two
        self.lo, self.hi = np.array([model.jnt_range[j] if model.jnt_limited[j] else (-6.28, 6.28)
                                     for j in self.jnt]).T
        self.robot_geoms = {g for g in range(model.ngeom)
                            if (model.body(model.geom_bodyid[g]).name or "").startswith("r_")}
        for name, value in row.get("fingers_open", {}).items():
            data.joint("r_" + name).qpos[0] = value
        if info["body"] == "aloha":
            # At zero the two finger meshes overlap and can jam together.
            for side in ("left", "right"):
                data.joint(info["grip"].replace("gripper", side + "_finger")).qpos[0] = info["open"]
        begin = info.get("start", row.get("start", start))
        self._start(None if isinstance(begin, str) else np.asarray(begin, float))       # "rest": where the rest pose puts the hand
        if rise[0]:
            mujoco.mj_forward(model, data)
            self._start(data.site_xpos[self.site] + [0, 0, rise[0]] if isinstance(begin, str) else np.asarray(begin, float) + [0, 0, rise[0]])
        self.other = Arm(model, data, info["other"], (0.70, 0.26, 0.23), rise[1:] + (0.0,)) if "other" in info else None
        self.active_site = self.site

    def runs_in(self, sim):
        """The runner says which simulator runs this arm and the other one."""
        for arm in (self, self.other):
            if arm is not None:
                arm.sim = sim
        return self

    def moving(self, body):
        """This arm or the other one: whichever carries the named body."""
        b, last = self.m.body(body).id, self.m.jnt_bodyid[self.jnt[-1]]
        while b and b != last:
            b = self.m.body_parentid[b]
        return self if b else self.other.moving(body) if self.other else None

    def driven(self):
        return self.drive is not None or bool(self.other and self.other.drive is not None)

    def between(self):
        """For the runner, in the middle of every physics step while an arm is driven another way."""
        for arm in (self, self.other):
            if arm is not None and arm.drive is not None:
                arm.drive.step()

    def _fk(self, q):
        s = self.scratch
        s.qpos[:] = self.d.qpos
        s.qpos[self.qadr] = q
        mujoco.mj_kinematics(self.m, s)
        mujoco.mj_comPos(self.m, s)
        return s.site_xpos[self.site].copy(), s.site_xmat[self.site].reshape(3, 3).copy()

    @staticmethod
    def down(yaw):
        """Hand pointing straight down, fingers opening left and right at yaw 0."""
        c, s = np.cos(yaw), np.sin(yaw)
        return np.array([[c, s, 0], [s, -c, 0], [0, 0, -1.0]])

    def _solve(self, q, pos, yaw, steps, limit=None):
        jacp, jacr = np.zeros((3, self.m.nv)), np.zeros((3, self.m.nv))
        want = self.reach(pos, yaw) if self.reach else self.down(yaw)
        if self.lean_out:
            # Tilt outwards to reach high or distant points. Roll still turns the jaws.
            offset = self.m.site_pos[self.site, self.jaw[0]] if self.jaw else 0
            x, y = pos[:2] - self.d.xanchor[self.jnt[0], :2] + offset * want[:2, 1]
            radius = max(1e-9, np.hypot(x, y))
            tilt = self.lean_out(radius, pos[2])
            quat, mat = np.zeros(4), np.zeros(9)
            mujoco.mju_axisAngle2Quat(quat, np.array([y, -x, 0]) / radius, tilt)
            mujoco.mju_quat2Mat(mat, quat)
            want = mat.reshape(3, 3) @ want
        if self.lean is not None:
            want = self.lean @ want
        for _ in range(steps):
            p, r = self._fk(q)
            mujoco.mj_jacSite(self.m, self.scratch, jacp, jacr, self.site)
            err = np.concatenate([pos - p, 0.5 * sum(np.cross(r[:, i], want[:, i]) for i in range(3))])
            j = np.vstack([jacp, jacr])[:, self.vadr]
            if self.careful:
                q = q + self._within_limits(q, j, err, limit)
                continue
            inv = j.T @ np.linalg.inv(j @ j.T + 1e-4 * np.eye(6))
            pull = 0.05 * (self.rest - q)
            if self.posture:
                self.posture(self, q, pull)
            dq = inv @ err + (np.eye(len(q)) - inv @ j) @ pull
            if limit:
                dq *= min(1, limit / max(1e-9, np.abs(dq).max()))
            q = np.clip(q + dq, self.lo + 0.02, self.hi - 0.02)
        p, r = self._fk(q)
        return q, np.linalg.norm(pos - p) + 0.1 * np.linalg.norm(want - r)

    def _within_limits(self, q, j, err, limit):
        """One step that lets go of a joint once it reaches its limit and does the rest with the others.
        Without this a joint that keeps pushing against its limit drags the whole arm off."""
        dq, free = np.zeros(len(q)), np.ones(len(q), bool)
        low, high = self.lo + 0.02 - q, self.hi - 0.02 - q
        for _ in range(4):
            a = j[:, free]
            inv = a.T @ np.linalg.inv(a @ a.T + 1e-4 * np.eye(6))
            step = inv @ (err - j[:, ~free] @ dq[~free]) + (np.eye(a.shape[1]) - inv @ a) @ (0.05 * (self.rest - q)[free])
            dq[free] = np.clip(step, low[free], high[free])
            stuck = free.copy()
            stuck[free] = (step < low[free]) | (step > high[free])
            if not stuck.any() or stuck.sum() == free.sum():
                break
            free &= ~stuck
        if limit:
            dq *= min(1, limit / max(1e-9, np.abs(dq).max()))
        return dq

    def _leaning(self, yaw):
        """The turn from a hand that points straight down to one tipped by `tilt` and by this job's `roll`."""
        c, s, t, u, a, b = np.cos(yaw), np.sin(yaw), np.cos(self.tilt), np.sin(self.tilt), np.cos(self.roll), np.sin(self.roll)
        turn = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1.0]])
        tip = np.array([[t, 0, u], [0, 1, 0], [-u, 0, t]])
        return turn @ (np.array([[1.0, 0, 0], [0, a, -b], [0, b, a]]) @ tip if self.roll else tip) @ turn.T

    def _start(self, start):
        """Find a comfortable starting pose above the table, facing the work."""
        home, best = np.array(self.info["home"]), None
        neutral = self.info["neutral"]
        if self.roll:
            self.lean = self._leaning(neutral)
        if self.info.get("still"):      # nothing to do in this job: it stays exactly like this, so its hand may lie flat instead of pointing down
            best, start = ((False, 0.0), home, 0.0), self._fk(home)[0]
        if start is None:
            start = self._fk(home)[0]
        # A supplied starting point has a matching home pose. Skip the sweep of shoulder angles.
        turns = (0.0,) if "start" in self.info else np.arange(8) * np.pi / 4 - np.pi
        for turn in () if best else turns:
            for flip in (0.0, np.pi):
                q = home.copy()
                q[0] = np.clip(q[0] + turn, self.lo[0], self.hi[0])
                self.rest = q.copy()
                p, _ = self._fk(q)
                if np.linalg.norm(p[:2] - start[:2]) > 0.45:
                    continue
                q, miss = self._solve(q, start, neutral + flip, 150, 0.2)
                score = (miss > 0.01, abs(q - self.rest).sum() + 0.3 * abs(q).max())
                if best is None or score < best[0]:
                    best = (score, q, flip)
        if best is None or best[0][0]:
            raise RuntimeError("the arm cannot reach its starting pose")
        _, self.q, self.flip = best
        self.rest = np.array(self.info["elbow"]) if self.info.get("elbow") else self.q.copy()
        self.ref, self.yaw = start.copy(), neutral
        self.d.qpos[self.qadr] = self.q
        self.d.ctrl[self.act] = self.q
        self.d.ctrl[self.drives] = self.info["close" if self.info.get("shut") else "open"]      # a hand with nothing to do stays closed
        mujoco.mj_forward(self.m, self.d)

    def tcp(self):
        return self.d.site_xpos[self.active_site].copy()

    def command(self, pos, yaw, grip, speed, dt, tilt=0.0, hand=0):
        """Tilt tips the hand about the line between the fingers, the way you tip a jug held by its handle:
        0 points down, a quarter turn points level, away from the arm at yaw 0.
        Hand says which hand moves on a body that has two; a body with one has only hand 0."""
        if hand:
            if self.other is not None:
                self.active_site = self.other.site
                self.other.command(pos, yaw, grip, speed, dt, tilt)
            return
        self.active_site = self.site
        if hasattr(self.drive, "command"):      # a drive that moves the arm by itself and only wants to be told where and whether (swing.py)
            self.drive.command(pos, grip)
            return
        if self.jaw:
            # Follow half the moving jaw's travel along the local axis, in metres per radian.
            axis, rate, stop = self.jaw
            self.m.site_pos[self.site, axis] = np.clip(rate * self.d.actuator_length[self.grip], min(0, stop), max(0, stop))
        step = np.asarray(pos, float) - self.ref
        dist = np.linalg.norm(step)
        self.ref = self.ref + step * min(1, speed * dt / max(dist, 1e-9))
        if yaw - self.yaw > BODIES.get(self.info["body"], {}).get("other_grip", np.inf):
            yaw -= np.pi  # use the nearer of the two equivalent grips
        self.yaw += np.clip(yaw - self.yaw, -2 * dt, 2 * dt)
        self.tilt += np.clip(tilt - self.tilt, -0.7 * dt, 0.7 * dt)
        if self.tilt or self.roll or self.lean is not None:
            self.lean = self._leaning(self.yaw)
        self.q, _ = self._solve(self.q, self.ref, self.yaw + self.flip, 2, 1.2 * dt)
        self.d.ctrl[self.act] = self.q
        if self.closing:
            # Limit the closing command to one stroke in this many seconds. Release immediately.
            self.grip_target = min(grip, self.grip_target + dt / self.closing)
            grip = self.grip_target
        opened, closed = self.info["open"], self.info["close"]
        if self.info["body"] == "g1":
            # Pinch with straight fingertips first, then curl them round the object.
            row = BODIES["g1"]
            at = row["spots"]["pinch"]
            pinch = self.info.get("pinch", row["pinch"])
            if grip <= at:
                closed, grip = pinch, grip / at
            else:
                opened, grip = pinch, (grip - at) / (1 - at)
        self.d.ctrl[self.drives] = opened + (closed - opened) * grip
