"""check.py: does the environment have everything? Every module Jig's code imports is looked up, every part is loaded, then one tray run by the script in MuJoCo, Drake and PyBullet."""
import ast, importlib, importlib.util, time
from pathlib import Path
# Not from this environment: Blender has its own Python (props/*/make.py), Genesis its own environment, and the rest are files beside the one that imports them.
ELSEWHERE = {"bpy", "genesis"}
def wanted():
    """Module names imported anywhere in engine/ and examples/, inside functions too: a film's tool is only imported when somebody makes a film."""
    names = {}
    for f in sorted(p for d in ("engine", "examples") for p in (Path(__file__).parents[2] / d).rglob("*.py")):
        for n in ast.walk(ast.parse(f.read_text())):
            for m in [a.name for a in n.names] if isinstance(n, ast.Import) else [n.module] if isinstance(n, ast.ImportFrom) and n.module and not n.level else []:
                names.setdefault(m.split(".")[0], f.name)
    return names
missing = {m: f for m, f in wanted().items() if m not in ELSEWHERE and importlib.util.find_spec(m) is None}
print("every import is there" if not missing else f"MISSING {missing}")
for p in ("mujoco", "pydrake.all", "torch", "lerobot", "lerobot.datasets", "transformers", "diffusers", "coacd", "pybullet", "imageio_ffmpeg", "engine.server", "engine.export", "engine.model_server"):
    try: importlib.import_module(p); print("loads", p)
    except Exception as e: print("FAILS", p, type(e).__name__, str(e)[:160])
from engine.run import run
from engine.server import can_export
print("download possible", can_export())
for sim in ("mujoco", "drake", "bullet"):
    t = time.time()
    try: r = run(dict(body="panda", brain="watch", task="tray", seed=3, settings=dict(shift=20), **({} if sim == "mujoco" else dict(sim=sim))), False); print(sim, "passed", r["passed"], r["why"], "%.1f s" % (time.time() - t))
    except Exception as e: print(sim, "FAILS", type(e).__name__, str(e)[:200])
