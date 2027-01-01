"""Offline checks for the camera training estimates. No simulator or weights needed."""
import json
import unittest
from pathlib import Path

from .train_plan import plan

HERE = Path(__file__).parent
DATA = json.loads((HERE / "train_plans.json").read_text())


class TestTrainPlan(unittest.TestCase):
    def test_every_recipe_has_its_recordings_and_rounded_times(self):
        for pair, recipes in DATA["recipes"].items():
            for key, r in recipes.items():
                recording = DATA["recordings"][r["dataset"]]
                self.assertLessEqual(set(r["views"]), set(recording["cameras"]), (pair, key))
                for v in (r["training_hours"], recording["seconds_per_run"]):
                    self.assertEqual(v, v and float(f"{v:.2g}"), (pair, key))

    def test_the_cards_on_the_page_name_the_same_recipe(self):
        for pair, card in json.loads((HERE / "pictures/live.json").read_text())["diffusion"].items():
            model = plan(*pair.split("-"))["models"]["diffusion"]
            self.assertEqual((model["recording"]["runs"], model["updates"]), (card["recordings"], card["steps"]))
            self.assertEqual(model["dataset"], card["dataset"].removesuffix("-told"))

    def test_another_count_changes_the_filming_only(self):
        usual, fewer = (plan("tray", "panda", n)["models"]["diffusion"] for n in (None, 100))
        self.assertAlmostEqual(usual["filming_minutes"], 4 * fewer["filming_minutes"])
        self.assertEqual(usual["training_minutes"], fewer["training_minutes"])

    def test_no_time_is_borrowed(self):
        models = plan("tray", "panda")["models"]
        self.assertEqual([k for k, m in models.items() if m["training_minutes"] is None], ["smolvla", "xvla", "smolvla_legacy"])
        self.assertEqual(plan("sort", "panda")["models"], {})

    def test_invalid_runs(self):
        for count in (True, -1, 0, 1.5, "400", []):
            with self.assertRaises(ValueError):
                plan("tray", "panda", count)


if __name__ == "__main__":
    unittest.main()
