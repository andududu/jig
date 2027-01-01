"""Optional drive ceilings. No change to inertia, friction or Jig's separate gravity support."""
from .bodies import BODIES, ROWS

# Feetech 2024 catalogue ST-3215-C001, 19.5 kgf cm at 7.4 V. Includes the jaw.
# Trossen avx300s joint list and ROBOTIS XM540-W270 and XM430-W350 at 12 V.
# Shoulder and elbow each use a pair. ALOHA's existing linear grip stays in newtons.
LIMITS = {
    "so100": dict.fromkeys(("Rotation", "Pitch", "Elbow", "Wrist_Pitch", "Wrist_Roll", "Jaw"), 1.91),
    "so101": dict.fromkeys(("shoulder_pan", "shoulder_lift", "elbow_flex", "wrist_flex", "wrist_roll", "gripper"), 1.91),
    "aloha": {side + name: cap for side in ("left/", "right/") for name, cap in
              dict(waist=10.6, shoulder=21.2, elbow=21.2, forearm_roll=10.6, wrist_angle=10.6, wrist_rotate=4.1).items()},
    "koch": ROWS["koch"]["torque"]["most"],  # already the default, with sources in the body row
}


def problem(body, sim, choice):
    if choice != "maker":
        return "Use motors: maker, or omit the line for the model's usual limits."
    if body not in LIMITS:
        return f"Jig has no sourced motor limits for the {BODIES[body]['name']}. Remove the motors line."
    if sim != "mujoco":
        return "Maker motor limits are available in MuJoCo only."


def apply(model, body):
    """Change this compiled model only. Never modify the shared catalogue or another run."""
    for name, cap in LIMITS[body].items():
        if body == "aloha":
            j = model.joint("r_" + name).id
            model.jnt_actfrcrange[j] = (-cap, cap)
        else:
            a = model.actuator("r_" + name).id
            model.actuator_forcerange[a] = (-cap, cap)
