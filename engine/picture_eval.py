"""The same choice of robot and held-back starts for both picture model checks."""
import json
from http.client import HTTPException
from pathlib import Path

from .brains.models import ACT, Diffusion, SmolVLA, XVLA, missing, model_cameras
from .picture_starts import KNOCKS, lists

MODELS = {cls.key: cls for cls in (ACT, Diffusion, SmolVLA, XVLA)}


def options(parser):
    parser.add_argument("--task", choices=("tray", "stack", "drawer"), default="tray")
    parser.add_argument("--body", choices=("panda", "ur5e"), default="panda")
    parser.add_argument("--dataset", type=Path, help="read the saved lists in this dataset instead of regenerating them")
    parser.add_argument("--starts", type=int, help="use just the first N starts of the selected list")


def starts_for(task, body, dataset=None, *, watch=False, knocks=False, count=None):
    if knocks and (watch or task != "tray"):
        raise ValueError("The extra knock test is only for scoring the tray job.")
    if dataset is None:
        starts = KNOCKS if knocks else lists(task, body)[int(watch)]
    else:
        meta = dataset / "meta" if (dataset / "meta").is_dir() else dataset
        manifest = meta / "starts.json"
        if manifest.exists():
            for row in json.loads(manifest.read_text())["episodes"]:
                config = row["config"]
                if (config["task"], config["body"]) != (task, body):
                    raise ValueError(f"This dataset is for {config['task']} on {config['body']}, not {task} on {body}.")
        name = "watching_starts" if watch else "test_starts_knocks" if knocks else "test_starts"
        starts = json.loads((meta / f"{name}.json").read_text())
    if not isinstance(starts, list) or not starts or not all(isinstance(s, dict) for s in starts):
        raise ValueError("Expected a nonempty list of starting settings.")
    if count is not None and count < 1:
        raise ValueError("Choose at least one start.")
    return starts[:count]


def cameras_for(key, task, body, port=None):
    """Stop before recording a score if there is no checkpoint for this pair."""
    try:
        return model_cameras(key, port, task, body)
    except HTTPException as error:
        if error.args == (404,):
            raise SystemExit(missing(MODELS[key].name, task, body)) from error
        raise SystemExit("The model server could not provide its camera list.") from error
    except OSError as error:
        raise SystemExit("The model server is not responding.") from error
