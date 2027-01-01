"""Measure what the simulated arms can do. Use --show to read the saved table."""
import argparse
import copy
import json
import os
import runpy
from contextlib import nullcontext
from functools import lru_cache
from pathlib import Path

import mujoco
import numpy as np

from . import run
from .bodies import Arm, BODIES
from .tasks.base import BOX
from .tasks.button import USE

FILE = Path(__file__).with_suffix(".json")
slot = runpy.run_path(os.environ["ENGINE_SLOTS"])["slot"] if os.getenv("ENGINE_SLOTS") else nullcontext
WIDTHS = range(10, 81, 5)
START = (0.42, 0, 0.28)
STEPS = round(run.TICK / run.DT)

METHOD = {
    "opening_mm": "Clear gap in mm between the nearest opposing pad surfaces after opening in air.",
    "around_mm": "Widest fixed block in mm gripped on both sides after descending from above, to the nearest whole mm tested.",
    "squeeze": "For each width in mm, average inward pad force in N per side on a fixed block 40 mm tall and deep. After a missed descent the block is placed between the open fingers.",
    "squeeze_1s": "For each width in mm, average N per side over the last 0.2 s of the first second. This sets the starting mass for the lift search.",
    "settling_s": "For each width in mm, seconds closed until successive half-second force means differ by at most 0.5%, or 0.05 N for light grips. Null means still changing after 20 s.",
}


def scene(body, job, dress=None, **settings):
    config = dict(body=body, task=job, settings={k: v for k, _, v, *_ in run.fields(job)})
    config["settings"].update(settings, shift=0)
    task, m, info = run.build(config, dress)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    return task, Arm(m, d, info, START)


def fork(arm):
    """Repeat a motion from the same state. Trials run one at a time on the same model."""
    other = copy.copy(arm)
    other.d = copy.copy(arm.d)
    return other


def tick(a, pos, grip=0, speed=0.35, yaw=0, observe=None):
    a.command(pos, yaw, grip, speed, run.TICK)
    if observe is None:
        mujoco.mj_step(a.m, a.d, nstep=STEPS)
    else:
        for _ in range(STEPS):
            mujoco.mj_step(a.m, a.d)
            observe(a.d)
    if any(w.number for w in a.d.warning) or not np.isfinite(a.d.qpos).all():
        raise RuntimeError("The simulation became unstable.")


def pads(a):
    sides = [[], []]
    for g in sorted(a.robot_geoms):
        name = a.m.body(a.m.geom_bodyid[g]).name
        if a.m.geom_type[g] == BOX and name.endswith(("_pad", "_finger")):
            sides[int("right" in name)].append(g)
    return sides


def side_forces(a, block, sides):
    force = np.zeros(6)
    totals = np.zeros(2)
    for i, c in enumerate(a.d.contact):
        if block not in c.geom or abs(c.frame[1]) < 0.95:
            continue
        for j, side in enumerate(sides):
            if c.geom1 in side or c.geom2 in side:
                mujoco.mj_contactForce(a.m, a.d, i, force)
                totals[j] += force[0] * abs(c.frame[1])
    return totals


def measure_grip(body):
    def fix(s):
        s.delete(s.joint("block"))
        s.body("block").mocap = True
        # Start with the largest box. Smaller widths stay inside its collision bounds.
        s.body("block").geoms[0].size[1] = 0.06

    with slot():
        task, arm = scene(body, "tray", fix)
        center = task.usual()["block"]
        for _ in range(60):
            tick(arm, center + [0, 0, 0.16])
        sides = pads(arm)
        axis = arm.d.site_xmat[arm.site].reshape(3, 3)[:, 1]

        def inner(g):
            center = abs((arm.d.geom_xpos[g] - arm.tcp()) @ axis)
            extent = abs(axis @ arm.d.geom_xmat[g].reshape(3, 3)) @ arm.m.geom_size[g]
            return center - extent

        gap = 1000 * sum(min(map(inner, side)) for side in sides)
        block = arm.m.body("block").geomadr[0]

    def close(width, placed=False):
        with slot():
            a = fork(arm)
            a.m.geom_size[block, 1] = width / 2000
            index = a.m.body_mocapid[a.m.body("block").id]
            if placed:
                a.d.mocap_pos[index, 1] += 0.2
            target = center + [0, 0, 0.002]
            for _ in range(50):
                tick(a, target, speed=0.2)
            if placed:
                a.d.mocap_pos[index] = center

            def sample(count):
                readings = []
                for _ in range(count):
                    tick(a, target, grip=1)
                    readings.append(side_forces(a, block, sides))
                return np.asarray(readings)

            first = sample(round(1 / run.TICK))[-round(0.2 / run.TICK):].mean(axis=0)
            if min(first) <= 0:
                return None
            initial = round(float(first.mean()), 3)
            if width not in WIDTHS:
                return initial, initial, 1.
            previous = None
            for half in range(3, 41):
                current = float(sample(round(0.5 / run.TICK)).mean())
                if previous is not None and abs(current - previous) <= max(0.05, 0.005 * current):
                    return initial, round(current, 3), half / 2
                previous = current
            return initial, round(current, 3), None

    widths = set(WIDTHS) | set(range(int(gap) - 6, int(gap) + 3))
    forces = {w: close(w) for w in sorted(widths)}
    around = max(w for w, f in forces.items() if f is not None)
    measured = {str(w): forces[w] or close(w, placed=True) for w in WIDTHS}
    return dict(opening_mm=round(gap, 3), around_mm=around,
                squeeze={w: f[1] for w, f in measured.items()},
                squeeze_1s={w: f[0] for w, f in measured.items()},
                settling_s={w: f[2] for w, f in measured.items()})


METHOD.update(
    press_n_per_mm="Rise in downward force in N per mm of fingertip command past the moving cap, fitted while the spring can still travel freely.",
    press_max_n="Greatest settled downward force in N on the cap and its housing as the fingertip command moves down to table height.",
    cap_max_n="Greatest settled contact force in N measured by the button task on the moving cap alone.",
    press="Each pair gives commanded fingertip depth in mm past the higher of cap and housing and total downward force in N, averaged over the final 0.1 s at each stop."
)


def downward(a, surfaces):
    force = np.zeros(6)
    total = 0.
    for i, c in enumerate(a.d.contact):
        if c.geom1 in surfaces and c.geom2 in a.robot_geoms:
            sign = 1
        elif c.geom2 in surfaces and c.geom1 in a.robot_geoms:
            sign = -1
        else:
            continue
        mujoco.mj_contactForce(a.m, a.d, i, force)
        # The contact frame stores the force on the second object.
        total += sign * (force[:3] @ c.frame.reshape(3, 3)[:, 2])
    return total


def measure_press(body):
    with slot():
        task, a = scene(body, "button")
        parts = {a.m.body("cap").id, a.m.body("button").id}
        surfaces = {g for g in range(a.m.ngeom) if a.m.geom_bodyid[g] in parts}
        travel = a.m.joint("cap").range[1] * 1000       # the product's own stop
        top = task.usual()["button"] + [0, 0, USE["top"]]
        for _ in range(65):
            tick(a, top + [0, 0, 0.006 + task.tip], grip=1, speed=0.2)
    readings = []
    # five steps to the stop, where the spring alone answers, then on against it down to table height
    for depth in [*(round(travel * i / 5, 2) for i in range(6)), 3, 4, 6, 9, 12, 15, 20, 30, 40, 50, 60, 70]:
        with slot():
            target = top + [0, 0, task.tip - depth / 1000]
            samples = []
            for i in range(35):
                tick(a, target, grip=1, speed=0.05)
                if i >= 30:
                    cap = task.measure(a.m, a.d)
                    samples.append([depth - min(cap["depth"], travel), downward(a, surfaces),
                                    cap["depth"], cap["force"]])
            readings.append(np.mean(samples, axis=0))
    data = np.array(readings)
    contact = data[(data[:, 1] > 0.1) & (data[:, 2] < travel)]
    slope = np.polyfit(contact[:, 0], contact[:, 1], 1)[0] if len(contact) > 1 else None
    return dict(press_n_per_mm=round(float(slope), 3) if slope is not None else None,
                press_max_n=round(float(max(data[:, 1])), 3),
                cap_max_n=round(float(max(data[:, 3])), 3), press=data[:, :2].round(3).tolist())


METHOD.update(
    hold="Each trial commands a 150 mm lift at 0.35 m/s after a tray pickup. Both pads must stay on the cube with its base at least 130 mm high for 3 s.",
    width_mm="Cube edge in mm, as in the tray job.",
    friction="Unitless sliding friction set on the cube. It takes priority over the finger pads.",
    held_kg="Heaviest passing mass in kg by bisection. Zero means even the lightest trial failed.",
    failed_kg="Next tested mass in kg that slipped, fell or failed to lift.",
    predicted_kg="Static estimate in kg from twice the measured squeeze per side times friction divided by 9.81 m/s².",
    ratio="Unitless held mass divided by the static estimate. A value below one means the formula overstates the measured lift."
)


def boundary(passes, start, tolerance):
    low, high = 0., start
    while passes(high):
        if high > 10000:
            raise RuntimeError("Could not find a failing load.")
        low, high = high, high * 2
    while high - low > tolerance:
        mid = (low + high) / 2
        if passes(mid):
            low = mid
        else:
            high = mid
    return low, high


def lift(arm, task, mass):
    with slot():
        a = fork(arm)
        m, d = a.m, a.d
        b = m.body("block")
        block = b.geomadr[0]
        edge = task.s["size"] / 1000
        # A uniform cube. Refresh the mass-dependent solver constants for each trial.
        m.body_mass[b.id] = mass
        m.body_inertia[b.id] = mass * edge ** 2 / 6
        mujoco.mj_setConst(m, a.scratch)
        mujoco.mj_forward(m, d)
        sides = pads(a)
        brain = run.make("watch", task, task.usual())
        names = task.usual()
        for _ in range(round(10 / run.TICK)):
            now = run.Now(d.time, a.tcp(), {k: d.body(k).xpos.copy() for k in names})
            move = brain.act(now)
            if brain.steps[brain.i].name == "Lift":
                break
            tick(a, move.pos, move.grip, move.speed)
        else:
            return False
        goal = a.tcp() + [0, 0, 0.15]
        for _ in range(round(0.8 / run.TICK)):
            tick(a, goal, grip=1)
        for i in range(round(3 / run.TICK) + 1):
            if i:
                tick(a, goal, grip=1)
            if d.body("block").xpos[2] - edge / 2 < 0.13 or min(side_forces(a, block, sides)) <= 0:
                return False
        return True


def measure_hold(body, row):
    rows = []
    for w in (20, 40, 65):
        for mu in (0.1, 0.3, 0.8):
            with slot():        # the friction goes in before the model is built: afterwards it no longer reaches the fingers (run._hold_still gives each finger and part its own)
                task, arm = scene(body, "tray", size=w, grip=mu)
            expected = 2 * row["squeeze"][str(w)] * mu / 9.81
            start = 2 * row["squeeze_1s"][str(w)] * mu / 9.81
            lo, hi = boundary(lambda kg: lift(arm, task, kg), max(0.1, start), 0.01)
            rows.append(dict(width_mm=w, friction=mu, held_kg=round(lo, 5), failed_kg=round(hi, 5),
                             predicted_kg=round(expected, 5), ratio=round(lo / expected, 4) if expected else None))
    return rows


METHOD.update(
    pull_n="Largest passing drawer drag setting in N for a 120 mm opening held for the final half second. Null means the setting stopped limiting the resistance before a failure.",
    pull_tested_n="Passing drag setting in N used to measure actual resistance at the default load.",
    pull_peak_n="Peak absolute friction force in N on the drawer slide over every physics step in that passing trial.",
    pull_mean_n="Average opposing friction in N while opening from 20 to 100 mm, weighted by forward distance.",
    pull_failed_n="Next drag setting in N that failed to open the drawer, within 0.25 N of the last pass, or null if none found."
)


def opens(arm, task, drag, observe=None):
    with slot():
        a = fork(arm)
        # The drawer's drag setting goes straight to this joint, including beyond 40 N.
        a.m.dof_frictionloss[a.m.joint("slider").dofadr[0]] = drag
        brain = run.make("watch", task, task.usual())
        names = task.usual()
        end = None
        opening = []
        t = 0.
        while t < run.LONGEST:
            now = run.Now(t, a.tcp(), {k: a.d.body(k).xpos.copy() for k in names})
            move = brain.act(now)
            if brain.done and end is None:
                end = t + max(0.8, task.HOLD + 0.2)
            if end is not None and t >= end - task.HOLD:
                opening.append(task.measure(a.m, a.d)["open"])
                if t >= end:
                    return min(opening) >= task.s["open"]
            tick(a, move.pos, move.grip, move.speed, move.yaw, observe)
            t = a.d.time
        return False


def measure_pull(body):
    with slot():
        task, arm = scene(body, "drawer")
    dof = arm.m.joint("slider").dofadr[0]
    friction = mujoco.mjtConstraint.mjCNSTR_FRICTION_DOF

    def trace(drag):
        peak = distance = work = 0.

        def observe(d):
            nonlocal peak, distance, work
            mask = (d.efc_type == friction) & (d.efc_id == dof)
            force = d.efc_force[mask].item()
            peak = max(peak, abs(force))
            if 0.02 <= d.joint("slider").qpos[0] < 0.10 and d.qvel[dof] > 0:
                distance += d.qvel[dof] * run.DT
                work -= force * d.qvel[dof] * run.DT

        if not opens(arm, task, drag, observe):
            raise RuntimeError("Could not repeat the drawer opening.")
        return dict(pull_tested_n=drag, pull_peak_n=round(peak, 3),
                    pull_mean_n=round(work / distance, 3) if distance else None)

    # MuJoCo's drag setting caps the friction constraint. If the cap is never
    # reached, increasing it further cannot add resistance to this trajectory.
    high = 40.
    while opens(arm, task, high):
        if high >= 320:
            actual = trace(high)
            if actual["pull_peak_n"] < high - 0.01:
                return dict(pull_n=None, pull_failed_n=None, **actual)
        high *= 2
    passed, failed = boundary(lambda drag: opens(arm, task, drag), high, 0.25)
    return dict(pull_n=passed, pull_failed_n=failed, **trace(passed))


METHOD.update(
    reach="Straight down along the table centre line. The arm’s joint solver aims straight down and must bring the grip point within 1 mm. This checks the pose alone.",
    height_mm="Height of the point between the fingers in mm above the table.",
    nearest_mm="Nearest reachable distance forward from the base in mm, sampled every 25 mm and refined to 1 mm.",
    farthest_mm="Farthest reachable distance forward from the base in mm, up to the table edge at 950 mm."
)


@lru_cache(maxsize=5)
def solver(body):
    return scene(body, "tray")[1]


def reach(body, point_m, yaw=0):
    """Miss in mm with the wrist aimed down and yaw in radians. Within 1 mm counts as reached."""
    # Joint geometry only. A compiler query needs no forward simulation.
    a = solver(body)
    point = np.asarray(point_m, float)
    q, _ = a._solve(a.q, point, a.flip + yaw, 150, 0.2)
    miss = np.linalg.norm(a._fk(q)[0] - point)
    return 0. if miss <= 0.001 else round(float(miss * 1000), 3)


def measure_reach(body):
    rows = []
    for z in (20, 250):
        def ok(x):
            return reach(body, (x / 1000, 0, z / 1000)) == 0

        inside = [x for x in range(0, 951, 25) if ok(x)]
        near, far = min(inside), max(inside)
        while near > 0 and ok(near - 1):
            near -= 1
        while far < 950 and ok(far + 1):
            far += 1
        rows.append(dict(height_mm=z, nearest_mm=near, farthest_mm=far))
    return rows


def drawer_reach(body, shift_mm):
    """Follow the handle from closed to the physical stop, with the hand turned across it."""
    handle = run.TASKS["drawer"]({}).usual()["handle"] + [0, shift_mm / 1000, 0]

    def within(mm):
        return reach(body, handle - [mm / 1000, 0, 0], np.pi / 2) == 0

    if not within(0):
        return None
    # The slider allows 180 mm. Measure handle travel, including any extra pull.
    for mm in range(10, 181, 10):
        if not within(mm):
            return next(x for x in range(mm - 1, mm - 11, -1) if within(x))
    return 180


def show_drawer():
    print("Simulated joint positions only. Maximum handle travel in mm at each sideways shift.")
    print("The hand turns a quarter turn. The drawer stops at 180 mm. A dash means the closed handle is out of reach.")
    print(f"{'Arm':10} {'0 mm':>8} {'60 mm':>8} {'100 mm':>8}")
    for body in BODIES:
        values = [drawer_reach(body, shift) for shift in (0, 60, 100)]
        print(f"{body:10}", *(f"{v:8}" if v is not None else f"{'–':>8}" for v in values))


def show_reach(arms):
    print("\nSimulated joint positions only. Nearest and farthest distances in mm along the table centre line.")
    print("Arm       At 20 mm high   At 250 mm high")
    for body, r in arms.items():
        bands = [f"{b['nearest_mm']}–{b['farthest_mm']}" for b in r["reach"]]
        print(f"{body:9} {bands[0]:>13} {bands[1]:>16}")


def show(arms):
    print("Simulated hands. Gap and widest overhead grip in mm. Settled squeeze in N per side by block width in mm.")
    print(f"{'Arm':9} {'Gap':>6} {'Grip':>5}", *(f"{w:6}" for w in WIDTHS))
    for body, r in arms.items():
        print(f"{body:9} {r['opening_mm']:6.2f} {r['around_mm']:5}",
              *(f"{f:6.2f}" for f in r["squeeze"].values()))

    print("\nSqueeze at one second in N per side, then time to settle in s, in the same width order.")
    for body, r in arms.items():
        print(f"{body:9} {'N':>12}", *(f"{f:6.2f}" for f in r["squeeze_1s"].values()))
        print(f"{'':9} {'s':>12}", *(f"{v:6.1f}" if v else "   >20" for v in r["settling_s"].values()))
    show_reach(arms)
    print("\nSimulated button press. Each pair is mm past the surface and N of force on the cap and housing together.")
    for body, r in arms.items():
        pairs = "  ".join(f"{mm:.2f}/{force:.2f}" for mm, force in r["press"])
        print(f"{body:9} {pairs}")

    print("\nSimulated lifts. The hand lifts 150 mm at 0.35 m/s and holds for 3 s.")
    print("Both pads must keep touching the block. Its base must stay at least 130 mm above the table.")
    print("Ratio is mass held divided by the estimate from squeeze and friction.")
    print("Arm       Width mm  Friction   Held kg   Failed kg   Estimate kg   Ratio")
    for body, r in arms.items():
        for h in r["hold"]:
            print(f"{body:9} {h['width_mm']:8}  {h['friction']:8.1f} {h['held_kg']:9.3f}"
                  f" {h['failed_kg']:11.3f} {h['predicted_kg']:13.3f} {h['ratio']:7.3f}")

    print("\nSimulated press and pull. Peak includes the housing. Cap counts just the moving part.")
    print("Pull and failed are drag settings for a 120 mm opening. A dash means the slide never applied the full setting.")
    print("Arm       Press N/mm   Peak N    Cap N   Pull N   Failed N   Tested N   Mean drag N   Peak drag N")
    for body, r in arms.items():
        def fmt(k):
            return "–" if r[k] is None else f"{r[k]:.2f}"
        print(f"{body:9} {fmt('press_n_per_mm'):>10} {fmt('press_max_n'):>8} {fmt('cap_max_n'):>8}"
              f" {fmt('pull_n'):>8} {fmt('pull_failed_n'):>10} {fmt('pull_tested_n'):>10}"
              f" {fmt('pull_mean_n'):>13} {fmt('pull_peak_n'):>13}")


def save(arms):
    result = dict(source="Simulated in MuJoCo. No hardware measurements.", measurements=METHOD, arms=arms)
    tmp = FILE.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(result, indent=2, ensure_ascii=False, allow_nan=False) + "\n")
    tmp.replace(FILE)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--show", action="store_true", help="print the saved measurements")
    parser.add_argument("--drawer", action="store_true", help="calculate drawer reach from the joint positions")
    args = parser.parse_args()
    if args.drawer:
        show_drawer()
        return
    if args.show:
        show(json.loads(FILE.read_text())["arms"])
        return
    arms = {}
    for test in (measure_grip, measure_press, measure_hold, measure_pull, measure_reach):
        for body in ("panda", "ur5e", "xarm7", "gen3", "iiwa"):      # the five arms the check's rules are for
            print("Measuring simulated", test.__name__.removeprefix("measure_"), "on", body, flush=True)
            row = arms.setdefault(body, {})
            if test is measure_hold:
                row["hold"] = measure_hold(body, row)
            elif test is measure_reach:
                row["reach"] = measure_reach(body)
            else:
                row.update(test(body))
    save(arms)
    show(arms)


if __name__ == "__main__":
    main()
