"""Compare the model's sideways aim with the teacher's in the first second of each watching start.

    python -m engine.picture_aim diffusion --task drawer --body panda --dataset drawer-panda
"""
import argparse
import json
import os
from http.client import HTTPException

import numpy as np

from .brains.models import model_port
from .brains.remote import post
from .eyes import png
from .picture_eval import MODELS, cameras_for, options, starts_for
from .picture_starts import config
from .record import episode
from .tasks import TASKS
from .views import DEFAULT


def aim(key, port=None, first=1.0, *, task="tray", body="panda", dataset=None, count=None):
    starts = starts_for(task, body, dataset, watch=True, count=count)
    cameras = cameras_for(key, task, body, port)
    route = dict(task=task, body=body) if cameras else {}
    target = ("127.0.0.1", port or model_port(), "/" + key)
    off = []
    for start in starts:
        # Record this teacher here so neither a different arm nor an older scene can supply its pictures.
        film = episode(config(start, task=task, body=body), cameras=cameras or DEFAULT)
        attempt = os.urandom(12).hex()
        for i, at in enumerate(film["photo_at"]):
            t = round(float(film["t"][at]), 3)
            if t > first:
                break
            data = dict(**route, t=t, job=TASKS[task].name, seed=0,
                        state=[*film["hand"][at], film["yaw"][at], film["grip"][at], *film["joints"][at]],
                        png={c: png(frames[i]) for c, frames in film["photos"].items()})
            move, done, _ = post(target, json.dumps(data, allow_nan=False).encode(), 60, attempt=attempt)
            off.append(1000 * (move.pos[1] - film["command"][at][1]))
            if done:
                break
    off = np.array(off)
    return float(np.abs(off).mean()), float(np.abs(off).max()), float(off.mean())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("brains", nargs="+", choices=MODELS)
    options(parser)
    args = parser.parse_args()
    for key in args.brains:
        try:
            mean, worst, lean = aim(key, task=args.task, body=args.body, dataset=args.dataset, count=args.starts)
        except (ValueError, OSError, HTTPException) as error:
            parser.error(str(error))
        print(f"{key} {args.task}-{args.body}: sideways aim in the first second on watching starts, "
              f"{mean:.0f} mm off on average, {worst:.0f} mm at worst, leaning {lean:+.0f} mm")
