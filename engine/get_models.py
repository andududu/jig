"""Download the robot models into the folder Jig reads them from. None of them is part of this repository.

    python -m engine.get_models                 every robot
    python -m engine.get_models panda ur5e      only these
    python -m engine.get_models --list          what there is, and what is here already

They go to ENGINE_MODELS, or to models/ in this checkout if that isn't set. Most come from Google DeepMind's MuJoCo Menagerie, one hand from
Tesollo's own repository, always at fixed commits. Every file from the Menagerie is compared with the checksum GitHub gives for it. Every folder
keeps its maker's licence. What is here already isn't fetched again.
"""
import argparse
import hashlib
import json
import os
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from urllib.request import Request, urlopen

MENAGERIE = "google-deepmind/mujoco_menagerie", "0b8773ab17a2472e819ac366cd9f73d4df352435"
MODELS = Path(os.environ.get("ENGINE_MODELS", Path(__file__).resolve().parents[1] / "models"))
# robot: the folders it is built from
ROBOTS = dict(
    panda=["franka_emika_panda"], ur5e=["universal_robots_ur5e", "robotiq_2f85"], ur5e_franka=["universal_robots_ur5e", "franka_emika_panda"],
    allegro=["universal_robots_ur5e", "wonik_allegro"], dg5f=["universal_robots_ur5e", "dg5f"], xarm7=["ufactory_xarm7"], gen3=["kinova_gen3", "robotiq_2f85"],
    gen3_franka=["kinova_gen3", "franka_emika_panda"], iiwa=["kuka_iiwa_14", "robotiq_2f85"], iiwa_franka=["kuka_iiwa_14", "franka_emika_panda"], leap=["kuka_iiwa_14", "leap_hand"],
    so100=["trs_so_arm100"], so101=["robotstudio_so101"], koch=["low_cost_robot_arm"], piper=["agilex_piper"], aloha=["aloha"], duo=["franka_fr3_duo", "franka_emika_panda"],
    rby1=["rainbow_robotics_rby1"], g1=["unitree_g1"], talos=["pal_talos"])


def missing():
    """Why the page can't start yet, or nothing. It opens with the Panda, so that one has to be there."""
    if not (MODELS / "franka_emika_panda/panda.xml").is_file():
        return f"There are no robot models in {MODELS} yet.\nDownload them with: python -m engine.get_models"


def _fetch(url):
    for again in (True, True, False):
        try:
            with urlopen(Request(url, headers={"User-Agent": "jig"}), timeout=60) as reply:
                return reply.read()
        except OSError as e:
            if not again or getattr(e, "code", 0) in (403, 404):
                raise SystemExit(f"{url}\ncould not be downloaded: {e}")


def _tree():
    """{path: checksum} of every file in the Menagerie at that commit."""
    repo, commit = MENAGERIE
    listed = json.loads(_fetch(f"https://api.github.com/repos/{repo}/git/trees/{commit}?recursive=1"))
    if listed.get("truncated"):
        raise SystemExit("GitHub didn't send the whole list of files. Try again.")
    return {x["path"]: x["sha"] for x in listed["tree"] if x["type"] == "blob"}


def _same(data, sha):
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest() == sha


def menagerie(folders):
    repo, commit = MENAGERIE
    todo = {p: sha for p, sha in _tree().items() if p.split("/")[0] in folders}
    if gone := set(folders) - {p.split("/")[0] for p in todo}:
        raise SystemExit(f"Not in the Menagerie: {', '.join(sorted(gone))}")

    def one(item):
        path, sha = item
        to = MODELS / path
        if to.is_file() and _same(to.read_bytes(), sha):
            return 0
        data = _fetch(f"https://raw.githubusercontent.com/{repo}/{commit}/{path}")
        if not _same(data, sha):
            raise SystemExit(f"{path} arrived damaged. Run the command again.")
        to.parent.mkdir(parents=True, exist_ok=True)
        part = to.with_name(to.name + ".part")
        part.write_bytes(data)
        os.replace(part, to)        # a folder is never left with half a file
        return len(data)

    # The robot's own .xml last: Jig takes a robot for downloaded once that file is there.
    last = {p: s for p, s in todo.items() if p.endswith(".xml") and p.count("/") == 1}
    size = 0
    with ThreadPoolExecutor(8) as pool:
        for files in ({p: s for p, s in todo.items() if p not in last}, last):
            size += sum(pool.map(one, files.items()))
    return len(todo), size


def main():
    parser = argparse.ArgumentParser(prog="python -m engine.get_models", description=__doc__.split("\n")[0])
    parser.add_argument("robots", nargs="*", metavar="ROBOT", help="one of: " + " ".join(ROBOTS))
    parser.add_argument("--list", action="store_true", help="show what is here and download nothing")
    ask = parser.parse_args()
    if odd := [r for r in ask.robots if r not in ROBOTS]:
        parser.error(f"no robot called {odd[0]}. There are: {' '.join(ROBOTS)}")
    here = lambda f: any((MODELS / f).glob("*.xml"))
    if ask.list:
        print(f"Models folder: {MODELS}")
        for robot, folders in ROBOTS.items():
            print(f"  {robot:<12} {'here' if all(map(here, folders)) else 'not downloaded'}")
        return
    wanted = sorted({f for r in ask.robots or ROBOTS for f in ROBOTS[r]})
    MODELS.mkdir(parents=True, exist_ok=True)
    print(f"Downloading to {MODELS}: {', '.join(wanted)}", flush=True)
    files, size = menagerie([f for f in wanted if f != "dg5f"]) if wanted != ["dg5f"] else (0, 0)
    if "dg5f" in wanted and not (MODELS / "dg5f/hand.xml").is_file():
        from .get_tesollo import install
        install(MODELS / "dg5f")
    print(f"Done. {files} files checked, {size / 1e6:.0f} MB downloaded. Each folder holds its maker's LICENSE.")


if __name__ == "__main__":
    sys.exit(main())
