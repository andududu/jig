"""The hardest push between two readings. A run is read 50 times a second, and a finger that knocks on something does it in 1 to 4 ms."""
from collections import deque


def peak(task, read):
    """The highest value read() had at any step of the simulation since the last reading, this one included. From the first reading on it is
    asked after every step: right after one, while the forces are still those of that step. Where the simulator hands over a whole knock in
    one step (its knock, in seconds, engine/sims), the highest mean over that long."""
    if getattr(task, "_peak_of", None) is not task.sim:
        task._peak_of, task._top, step = task.sim, 0.0, task.sim.step
        n = max(1, round(task.sim.knock / task.sim.m.opt.timestep)) if getattr(task.sim, "knock", 0) else 1
        task._pushes = deque([0.0] * n, n)

        def stepped(*between):
            step(*between)
            task._pushes.append(float(read()))
            task._top = max(task._top, sum(task._pushes) / n)
        task.sim.step = stepped
    now = float(read()) if len(task._pushes) == 1 else sum(task._pushes) / len(task._pushes)
    top, task._top = max(task._top, now), 0.0
    return top
