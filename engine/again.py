"""After the engine changes under the check: measure everything again, draw fresh answer sheets, score.

    python -m engine.again FOLDER            everything, one step after another (about 4,000 runs)
    python -m engine.again FOLDER --from 2   carry on from step 2
    python -m engine.again FOLDER --to 2     stop after step 2, to adjust rules on the tuning sheet before
                                             anything is scored on the unseen ones

1. Measure what each of the five arms can do (engine.measure) and write measured.json.
2. Draw a tuning sheet (600 random runs). Rules are only ever adjusted on this one.
3. Draw two unseen sheets: 600 random runs, and 300 where only grip, force and reach decide.
4. Score the check on all three, and try its offered fixes in real runs on the unseen two.
The folder keeps every raw run. Runs go one at a time through the shared slots unless ENGINE_WORKERS
says otherwise. Everything is simulated. A sheet someone has looked inside is used up: draw a new one
(another seed) rather than adjusting on it.
"""
import subprocess
import sys
from pathlib import Path

ARMS = ["panda", "ur5e", "xarm7", "gen3", "iiwa"]
BRAINS = ["routine", "glance", "watch"]
JOBS = ["tray", "stack", "button", "drawer", "peg"]


def go(*words):
    print("\n$ python -m " + " ".join(words), flush=True)
    subprocess.run([sys.executable, "-B", "-m", *words], check=True)


if __name__ == "__main__":
    folder = Path(sys.argv[1])
    first = int(sys.argv[sys.argv.index("--from") + 1]) if "--from" in sys.argv else 1
    last = int(sys.argv[sys.argv.index("--to") + 1]) if "--to" in sys.argv else 4
    seed = int(sys.argv[sys.argv.index("--seed") + 1]) if "--seed" in sys.argv else 100
    pick = ["--arms", *ARMS, "--tasks", *JOBS]
    sheet = lambda name: str(folder / f"{name}.jsonl")
    if first <= 1 <= last:
        go("engine.measure", str(folder / "measure"))
    if first <= 2 <= last:
        go("engine.truth", "600", "--seed", str(seed), *pick, "--brains", *BRAINS, "--out", sheet("tune"))
    if first <= 3 <= last:
        go("engine.truth", "600", "--seed", str(seed + 1), *pick, "--brains", *BRAINS, "--out", sheet("unseen"))
        go("engine.truth", "300", "--seed", str(seed + 2), *pick, "--physical", "--spread", "--out", sheet("unseen-physical"))
    if first <= 4 <= last:
        for name in ("tune", "unseen", "unseen-physical"):
            if Path(sheet(name)).exists():
                go("engine.score_check", sheet(name))
        for name in ("unseen", "unseen-physical"):
            go("engine.score_fix", sheet(name), "60")
