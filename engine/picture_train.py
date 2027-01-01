"""Start a LeRobot training. The one place for it, on this computer and on any other (copy this file, it needs nothing else).

    python engine/picture_train.py --dataset.root=DATA --dataset.repo_id=local/engine --policy.type=diffusion --steps=10000 ...
    python engine/picture_train.py --log-online ...

Everything else is passed on to LeRobot as it is. Nothing leaves the computer: since 0.7.1 LeRobot sends the training log to a
page at Hugging Face by itself when the computer is logged in there, and it can send the weights too. Both are off here.
"""
import os
import subprocess
import sys

SWITCH = "--log-online"
SAYS = "Sends the training log to your page at Hugging Face."
OURS = ("trackio.enable", "policy.push_to_hub", "save_checkpoint_to_hub")     # set here and nowhere else


def command(args, python=sys.executable):
    """The whole command line. Off unless the switch is given, and the switch sends the log, never the weights."""
    online, args = SWITCH in args, [a for a in args if a != SWITCH]
    for a in args:
        name = a.lstrip("-").split("=")[0].replace("-", "_")
        if a.startswith("-") and (name in OURS or name.split(".")[0] in ("trackio", "wandb")):
            raise ValueError(f"{a} is decided by engine/picture_train.py. {SWITCH}: {SAYS}")
    return [python, "-m", "lerobot.scripts.lerobot_train", *args, f"--trackio.enable={str(online).lower()}",
            "--policy.push_to_hub=false", "--save_checkpoint_to_hub=false"]


def surroundings(args, given=os.environ):
    """A page named in the environment would be used without anybody asking for it."""
    return {k: v for k, v in given.items() if SWITCH in args or k != "TRACKIO_SPACE_ID"}


def main(args):
    if not args or args[0] in ("-h", "--help"):
        print(f"{__doc__}\n{SWITCH}   {SAYS} Off unless given.")
        return 0
    try:
        line = command(args)
    except ValueError as error:
        print(error, file=sys.stderr)
        return 2
    print(SAYS if SWITCH in args else "The training log stays on this computer.", flush=True)
    return subprocess.call(line, env=surroundings(args))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
