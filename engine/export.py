"""Record simulated attempts as a local LeRobot dataset, one episode per start."""
import argparse
import json
import math
import random
import shutil
import tempfile
import time
from pathlib import Path

import numpy as np

from . import own as own_lines
from .eyes import SIZE
from .record import COMMAND, episode
from .run import BODIES, BRAINS, LONGEST, TASKS, TICK, clean, fields
from .views import DEFAULT as CAMERAS, camera_names

EVERY = 5
FPS = round(1 / (TICK * EVERY))
REPO = "local/engine"
REPLAY_MM = 1


def starts(task, brain, body, runs, seed):
    """Spread starts across the table. Alternate ordinary runs with one changed setting."""
    if runs < 1:
        raise ValueError("Choose at least one run.")
    rng = random.Random(seed)
    options = [f for f in fields(task) if f[0] != "shift"]
    shifts = []
    for i in range(runs):
        if not shifts:
            shifts = list(range(-100, 101))  # whole mm, separate from the fractional tray test starts
            rng.shuffle(shifts)
        settings = dict(shift=shifts.pop())
        if i % 2 and options:
            key, _, default, low, high, step, _ = options[(i // 2) % len(options)]
            values = [round(low + j * step, 4) for j in range(round((high - low) / step) + 1)]
            settings[key] = rng.choice([v for v in values if v != default])
        yield clean(dict(task=task, brain=brain, body=body, seed=rng.randrange(10**6), settings=settings))


# Jobs whose script leans the hand. Without the lean nobody can copy a pour: the cup is never tipped.
LEANS = ("pour", "scoop", "loosejar")


def extra(task):
    """What an action of this job needs beyond the six numbers every job has. Most need nothing."""
    return (("tilt",) if task in LEANS else ()) + (("which_hand",) if TASKS[task].HANDS > 1 else ())


def actions(e, more):
    """(N, 6 or more): the commands of a recording, with the lean and the hand where the job needs them."""
    for name, got, said in (("tilt", e["tilt"], "leans the hand"), ("which_hand", e["which"], "uses a second hand")):
        if name not in more and np.any(got):
            raise ValueError(f"This attempt {said}, and the dataset has no column for that. It would be recorded wrong.")
    return np.column_stack((e["command"], *({"tilt": e["tilt"], "which_hand": e["which"]}[name] for name in more))).astype("float32")


def features(joints, objects, seen=True, cameras=CAMERAS, more=()):
    places = [f"{name}_{axis}" for name in objects for axis in "xyz"]
    names = ["hand_x", "hand_y", "hand_z", "yaw", "grip", *joints]
    return {
        "observation.state": dict(dtype="float32", shape=(len(names),), names=names),
        **({"observation.environment_state": dict(dtype="float32", shape=(len(places),), names=places)} if seen else {}),
        "action": dict(dtype="float32", shape=(len(COMMAND) + len(more),), names=[*COMMAND, *more]),
        "success": dict(dtype="int64", shape=(1,), names=None),
        **{f"observation.images.{c}": dict(dtype="video", shape=(*SIZE, 3), names=["height", "width", "channels"])
           for c in cameras},
    }


def verify_replay(original, replay):
    """Compare against the saved batch, never against the last (earlier) video frame."""
    if replay["passed"] != original["passed"]:
        raise ValueError("A replay changed the result. Run the variations again.")
    if "final_positions_mm" not in original:  # old batches saved the verdict alone
        return {"verdict_matched": True}
    before, after = original["final_positions_mm"], replay["final_positions_mm"]
    if not isinstance(before, dict) or before.keys() != after.keys():
        raise ValueError("The objects in the replay changed. Run the variations again.")
    for name, xyz in before.items():
        if not math.dist(xyz, after[name]) <= REPLAY_MM:
            raise ValueError(f"The final position of {name} changed by more than {REPLAY_MM} mm. Run the variations again.")
    return {"verdict_matched": True, "final_positions_within_mm": REPLAY_MM}


def write(root, configs, seed=None, progress=None, seen=True, only_passed=False, enough=None, cameras=CAMERAS, own=None, originals=None):
    """seen=False leaves the position sensor out altogether, for models that must work from pictures.
    only_passed drops failed attempts; enough stops once that many episodes are written.
    own: a job file's own lines under done: and never: (own.lines). Every attempt is then judged by them, as on the
    page: `success`, only_passed and the list of episodes all follow that verdict, and meta/starts.json says which lines."""
    from lerobot.configs.video import RGBEncoderConfig
    from lerobot.datasets import LeRobotDataset

    cameras = camera_names(cameras)
    root = Path(root)
    if root.exists():
        raise FileExistsError(f"Choose a new dataset folder. {root} already exists.")
    manifest, dropped = [], []
    dataset = lines = None
    try:
        for attempt, config in enumerate(configs):
            lines = own_lines.checked(config["task"], own)
            e = episode(config, cameras=cameras, photo_every=EVERY, record=bool(lines))      # own lines are read off the recording
            # A watched run cannot be silently restarted: we would record its start twice.
            if e["result"].get("ghost_contact"):
                raise ValueError("The simulator reported a false contact while recording. "
                                 "This recording cannot be used for training.")
            if lines:
                e["result"] = own_lines.judge(e["result"], own)
            result, index = e["result"], len(manifest)
            verified = verify_replay(originals[attempt], result) if originals is not None else None
            if only_passed and not result["passed"]:
                dropped.append(dict(config=result["config"], why=result["why"]))
                continue
            if dataset is None:
                more = extra(config["task"])
                dataset = LeRobotDataset.create(
                    REPO, root=root, fps=FPS, robot_type=config["body"],
                    features=features(e["joint_names"], e["names"], seen, cameras, more),
                    video_files_size_in_mb=4, streaming_encoding=True, encoder_queue_maxsize=int(LONGEST * FPS) + 2, encoder_threads=1,
                    rgb_encoder=RGBEncoderConfig(vcodec="h264", crf=16, g=5, preset="veryfast", extra_options={"bf": "0"}),
                )
            action = actions(e, more)
            state = np.column_stack((e["hand"], e["yaw"], e["grip"], e["joints"])).astype("float32")
            for j, row in enumerate(e["photo_at"]):
                dataset.add_frame({
                    "task": TASKS[config["task"]].name,
                    "observation.state": state[row],
                    **({"observation.environment_state": e["seen"][row].flatten().astype("float32")} if seen else {}),
                    "action": action[row],
                    "success": np.array([result["passed"]], dtype=np.int64),
                    **{f"observation.images.{c}": e["photos"][c][j] for c in cameras},
                })
            dataset.save_episode()
            manifest.append(dict(episode_index=index, config=result["config"], passed=result["passed"],
                                 frames=len(e["photo_at"]), simulator=result["config"].get("sim", "mujoco"),
                                 made_with=result["made_with"], checks=result["checks"],
                                 cause=result["cause"], why=result["why"], final_positions_mm=result["final_positions_mm"]))
            if verified is not None:
                manifest[-1]["replay_check"] = verified
            if progress:
                progress(index, e)
            if enough and len(manifest) >= enough:
                break
    finally:
        if dataset is not None:
            dataset.finalize()
    if not manifest:
        raise ValueError("No attempts to write.")
    judged = dict(own=dict(done=lines["done"], never=lines["never"])) if lines else {}        # which lines of the job file judged the attempts
    meta = dict(seed=seed, cameras=cameras, **judged, episodes=manifest, dropped_failures=dropped,
                simulated=True, fps=FPS,
                basis="Positions and images come from the replay. Actions are commands. Checks are measured "
                      "in simulation. Causes are inferred. Settings are test inputs.",
                units={"observation.state": ["m", "m", "m", "rad", "closure 0 to 1", "remaining joints in rad"],
                       "action": ["m", "m", "m", "rad", "closure 0 to 1", "m/s", *({"tilt": "rad", "which_hand": "0 or 1"}[name] for name in more)]})
    if seen:
        meta["units"]["observation.environment_state"] = "m"
    (root / "meta/starts.json").write_text(json.dumps(meta, indent=2) + "\n")
    return manifest


def dataset_zip(rows, own=None, marker=None):
    """Build the page download from a single batch, preserving order, settings and seeds. own: the job file's own
    lines the batch was judged by, if any; the replays are judged by the same lines."""
    from .brains import EVERY

    if not isinstance(rows, list) or not 1 <= len(rows) <= 20:
        raise ValueError("Choose between one and twenty variations.")
    configs = []
    for row in rows:
        if not isinstance(row, dict) or not isinstance(row.get("config"), dict) or type(row.get("passed")) is not bool:
            raise ValueError("Each variation needs its settings and result.")
        config = clean(row["config"])
        if config["brain"] not in EVERY:
            raise ValueError("This brain cannot be replayed automatically.")
        if configs and any(config[k] != configs[0][k] for k in ("task", "brain", "body")):
            raise ValueError("Choose a single job, brain and body.")
        configs.append(config)
    own_lines.checked(configs[0]["task"], own)       # a line this job can't read is refused in words before anything runs

    def saved(i, e):
        if marker is not None:
            with marker.open("ab") as f:
                f.write(b".")  # one saved, verified episode

    with tempfile.TemporaryDirectory() as tmp:
        root = Path(tmp) / "dataset"
        write(root, configs, progress=saved, own=own, originals=rows)
        return Path(shutil.make_archive(str(root), "zip", root)).read_bytes()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--task", choices=TASKS, default="tray")
    parser.add_argument("--brain", choices=BRAINS, default="watch")
    parser.add_argument("--body", choices=BODIES, default="panda")
    parser.add_argument("--cameras", type=camera_names, default=CAMERAS, help="Comma-separated camera names")
    parser.add_argument("--runs", type=int, default=50)
    parser.add_argument("--seed", type=int, default=0)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    start = time.monotonic()
    configs = starts(args.task, args.brain, args.body, args.runs, args.seed)
    rows = write(args.folder, configs, args.seed, lambda i, e: print(f"{i+1}/{args.runs}", flush=True),
                 cameras=args.cameras)
    size = sum(p.stat().st_size for p in args.folder.rglob("*") if p.is_file())
    print(f"{len(rows)} episodes, {sum(r['frames'] for r in rows)} frames, {size / 1e6:.2f} MB, "
          f"{time.monotonic() - start:.1f} s")


if __name__ == "__main__":
    main()
