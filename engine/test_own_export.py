"""The LeRobot download judged by a job file's own lines. Needs LeRobot's dataset packages; it films two short runs.

    python -m unittest engine.test_own_export
"""
import io
import json
import unittest
from tempfile import TemporaryDirectory
from pathlib import Path
import zipfile
from importlib.util import find_spec

from . import own

LINES = dict(done=None, never=[["drops", ">", 0]])       # never: drop


def config(mass):
    # At 880 g and friction 0.1 the Panda drops this block twice and still gets it into the tray; at 300 g it never drops it.
    return dict(body="panda", brain="watch", task="tray", seed=0, settings=dict(size=52, mass=mass, grip=0.1, shift=60))


@unittest.skipUnless(all(find_spec(n) for n in ("lerobot", "datasets", "av")), "needs LeRobot's dataset packages")
class TestOwnExport(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.usual = [own.run(config(m), None, record=False) for m in (880, 300)]
        cls.judged = [own.run(config(m), LINES, record=False) for m in (880, 300)]
        cls.rows = lambda self, runs: [dict(config=r["config"], passed=r["passed"]) for r in runs]

    def test_the_two_verdicts_differ(self):
        self.assertEqual([r["passed"] for r in self.usual], [True, True])
        self.assertEqual([r["passed"] for r in self.judged], [False, True])

    def test_the_download_follows_the_files_lines(self):
        from .export import dataset_zip
        with TemporaryDirectory() as folder:
            counter = Path(folder) / "episodes"
            rows = self.rows(self.judged)
            rows[0]["final_positions_mm"] = self.judged[0]["final_positions_mm"]
            archive = dataset_zip(rows, LINES, counter)
            self.assertEqual(counter.stat().st_size, 2)
        meta = json.loads(zipfile.ZipFile(io.BytesIO(archive)).read("meta/starts.json"))
        self.assertEqual([e["passed"] for e in meta["episodes"]], [False, True])
        new, old = meta["episodes"]
        self.assertEqual(new["replay_check"], {"verdict_matched": True, "final_positions_within_mm": 1})
        self.assertEqual(old["replay_check"], {"verdict_matched": True})
        self.assertEqual(meta["own"], dict(done=None, never=[["drops", ">", 0.0]]))

    def test_same_verdict_different_block_position_stops_the_download(self):
        from .export import dataset_zip
        row = self.usual[1]
        positions = row["final_positions_mm"]
        x, y, z = positions["block"]
        changed = dict(row, final_positions_mm=dict(positions, block=[x + 2, y, z]))
        with self.assertRaisesRegex(ValueError, "block"):
            dataset_zip([changed])

    def test_verdicts_and_lines_have_to_belong_together(self):
        from .export import dataset_zip
        for rows, lines in ((self.rows(self.judged), None), (self.rows(self.usual), LINES)):
            with self.assertRaisesRegex(ValueError, "A replay changed the result"):
                dataset_zip(rows, lines)

    def test_a_line_the_job_cannot_read_is_refused_in_words(self):
        from .export import dataset_zip
        with self.assertRaisesRegex(ValueError, "doesn't record anything called tower"):
            dataset_zip(self.rows(self.judged), dict(done=[["tower", "<=", 3]], never=[]))


if __name__ == "__main__":
    unittest.main()
