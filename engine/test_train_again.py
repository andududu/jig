"""Check the split with the real lists, and the selection with no simulation."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, call, patch

from . import starts, train, train_again


class TrainAgain(unittest.TestCase):
    def test_separate(self):
        usual, hard = train_again.practice("tray", "panda")
        tests = train.lists("tray", "panda")
        self.assertEqual(tuple(c["settings"]["shift"] for _, c, _ in usual["cases"]), starts.TUNE)
        self.assertEqual([len(g["cases"]) for g in (usual, hard)], [20, 100])
        self.assertEqual([len(g["cases"]) for g in tests], [50, 100])
        seen = set()
        for label, c, _ in usual["cases"] + hard["cases"]:
            self.assertNotIn("brain", c)
            self.assertFalse(train.same_start(c, tests), label)
            seen.add(tuple(sorted(c["settings"].items())))
        self.assertEqual(len(seen), 120)
        self.assertEqual([g["key"] for g in train_again.practice("tray", "ur5e")], ["usual"])       # another robot has the sideways practice starts only

    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)
        self.about = dict(task="tray", body="panda", key="trained-here", teacher_key="glance")
        (self.folder / "about.json").write_text(json.dumps(self.about))
        (self.folder / "state.json").write_text('{"state":"done"}')

    def test_unfinished(self):
        (self.folder / "state.json").write_text('{"state":"testing"}')
        with self.assertRaisesRegex(ValueError, "finished"):
            train_again.more(self.folder)

    @patch("engine.train_again.record.episode")
    @patch("engine.train_again.own.run")
    def test_retry_only_misses(self, run, episode):
        configs = [dict(seed=i, settings=dict(shift=i)) for i in range(3)]
        group = dict(key="usual", cases=[(str(i), c, None) for i, c in enumerate(configs)])
        run.side_effect = [dict(passed=p) for p in (False, True, False)]
        episode.side_effect = [dict(result=dict(passed=p)) for p in (False, True)]
        progress = Mock()
        with patch.object(train_again, "practice", return_value=[group]):
            result = train_again.more(self.folder, progress)
        self.assertEqual(run.call_args_list, [call(dict(c, brain="trained-here"), None, False) for c in configs])
        self.assertEqual(episode.call_args_list, [call(dict(c, brain="glance"), record=False) for c in configs[::2]])
        self.assertEqual(result["runs"], [dict(configs[2], brain="glance")])
        self.assertEqual([result[k] for k in ("tried", "failed", "shown")], [3, 2, 1])
        self.assertEqual([row["script"] for row in result["rows"]], [False, None, True])
        self.assertEqual(progress.call_count, 5)


from .needs import needs  # noqa: E402

setUpModule = needs("torch", robots=True)
