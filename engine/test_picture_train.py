"""Nothing of a training is sent anywhere before somebody turns it on."""
import re
import subprocess
import unittest
from pathlib import Path

from .picture_train import SAYS, SWITCH, command, main, surroundings

ROOT = Path(__file__).resolve().parents[1]
STARTS = re.compile(r"lerobot[-_]train\b")
OFF = "--trackio.enable=false"


def unsafe(text):
    """A script that starts LeRobot's training by itself, without the upload switched off."""
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    return bool(STARTS.search(code)) and OFF not in code


class TestPictureTrain(unittest.TestCase):
    def test_off_unless_asked(self):
        line = command(["--steps=10", "--policy.type=diffusion"])
        self.assertIn(OFF, line)
        self.assertIn("--policy.push_to_hub=false", line)
        self.assertIn("--save_checkpoint_to_hub=false", line)
        self.assertFalse([a for a in line if a.endswith("=true")])
        self.assertIn("--steps=10", line)

    def test_the_switch_sends_the_log_and_never_the_weights(self):
        line = command([SWITCH, "--steps=10"])
        self.assertEqual([a for a in line if a.endswith("=true")], ["--trackio.enable=true"])
        self.assertNotIn(SWITCH, line)
        self.assertEqual(SAYS, "Sends the training log to your page at Hugging Face.")

    def test_no_way_round_it(self):
        for a in ("--trackio.enable=true", "--trackio.space_id=me/page", "--trackio", "--wandb.enable=true", "--policy.push_to_hub=true",
                  "--policy.push-to-hub=true", "--save_checkpoint_to_hub=true"):
            with self.assertRaisesRegex(ValueError, "picture_train"):
                command([a])
        self.assertEqual(main(["--trackio.enable=true"]), 2)

    def test_a_page_named_in_the_environment_is_dropped(self):
        given = dict(TRACKIO_SPACE_ID="me/page", PATH="x")
        self.assertEqual(surroundings(["--steps=10"], given), dict(PATH="x"))
        self.assertEqual(surroundings([SWITCH], given), given)

    def test_every_script_here_that_trains_has_it_off(self):
        self.assertTrue(unsafe("lerobot-train --steps=10"))
        self.assertTrue(unsafe(f"# {OFF}\npython -m lerobot.scripts.lerobot_train --steps=10"))
        self.assertFalse(unsafe(f"lerobot-train --steps=10 {OFF}"))
        files = subprocess.run(["git", "ls-files", "*.sh", "*.py", "*.zsh", "*.ipynb"], cwd=ROOT, capture_output=True, text=True).stdout.split("\n")
        if not any(files):
            self.skipTest("not a git checkout")
        mine = {"engine/picture_train.py", "engine/test_picture_train.py"}
        self.assertEqual([f for f in files if f and f not in mine and (ROOT / f).is_file() and unsafe((ROOT / f).read_text(errors="replace"))], [])
