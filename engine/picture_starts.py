"""Record successful simulated attempts for picture models, keeping scoring and watching starts apart.

    python -m engine.picture_starts tray-panda-knocks --task tray --body panda --runs 400
    python -m engine.picture_starts --task stack --test
    python -m engine.picture_starts --task tray --knocks

Each meta/ folder has test_starts.json for scoring and watching_starts.json for choosing
checkpoints. Tray also has test_starts_knocks.json for the new test with varying knock times.
"""
import argparse
import json
import random
import time
from itertools import count
from pathlib import Path

from .views import AVAILABLE, camera_names

BODY, TASK, TEACHER = "panda", "tray", "watch"
APART = 1.0     # mm


def _clear(shift, starts, distance):
    return all(abs(shift - s["shift"]) >= distance for s in starts)


# The first tray experiment drew its watching list after drawing 200 training starts.
# Keep that order and those exact random draws for comparisons with earlier models.
def _draw(rng):
    knock = round(rng.uniform(-50, 50), 1) if rng.random() < 0.4 else 0
    return dict(shift=round(rng.uniform(-100, 100), 1), size=round(rng.uniform(30, 55)), knock=knock)


def test():
    rng = random.Random(20261228)
    return [_draw(rng) for _ in range(50)]


TEST = test()


def watching(count=12, trained=200, seed=1):
    rng, used = random.Random(seed), []
    while len(used) < trained:
        s = _draw(rng)
        if _clear(s["shift"], TEST, APART):
            used.append(s)
    rng, out = random.Random(777), []
    while len(out) < count:
        s = _draw(rng)
        if _clear(s["shift"], TEST, APART) and _clear(s["shift"], used, 0.5):
            out.append(s)
    return out


WATCH = watching()


def _starts(task, body, seed, indices, tests=(), watch=(), until=2.4):
    rng = random.Random(f"{task}/{body}/{seed}")
    for i in indices:
        if True:
            knocked = i % (4 if (task, body) == ("tray", "panda") else 2) != 0     # three in four for the knock set, else half
            s = dict(shift=round(rng.uniform(-100, 100), 1), look=1,
                     knock=rng.choice((-1, 1)) * round(rng.uniform(20, 60), 1) if knocked else 0,
                     knock_at=round(rng.uniform(0.4, until), 3) if knocked else 0.6)
            if task == "drawer":
                s["open"] = rng.randrange(70, 131, 10)   # middle half of 40 to 160 mm
            elif task == "stack":
                s["size"] = rng.randint(38, 52)         # middle half of 30 to 60 mm
            else:
                s["size"] = rng.randint(30, 55)
        while not (_clear(s["shift"], tests, APART) and _clear(s["shift"], watch, 0.5)):
            s["shift"] = round(rng.uniform(-100, 100), 1)
        yield s


KNOCKS = list(_starts("tray", "panda", "test", range(50), TEST + WATCH))


def lists(task=TASK, body=BODY):
    """Fixed scoring and checkpoint starts, independent of the training seed and count."""
    if (task, body) == ("tray", "panda"):
        return TEST, WATCH
    tests = list(_starts(task, body, "test", range(50)))       # every other job and arm has its own fifty
    protected = tests
    return tests, list(_starts(task, body, "watch", range(12), protected))


def training(seed=1, clear=(), task=TASK, body=BODY, indices=None, until=2.4):
    """Endless starts at least 1 mm from either test list and 0.5 mm from watching starts.

    until: the latest moment a knock is drawn for. Every list of 28 December used 2.4 s; a model breaks at the edge
    of what it was shown, so a later set can reach past the moment after which a knock no longer matters."""
    tests, watch = lists(task, body)
    if (task, body) == ("tray", "panda"):
        tests = tests + KNOCKS
    return _starts(task, body, seed, count() if indices is None else indices, tests, [*watch, *clear], until)


def config(settings, brain=TEACHER, seed=0, task=TASK, body=BODY):
    return dict(body=body, brain=brain, task=task, settings=settings, seed=seed)


def record(folder, task, body, runs, seed=1, cameras=AVAILABLE, until=2.4):
    from .export import write
    from .run import clean

    began = time.monotonic()
    saved = 0

    def progress(i, episode):
        nonlocal saved
        saved = i + 1
        print(f"{saved}/{runs}", flush=True)

    # If an attempt fails, draw another of the same kind so the saved mix stays exact.
    indices = (saved for _ in count())
    starts = training(seed, task=task, body=body, indices=indices, until=until)
    configs = (clean(config(s, seed=i, task=task, body=body)) for i, s in enumerate(starts))
    rows = write(folder, configs, seed, progress, seen=False, only_passed=True, enough=runs, cameras=cameras)
    tests, watch = lists(task, body)
    meta = folder / "meta"
    files = {"test_starts": tests, "watching_starts": watch}
    if task == "tray":
        files["test_starts_knocks"] = KNOCKS
    for name, settings in files.items():
        (meta / f"{name}.json").write_text(json.dumps(settings, indent=1) + "\n")
    failed = len(json.loads((meta / "starts.json").read_text())["dropped_failures"])
    total = len(rows) + failed
    print(f"Teacher passed {len(rows)}/{total} ({len(rows)/total:.1%}), "
          f"{sum(r['frames'] for r in rows)} frames saved, {time.monotonic() - began:.0f} s")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path, nargs="?")
    parser.add_argument("--task", choices=("tray", "stack", "drawer"), default=TASK)
    parser.add_argument("--body", choices=("panda", "ur5e"), default=BODY)
    parser.add_argument("--cameras", type=camera_names, default=AVAILABLE, help="Comma-separated camera names")
    parser.add_argument("--runs", type=int, default=200)
    parser.add_argument("--seed", type=int, default=1)
    parser.add_argument("--until", type=float, default=2.4, help="latest moment of a knock in the recordings, seconds (2.4 in every set of 28 December)")
    parser.add_argument("--test", action="store_true")
    parser.add_argument("--knocks", action="store_true", help="print the second tray test list")
    args = parser.parse_args()
    if args.runs < 1:
        parser.error("Choose at least one run.")
    if args.knocks and args.task != "tray":
        parser.error("Only tray has a second test list.")
    if args.test or args.knocks or not args.folder:
        print(json.dumps(KNOCKS if args.knocks else lists(args.task, args.body)[0], indent=1))
    else:
        record(args.folder, args.task, args.body, args.runs, args.seed, args.cameras, args.until)
