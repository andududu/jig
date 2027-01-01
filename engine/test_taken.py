"""The second shift: what the hand takes stands somewhere else too, with what it stands in or holds."""
import unittest

import mujoco
import numpy as np

from .run import TASKS, build, clean, fields, put_in_place, run
from .sims.table import starts, starts_taken

NINE = ["battery", "clamp", "cups", "key", "mug", "peg", "plug", "pour", "stack"]


class TestTaken(unittest.TestCase):
    def test_the_nine_jobs_whose_starts_leave_it_where_it_is_have_the_setting(self):
        self.assertEqual(sorted(t for t in TASKS if any(f[0] == "taken" for f in fields(t))), NINE)
        self.assertTrue(all(clean(dict(body="duo", brain="watch", task=t))["settings"]["taken"] == 0 for t in NINE))

    def test_everything_that_belongs_together_moves_together_and_nothing_else(self):
        for task, moved in (("key", {"key", "stand"}), ("pour", {"jug", "bead0", "bead1", "bead2", "bead3"}), ("cups", {"orange", "green"})):
            job, m, _ = build(clean(dict(body="ur5e", brain="watch", task=task)))
            at = []
            for taken in (0, 50):
                d = mujoco.MjData(m)
                mujoco.mj_forward(m, d)
                put_in_place(m, d, job, dict(shift=0, taken=taken))
                mujoco.mj_forward(m, d)
                at.append(d.xpos.copy())
            off = {m.body(b).name: at[1][b] - at[0][b] for b in range(m.nbody) if np.abs(at[1][b] - at[0][b]).max() > 1e-9}
            roots = {n for n in off if m.body_parentid[m.body(n).id] == 0}
            self.assertEqual(roots, moved, task)
            self.assertTrue(all(np.allclose(v, [0, 0.05, 0]) for v in off.values()), task)

    def test_its_starts_always_move_it_and_leave_room(self):
        for task in NINE:
            new = starts_taken(task)
            self.assertEqual([{k: v for k, v in s.items() if k != "taken"} for s in new], starts(task))
            self.assertTrue(all(20 <= abs(s["taken"]) <= 100 and s["taken"] - s["shift"] <= 75 for s in new), task)

    def test_a_script_that_looks_finds_it_and_one_that_does_not_misses(self):
        go = lambda brain: run(clean(dict(body="ur5e", brain=brain, task="stack", settings=dict(shift=0, taken=-80))), False)["passed"]
        self.assertTrue(go("watch"))
        self.assertFalse(go("routine"))


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
