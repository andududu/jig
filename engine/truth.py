"""Run random jobs in simulation and save the measured outcomes, one per line.

Set ENGINE_SLOTS to the shared slot.py and ENGINE_WORKERS to your share of the queue.
Repeat the same command to resume: python -m engine.truth 600 --seed 1 --out truth/tune.jsonl
"""
from contextlib import nullcontext
import argparse
import fcntl
import json
import os
import random
import runpy
from concurrent.futures import ProcessPoolExecutor
from itertools import islice, product
from pathlib import Path

from .run import BODIES, BRAINS, TASKS, fields, run
from .share import worker


def jobs(seed, physical=False, arms=None, brains=None, tasks=None, spread=False):
    """Shuffle all combinations once per round, independent of the requested count."""
    rng = random.Random(seed)
    choices = list(product(arms or BODIES, ("watch",) if physical else brains or BRAINS, tasks or TASKS))
    while True:
        rng.shuffle(choices)
        for body, brain, task in choices:
            if physical:
                settings = dict(shift=0, knock=0, blur=0, shake=0)
                draw = TASKS[task].FIELDS
            else:
                settings = {}
                draw = fields(task)
            for key, _, default, low, high, step, _ in draw:
                if not spread and rng.random() < 0.5:
                    settings[key] = default
                else:
                    index = rng.randint(0, round((high - low) / step))
                    settings[key] = round(low + index * step, 4)
            yield dict(body=body, brain=brain, task=task, settings=settings, seed=rng.randrange(1000))


def start_worker(path):
    global slot
    worker()        # end with the program that started this worker, even if that program is stopped from outside
    slot = runpy.run_path(path)["slot"] if path else nullcontext


def simulate(config):
    with slot():
        try:
            result = run(config, False)
        except Exception as exc:
            return dict(config=config, error=str(exc))
    # grippers: which gripper settings the run was made with (bodies.GRIPPERS), so a sheet says what it was run on
    return {k: result.get(k) for k in ("config", "grippers", "passed", "why", "cause", "miss_mm", "checks", "seconds", "tries", "drops", "slid", "steps", "events")}


def resume(sheet, configs, count):
    """Check the saved prefix. An interrupted final write may lack its newline."""
    sheet.seek(0)
    done = 0
    for line in sheet:
        if not line.endswith(b"\n"):
            sheet.truncate(sheet.tell() - len(line))
            break
        done += 1
        if done > count or json.loads(line)["config"] != next(configs):
            raise ValueError(f"Saved line {done} does not match this batch. Check the seed, count and file.")
    return done


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("count", type=int)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--physical", action="store_true",
                        help="Use watch with no shift, knock or camera error. Vary only the arm, task and its settings.")
    parser.add_argument("--spread", action="store_true", help="Draw every setting across its whole range, never leaving one at its usual value.")
    for name, options in (("arms", BODIES), ("brains", BRAINS), ("tasks", TASKS)):
        parser.add_argument(f"--{name}", nargs="+", choices=list(options), help=f"Draw only from these {name}. All of them if left out.")
    args = parser.parse_args()
    workers = int(os.environ.get("ENGINE_WORKERS", 1))
    if args.count < 0 or workers < 1:
        parser.error("Use a nonnegative count and at least one worker.")
    held = bool(os.environ.get("ENGINE_SLOT_HELD"))      # a queue started this and already holds a place for it
    if not held and not Path(os.environ.get("ENGINE_SLOTS", "")).is_file():
        parser.error("Set ENGINE_SLOTS to the shared slot.py file.")
    args.out.parent.mkdir(parents=True, exist_ok=True)
    configs = jobs(args.seed, args.physical, args.arms, args.brains, args.tasks, args.spread)
    with args.out.open("a+b") as sheet:
        fcntl.flock(sheet, fcntl.LOCK_EX | fcntl.LOCK_NB)
        done = resume(sheet, configs, args.count)
        with ProcessPoolExecutor(workers, initializer=start_worker, initargs=(None if held else os.environ["ENGINE_SLOTS"],)) as pool:
            for result in pool.map(simulate, islice(configs, args.count - done)):
                sheet.write((json.dumps(result, allow_nan=False) + "\n").encode())
                sheet.flush()
                done += 1
                if done % 25 == 0 or done == args.count:
                    print(f"{args.out.name}  {done} of {args.count} saved", flush=True)


if __name__ == "__main__":
    main()
