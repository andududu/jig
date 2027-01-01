"""A run is read once everything of the job has come to rest, and says how long it waited."""
import unittest

import mujoco

from .run import TICK, Ghosts, Rest, clean, run

SWAYS = dict(body="gen3", brain="watch", task="stack", settings=dict(height=160))      # it stands on the blue block and sways: 50 mm/s when it used to be read


class TestRest(unittest.TestCase):
    def test_a_tall_block_that_sways_is_read_when_it_stands_still(self):
        out = run(clean(SWAYS), False)
        self.assertTrue(out["passed"], out["why"])
        self.assertGreater(out["waited"], 0)
        self.assertNotIn("still_moving", out)

    def test_the_wait_is_not_recorded(self):
        ticks = []
        out = run(clean(SWAYS), False, watch=lambda now, move, done: ticks.append(done))
        self.assertGreater(out["waited"], 0)
        self.assertLessEqual(sum(ticks), 0.8 / TICK + 2)

    def test_what_is_at_rest_is_read_when_it_always_was(self):
        self.assertNotIn("waited", run(clean(dict(body="ur5e", brain="watch", task="tray", settings=dict(shift=60))), False))

    def world(self, geom, **speed):
        m = mujoco.MjModel.from_xml_string(f'<mujoco><option gravity="0 0 0"/><worldbody><body name="part"><freejoint/><geom {geom} mass="0.1"/></body></worldbody></mujoco>')
        d = mujoco.MjData(m)
        d.qvel[:3], d.qvel[3:] = speed.get("go", (0, 0, 0)), speed.get("turn", (0, 0, 0))
        rest, t = Rest(m, d), 0.0
        rest.usual = 1.0
        while t < 1.0:
            mujoco.mj_forward(m, d)
            rest.look(t)
            for _ in range(round(TICK / m.opt.timestep)):
                mujoco.mj_step(m, d)
            t += TICK
        return rest.over(1.0, 0.5)

    def test_what_counts_as_moving(self):
        box, ball = 'type="box" size=".02 .02 .1"', 'type="sphere" size=".02"'
        self.assertTrue(self.world(box, go=(0.009, 0, 0)))
        self.assertFalse(self.world(box, go=(0.011, 0, 0)))
        self.assertFalse(self.world(box, turn=(0.2, 0, 0)))      # its middle stays, its end goes 20 mm/s
        self.assertTrue(self.world(ball, turn=(5, 0, 0)))        # turns on the spot
        self.assertFalse(self.world(ball, go=(0.05, 0, 0)))

    def test_a_block_that_rattles_is_not_at_rest(self):
        out = run(clean(dict(body="iiwa", brain="watch", task="stack", settings=dict(size=40, height=150, mass=1000, shift=0))), False)
        self.assertTrue(out["passed"], out["why"])      # 5.7 mm/s from reading to reading, 11.5 in the moment
        if Ghosts.FAULTY:       # on the newer MuJoCo it doesn't rattle, and is read at once
            self.assertGreater(out["waited"], 0)

    def test_the_last_movement_is_not_among_the_readings(self):
        """Three tall blocks on the KUKA were read in the very tick they last moved, 10 to 19 mm/s."""
        rest = Rest(mujoco.MjModel.from_xml_string("<mujoco/>"), None)
        rest.usual, rest.moved = 3.0, 3.0
        self.assertFalse(rest.over(3.5, 0.5))
        self.assertTrue(rest.over(3.5 + TICK, 0.5))

    def test_it_does_not_wait_for_ever(self):
        rest = Rest(mujoco.MjModel.from_xml_string("<mujoco/>"), None)
        rest.usual, rest.moved = 3.0, 3.0 + Rest.WAIT
        self.assertFalse(rest.over(3.0 + Rest.WAIT - TICK, 0.5))
        self.assertTrue(rest.over(3.0 + Rest.WAIT, 0.5))


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
