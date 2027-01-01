# Jig's environment

Jig moves from LeRobot 0.7.0, PyTorch 2.9.1 and MuJoCo 3.8.1 to the versions here in one step, never one alone: LeRobot 0.7.1 can't load any model with PyTorch older than 2.12.

- [`jig.in`](jig.in): what Jig uses, written by hand (LeRobot 0.7.1, PyTorch 2.15.0, MuJoCo 4.2.0, Drake 1.60.0).
- [`jig.txt`](jig.txt): every package with its version, worked out from it. For Mac and Linux, Python 3.12.
- [`check.py`](check.py): looks up every module Jig's code imports, loads every part, then runs the tray once each in MuJoCo, Drake and PyBullet.

From an empty folder:

```
uv venv --python 3.12 FOLDER
uv pip sync --python FOLDER/bin/python engine/environment/jig.txt
FOLDER/bin/python -B -m engine.environment.check
```

Built this way on 30 December 2026 on a Mac: 95 packages, everything loads, the runs pass, the picture models run and the training-data download is written and read back. Not tried on Linux.

**PyBullet has to be added by hand.** Version 3.2.5 has no ready-made package for Python 3.12 on a Mac, so it isn't in the list. Build it in a folder of its own, then put a file `pybullet.pth` into the environment's `lib/python3.12/site-packages`, with one line: the path of the `site-packages` folder PyBullet is in. Without it Jig runs, but says "Not installed here" for PyBullet, and its tests are skipped instead of failing. `check.py` says MISSING.

The picture models give other commands here than in the old environment, because this PyTorch draws other random numbers on the Mac's graphics chip. So their counts have to be made again after the change.
