"""Test the camera without a position sensor. Write marked images and errors in mm.

    python -B -m engine.check_camera output-folder
    python -B -m engine.check_camera output-folder table --all-arms
"""
import argparse
import base64
import csv
import sys
from pathlib import Path
from unittest.mock import patch

import numpy as np

from . import run as engine
from .brains.camera import Camera

# Reserved before scoring. Development used +25 mm, the shared check has its own starts.
SHIFTS = (35, -95, -75, -45, -15, 10, 55, 80, 100)
HIDDEN = {"drawer": ("slider",)}     # parts no picture from above can show: the script never says where they are
JOBS = ("tray", "stack", "peg", "button", "drawer", "sort", "push", "table", "wipe")


class PicturesOnly:
    def __init__(self, now):
        self.t, self.hand, self.photo = now.t, now.hand, now.photo

    @property
    def seen(self):
        raise AssertionError("The camera brain asked for position readings")


def measure(job, shift, folder, body="panda"):
    rows = []

    class Measured(Camera):
        def act(self, now):
            previous = self.next_photo
            move = super().act(PicturesOnly(now))
            fresh = previous != self.next_photo
            # Only this test has the unperturbed readings. Keep missing detections blank.
            for name, truth in now.seen.items():
                found = self.belief.get(name)
                error = "" if found is None else round(float(np.linalg.norm(found - truth) * 1000), 3)
                rows.append((round(now.t, 3), name, "photo" if fresh else "memory", error))
            return move

    config = dict(body=body, task=job, brain="camera", settings=dict(shift=shift, blur=0, shake=0))
    with patch.object(engine, "make", lambda kind, task, usual: Measured(task, {})):
        result = engine.run(config, record=False)
    if body != "panda":
        folder = folder / body
        folder.mkdir(exist_ok=True)
    stem = folder / f"{job}_{shift:+d}"
    stem.with_suffix(".png").write_bytes(base64.b64decode(result["notes"][0][1].split(",")[1]))
    with stem.with_suffix(".csv").open("w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(["seconds", "object", "source", "distance_mm"])
        writer.writerows(rows)
    photos = [r for r in rows if r[2] == "photo"]
    last = {obj: err for t, obj, _, err in photos if t == photos[-1][0] and obj not in HIDDEN.get(job, ())}
    complete = bool(last) and all(e != "" for e in last.values())
    passed = complete and result["passed"]
    print(body, job, shift, "pass" if passed else "fail", "last photo (mm)", last, result["why"], flush=True)
    return passed


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("jobs", nargs="*", help="default: all camera jobs")
    parser.add_argument("--all-arms", action="store_true", help="also try the other arms at +35 mm")
    args = parser.parse_args()
    jobs = args.jobs or JOBS
    for job in jobs:
        if job not in JOBS:
            parser.error(f"unknown camera job {job}")
    args.folder.mkdir(exist_ok=True, parents=True)
    results = []
    for job in jobs:
        for body in [b for b in engine.BODIES if job not in engine.lacks(b)] if args.all_arms else ("panda",):
            shifts = SHIFTS if (body, job) == ("panda", "tray") else SHIFTS[:1]
            for shift in shifts:
                results.append(measure(job, shift, args.folder, body))
    print(f"Passed {sum(results)}/{len(results)}")
    sys.exit(not all(results))
