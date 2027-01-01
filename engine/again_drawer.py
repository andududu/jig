"""Measure the simulated drawer again, draw fresh sheets, then score the check and its fixes.

    python -m engine.again_drawer truth/new-drawer --seed 41
    python -m engine.again_drawer truth/new-drawer --seed 41 --from 2 --to 2    only the two tuning sheets

Steps: 1 measure the drawer, 2 draw the two tuning sheets, 3 draw the two unseen sheets, 4 score.
Start at step 2 when engine.again has just measured everything, the drawer included.
Use a new folder and four unused consecutive seeds each time. Only the two tuning
sheets may be used to adjust rules. Set ENGINE_MODELS and ENGINE_SLOTS as for engine.truth.
"""
import argparse
import os
from pathlib import Path

from .again import ARMS, BRAINS, go


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--seed", required=True, type=int)
    parser.add_argument("--from", dest="first", type=int, default=1)
    parser.add_argument("--to", dest="last", type=int, default=4)
    args = parser.parse_args()
    if not Path(os.environ.get("ENGINE_SLOTS", "")).is_file():
        parser.error("Set ENGINE_SLOTS to the shared slot.py file.")
    os.environ["ENGINE_WORKERS"] = "1"
    if args.first == 1 and args.folder.exists() and any(args.folder.iterdir()):
        parser.error("Choose an empty folder so an old sheet cannot be reused.")
    if args.first <= 1 <= args.last:
        go("engine.measure", str(args.folder / "measure"), "--task", "drawer")
    sheets = []
    for physical in (False, True):
        for held in (False, True):
            name = "drawer-" + ("physical-" if physical else "") + ("held" if held else "tune") + ".jsonl"
            sheet = args.folder / name
            if args.first <= 2 + held <= args.last:
                if sheet.exists():
                    parser.error(f"{sheet} is already drawn. A sheet is drawn once.")
                go("engine.truth", "100" if physical else "150", "--seed", str(args.seed + len(sheets)),
                   "--tasks", "drawer", "--arms", *ARMS, "--brains", *BRAINS, "--out", str(sheet),
                   *(["--physical", "--spread"] if physical else []))
            sheets.append(str(sheet))
    if args.first <= 4 <= args.last:
        for sheet in sheets:
            if Path(sheet).exists():
                go("engine.score_check", sheet)
        for sheet in sheets[1::2]:
            if Path(sheet).exists():
                go("engine.score_fix", sheet, "60")


if __name__ == "__main__":
    main()
