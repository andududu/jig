"""What a brain takes in: the positions the engine tells it, and the cameras it looks through itself.

The "position error" settings (blur, shake) are the error of the position sensor: they change what the engine tells a
brain about where things are, a different direction for each thing. A brain that never reads those positions is not
touched by them: the script that never looks, and one that looks through a camera itself. For that one the matching
setting is a camera out of place (`misplaced:` in a job file). Run on 30 December 2026, Panda, tray, seed 3: with
25 mm steady and 15 mm jumping error every reading of "Script, no tracking" and "Script with camera" stayed the same;
those of the two scripts that are told positions changed.

A brain says it itself where its class has TOLD (does it read the positions it is told) and CAMERAS (the ones it looks
through); for the engine's own brains that say nothing, the table below does."""
SENSOR = ("blur", "shake")      # the position sensor's error: the same on every reading, and new on every reading
UNUSED = "Position error isn't used by this brain."
# by the file a brain lives in: (is told positions and reads them, cameras it looks through)
# None for the cameras: not known before a run. A model looks through the views its weights were trained with, which
# differ by job and arm (top, front and wrist for the tray on the Panda; top and front for stack and drawer) and which
# the brain learns from its model server at its first step (30 December 2026).
OWN = dict(routine=(False, ()), camera=(False, ("top",)), models=(False, None))
BY_KEY = dict(chat_photo=(True, ("top",)))


def takes(brain):
    """dict(positions, cameras) for a brain's key. cameras is None where it is not known before a run (a model: the
    views its weights were trained with). A brain nobody has said anything about is taken to read its positions."""
    from .brains import KINDS
    kind = KINDS.get(brain)
    told, cameras = BY_KEY.get(brain) or OWN.get(kind.__module__.rsplit(".", 1)[-1] if kind else "", (True, ()))
    told = getattr(kind, "TOLD", told)
    cameras = getattr(kind, "CAMERAS", cameras)
    return dict(positions=bool(told), cameras=None if cameras is None else list(cameras))


def looks(brain, camera):
    """Does this brain look through that camera? True also where nobody can say before the run."""
    cameras = takes(brain)["cameras"]
    return cameras is None or camera in cameras


def unused(config):
    """The settings of this run that its brain does not use, by key: a position error on a brain that reads no positions."""
    s = config.get("settings") or {}
    return [k for k in SENSOR if s.get(k)] if not takes(config.get("brain"))["positions"] else []


def catalog():
    """For the page: {brain: dict(positions, cameras)}."""
    from .brains import KINDS
    return {k: takes(k) for k in KINDS}
