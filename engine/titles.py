"""Two to four words by which a run, a batch or a bench is recognised at a glance: "G1 tray", "UR5e tray, trained, knocked".

The same name everywhere: the hall, the lists, the browser's tab. It says the robot and the job, then what is unusual about
it, at most two things: a brain other than the usual script, another simulator, the one setting that stands out most."""
from . import uses
from .run import fields

ROBOT = dict(piper="PiPER", panda="Panda", ur5e="UR5e", allegro="UR5e Allegro", leap="KUKA LEAP", xarm7="xArm", gen3="Gen3", iiwa="KUKA", so100="SO-100", so101="SO-101",
             dg5f="UR5e DG-5F-M",
             koch="Koch", aloha="ALOHA", talos="TALOS", duo="FR3 Duo", rby1="RB-Y1", g1="G1",
             ur5e_franka="UR5e Franka", gen3_franka="Gen3 Franka", iiwa_franka="KUKA Franka")
JOB = dict(sequence="three buttons", loosejar="loose jar", rack="plate", table="set table", pushturn="push and turn")      # the others are called what their key says
BRAIN = dict(watch="", routine="blind", glance="one look", camera="camera", learned10="small network", learned50="small network", learned200="small network",
             chat="chatbot", chat_photo="chatbot", diffusion="trained", remote="own brain", wristcam="depth camera")
SIM = dict(drake="Drake", bullet="PyBullet", genesis="Genesis")
WHAT = dict(mass="weight", grip="friction", size="width", depth="depth", height="height", offset="balance", knock="knock", knock_at="knock time", blur="position error",
            shake="position jumping", open="opening", shift="place", friction="friction", load="load")


def _value(v, unit):
    if unit == "g" and abs(v) >= 1000:
        return f"{v / 1000:g} kg"
    return f"{v:g}{' ' + unit if unit and unit not in ('%',) else unit}"


def _object(config):
    return config["object"][0].lower() + config["object"][1:]


def _sizes(s, row):
    """Width × depth × height as it lies there; a round one its width and height."""
    wide, deep, high = (s.get(k) or row[k][2] for k in ("size", "depth", "height"))
    return " × ".join(f"{v or wide:g}" for v in ((wide, high) if s.get("shape") else (wide, deep, high))) + " mm" + (" round" if s.get("shape") else "")


def _story(config):
    """The one thing about the settings that stands out most, or nothing."""
    task, s = config.get("task"), config.get("settings") or {}
    try:
        row = {f[0]: f for f in fields(task)}
    except KeyError:
        return ""
    idle = uses.unused(config)       # a setting this run's brain does not use tells nothing about the run: it stays out of the name
    s = {k: v for k, v in s.items() if k not in idle}
    odd = {k: v for k, v in s.items() if k in row and v != row[k][2] and k not in ("shift", "knock_at", "knock_high", "look", "shape")}
    if config.get("believed"):
        return "wrong " + WHAT.get(k := next(iter(config["believed"])), k)
    if config.get("misplaced"):
        return "camera moved"
    if config.get("object"):
        return _object(config)
    if s.get("knock"):
        return "knocked late" if s.get("knock_at", 0) > 1 or 0 < s.get("knock_high", 0) < 100 else "knocked"
    if s.get("blur") or s.get("shake"):
        return "position error"
    if "grip" in odd and "mass" in odd and odd["grip"] < row["grip"][2] / 2 and odd["mass"] > 2 * row["mass"][2]:
        return "heavy and slippery"
    if "grip" in odd and odd["grip"] < row["grip"][2] / 2:
        return "slippery"
    if odd:
        # the setting furthest from its usual value, measured by the room it has
        if odd.keys() & {"depth", "height"}:      # not a cube: all its sizes, since the same block lies on one face or another
            return _sizes(s, row)
        k = max(odd, key=lambda k: abs(odd[k] - row[k][2]) / ((row[k][4] - row[k][3]) or 1))
        return _value(odd[k], row[k][6]) if row[k][6] and row[k][6] != "contacts" else f"{WHAT.get(k, row[k][1].split()[0].lower())} {odd[k]:g}"
    return _value(config["force"], "N") if config.get("force") else ""


def _base(config):
    body, task = config.get("body", ""), config.get("task", "")
    brain = str(config.get("brain", ""))       # one trained here has a key of its own, and was called like the script it learned from
    return f"{ROBOT.get(body, body)} {JOB.get(task, task)}", [x for x in ("trained" if brain.startswith("trained-") else BRAIN.get(brain, ""), SIM.get(config.get("sim", ""), "")) if x]


def title(config, story=True):
    """story=False: for a bench, which stands for a job with whatever settings."""
    name, more = _base(config)
    return ", ".join([name, *(more + ([_story(config)] if story else []))[:2]]).rstrip(", ").replace(", ,", ",")


def batch(kind, config, varied=()):
    """varied: the settings that differ from run to run."""
    task = config.get("task", "")
    if kind == "compare":
        return f"All robots, {JOB.get(task, task)}"
    name, more = _base(config)
    from .ranges import camera, way        # here, not at the top: ranges reads job files, which read titles' neighbours
    moved = [(camera(k), pair) for k, pair in (config.get("survive") or {}).items() if camera(k)]
    if moved:       # a camera out of place over a range: two batches of one job are told apart by the range ("camera 0 to 30 mm to the right")
        (cam, axis), (low, high) = moved[0]
        which = "" if cam == "top" else cam.replace("_", " ") + " "
        return ", ".join([name, *more[:1], f"{which}camera {low:g} to {high:g} mm {way(cam, axis)}"])
    over = [WHAT.get(k, k.replace("_", " ")) for k in dict.fromkeys(varied) if k != "shift" and k not in (uses.SENSOR if not uses.takes(config.get("brain"))["positions"] else ())][:2]
    thing = [_object(config)] if over and config.get("object") else []      # without over the story names it
    # What a visitor missed with five batches of one name: how hard it gripped, and where the part lay when somebody chose the range.
    force, place = config.get("force"), (config.get("survive") or {}).get("shift")
    story = " × ".join(over) if over else _story(config)
    if force and story == _value(force, "N"):
        story = ""
    where = f"{min(place):g} to {max(place):g} mm".replace("-", "−") if place else "" if story or force else "many places"
    return ", ".join(x for x in (name, *more[:1], *thing, story, _value(force, "N") if force else "", where) if x)
