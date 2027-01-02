"""Run with python -m unittest engine.test_export, or python -m engine.test_export FOLDER."""
import json
import sys
import tempfile
import unittest
from pathlib import Path

from importlib.util import find_spec

if not find_spec("lerobot"):
    raise unittest.SkipTest("needs LeRobot, see engine/environment")
import numpy as np
from lerobot.datasets import LeRobotDataset, resolve_delta_timestamps
from lerobot.policies.act.configuration_act import ACTConfig
from torch.utils.data import DataLoader

from . import own
from .export import CAMERAS, EVERY, FPS, REPO, actions, extra, starts, verify_replay, write
from .record import COMMAND, episode
from .run import TASKS


def check(root, recorded=None):
    manifest = json.loads((root / "meta/starts.json").read_text())
    rows, rules = manifest["episodes"], manifest.get("own")
    data = LeRobotDataset(REPO, root=root, video_backend="pyav")
    assert data.num_episodes == len(rows) >= 1
    more = extra(rows[0]["config"]["task"])
    assert data.fps == FPS and data.features["action"]["names"] == [*COMMAND, *more]
    assert len(data) == sum(row["frames"] for row in rows)
    worst = 0
    for i in sorted({0, len(rows) // 2, len(rows) - 1}):
        row = rows[i]
        e = recorded[i] if recorded else episode(row["config"], cameras=CAMERAS, photo_every=EVERY, record=bool(rules))
        assert row["config"] == e["result"]["config"]
        result = own.judge(e["result"], rules) if rules and not recorded else e["result"]
        verify_replay(row, result)
        assert row["frames"] == len(e["photo_at"])
        assert data.features["observation.state"]["names"][5:] == e["joint_names"]
        offset = sum(r["frames"] for r in rows[:i])
        for j in (0, row["frames"] // 2, row["frames"] - 1):
            f = data[offset + j]
            assert f["episode_index"].item() == row["episode_index"] == i
            assert f["frame_index"].item() == j
            assert f["task"] == TASKS[row["config"]["task"]].name
            assert f["success"].item() == int(row["passed"])
            k = e["photo_at"][j]
            np.testing.assert_allclose(f["timestamp"].item(), e["t"][k], atol=1e-5)
            state = [*e["hand"][k], e["yaw"][k], e["grip"][k], *e["joints"][k]]
            np.testing.assert_array_equal(f["observation.state"].numpy(), np.float32(state))
            np.testing.assert_array_equal(f["action"].numpy(), actions(e, more)[k])
            np.testing.assert_array_equal(f["observation.environment_state"].numpy(),
                                          e["seen"][k].flatten().astype("float32"))
            for camera in CAMERAS:
                decoded = f[f"observation.images.{camera}"].permute(1, 2, 0).numpy() * 255
                error = np.abs(decoded - e["photos"][camera][j])
                assert error.mean() < 4 and np.sqrt((error**2).mean()) < 9, (i, j, camera, error.mean())
                worst = max(worst, error.mean())
    print(f"{len(rows)} episode{'s' if len(rows) != 1 else ''}, {len(data)} frames. Largest mean pixel error {worst:.2f} out of 255.")

    policy = ACTConfig(device="cpu")
    training = LeRobotDataset(REPO, root=root, video_backend="pyav",
                              delta_timestamps=resolve_delta_timestamps(policy, data.meta))
    batch = next(iter(DataLoader(training, batch_size=2)))
    expected = {
        "observation.state": (2, 5 + len(e["joint_names"])),
        **{f"observation.images.{c}": (2, 3, 240, 320) for c in CAMERAS},
        "observation.environment_state": (2, len(e["names"]) * 3),
        "action": (2, policy.chunk_size, len(COMMAND) + len(more)),
        "action_is_pad": (2, policy.chunk_size),
    }
    for key, shape in expected.items():
        print(key, tuple(batch[key].shape))
        assert tuple(batch[key].shape) == shape
    assert batch["action_is_pad"][0].sum().item() == max(0, policy.chunk_size - rows[0]["frames"])


class TestExport(unittest.TestCase):
    def test_every_job_has_the_columns_it_needs(self):
        """One attempt of every job, without pictures: actions() refuses a lean or a second hand that has no column."""
        for task, body in dict(tray="panda", drawer="panda", button="panda", pour="panda", scoop="panda", loosejar="duo", carry="duo", handover="duo").items():
            with self.subTest(job=task):
                config = next(iter(starts(task, "watch", body, 1, 19)))
                e, more = episode(config), extra(task)
                got = actions(e, more)
                self.assertEqual(got.shape[1], 6 + len(more))
                np.testing.assert_array_equal(got[:, :6], np.float32(e["command"]))       # the six are what they always were
                for i, name in enumerate(more):
                    self.assertTrue(np.any(got[:, 6 + i]), f"{task} never uses its column {name}")
        self.assertEqual(extra("tray"), ())
        with self.assertRaisesRegex(ValueError, "leans the hand"):
            actions(dict(command=np.zeros((2, 6)), tilt=np.array([0, 1.0]), which=np.zeros(2)), ())

    def test_replay_uses_distance_in_mm_for_each_position(self):
        original = dict(passed=True, final_positions_mm={"block": [0, 0, 0], "hand": [0, 0, 0]})
        for name in ("block", "hand"):
            positions = original["final_positions_mm"].copy()
            replay = dict(passed=True, final_positions_mm=positions)
            positions[name] = [0.6, 0.8, 0]
            self.assertEqual(verify_replay(original, replay)["final_positions_within_mm"], 1)
            positions[name] = [0.8, 0.8, 0]
            with self.assertRaisesRegex(ValueError, name):
                verify_replay(original, replay)
            del positions[name]
            with self.assertRaisesRegex(ValueError, "objects"):
                verify_replay(replay, original)

    def test_one_attempt_is_enough_to_check_a_download(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "one"
            write(root, starts("tray", "watch", "panda", 1, 0))
            check(root)

    def test_a_false_contact_cannot_become_a_training_example_even_on_a_pass(self):
        from unittest.mock import patch
        from . import export

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "data"
            with patch.object(export, "episode", return_value={"result": {"passed": True, "ghost_contact": True}}):
                with self.assertRaisesRegex(ValueError, "false contact"):
                    write(root, [dict(task="tray", brain="watch", body="panda")])
            self.assertFalse(root.exists())

    def test_round_trip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "tray"
            configs = list(starts("tray", "watch", "panda", 3, 19))
            self.assertEqual(configs, list(starts("tray", "watch", "panda", 3, 19)))
            self.assertEqual(len({c["settings"]["shift"] for c in configs}), 3)
            recorded = []
            write(root, configs, seed=19, progress=lambda i, e: recorded.append(e))
            meta = json.loads((root / "meta/starts.json").read_text())
            self.assertTrue(meta["simulated"])
            self.assertEqual(meta["units"]["action"][-1], "m/s")
            for saved, attempt in zip(meta["episodes"], recorded, strict=True):
                self.assertEqual(saved["simulator"], "mujoco")
                for key in ("made_with", "checks", "why", "cause"):
                    self.assertEqual(saved[key], attempt["result"][key])
            check(root, recorded)


if __name__ == "__main__":
    if len(sys.argv) == 2:
        check(Path(sys.argv[1]))
    else:
        unittest.main()
