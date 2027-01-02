"""The hardest push between two readings reaches the check, and only once."""
import unittest
from types import SimpleNamespace

from .tasks._peak import peak


class Sim:
    """Pushes as listed, one a step."""
    def __init__(self, pushes):
        self.pushes, self.now = iter(pushes), 0.0

    def step(self, between=None):
        self.now = next(self.pushes)


class Job:
    def __init__(self, pushes):
        self.sim = Sim(pushes)

    def reading(self, steps):
        for _ in range(steps):
            self.sim.step()
        return peak(self, lambda: self.sim.now)


class HardestPush(unittest.TestCase):
    def test_a_knock_between_two_readings_is_seen_once(self):
        job = Job([0, 0, 1, 9, 2, 1, 1, 1])
        self.assertEqual([job.reading(0), job.reading(3), job.reading(3), job.reading(2)], [0, 1, 9, 1])

    def test_another_run_starts_afresh(self):
        job = Job([9, 9])
        job.reading(0), job.reading(1)
        job.sim = Sim([1, 1])
        self.assertEqual([job.reading(0), job.reading(2)], [0, 1])

    def test_where_a_knock_is_one_step_long_the_mean_counts(self):
        job = Job([0, 0, 12, 0, 0, 0, 3, 3, 3, 3])
        job.sim.knock, job.sim.m = 0.002, SimpleNamespace(opt=SimpleNamespace(timestep=0.0005))
        self.assertEqual([job.reading(0), job.reading(3), job.reading(3), job.reading(4)], [0, 3, 3, 3])      # 12 N for one step of four, then 3 N for good

    def test_a_step_keeps_what_it_is_given(self):
        job, given = Job([1]), []
        job.sim.step = given.append
        job.reading(0)
        job.sim.step("between")
        self.assertEqual(given, ["between"])


if __name__ == "__main__":
    unittest.main()
