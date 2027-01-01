"""Read the built Drake scene and measure the simulated arms. No hardware data.

    python -B -m engine.sims.audit
"""
import argparse
from unittest.mock import patch

import mujoco
import numpy as np

from pydrake.multibody.plant import CalcContactFrictionFromSurfaceProperties

from .. import run
from . import make


def scene(task="tray"):
    config = run.clean(dict(body="panda", brain="watch", task=task))
    job, m, info = run.build(config)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    run._place(m, d, job.MOVES, np.array([0, config["settings"]["shift"] / 1000, 0]))
    arm = run.Arm(m, d, info, (0.42, 0, 0.28))
    return m, d, arm


def motors(m, d, plant):
    # Read the actual transmission from MuJoCo. One column per degree of freedom.
    moment = np.zeros((m.nu, m.nv))
    mujoco.mju_sparse2dense(moment, d.actuator_moment, d.moment_rownnz, d.moment_rowadr, d.moment_colind)
    for a, row in enumerate(moment):
        indices = np.flatnonzero(row)
        if not len(indices):
            raise ValueError(f"No transmission for {m.actuator(a).name}")
        names = [m.joint(m.dof_jntid[v]).name for v in indices]
        weights = row[indices]
        # A position motor feels the combined motion and distributes the
        # resulting force. A separate motor at each joint only feels that joint.
        stiffness = -m.actuator_biasprm[a, 1] * np.outer(weights, weights)
        limits = m.actuator_forcerange[a] if m.actuator_forcelimited[a] else [-np.inf, np.inf]
        actual = [plant.GetJointActuatorByName(f"motor{m.dof_jntid[v]}") for v in indices]
        gains = np.diag([motor.get_controller_gains().p for motor in actual])
        for i, motor in enumerate(actual):
            name = names[i]
            yield name + " motor joint", name, motor.joint().name()
            yield name + " stiffness (moving together)", stiffness[i].sum(), gains[i].sum()
            limit = motor.effort_limit()
            yield name + " force or torque range", np.sort(weights[i] * np.array(limits)), [-limit, limit]
        if len(indices) > 1:
            yield " / ".join(names) + " stiffness (independent motion)", stiffness, gains


def properties(m, d, sim):
    p, c = sim.plant, sim.ctx
    yield "mass (kg)", mujoco.mj_getTotalmass(m), p.CalcTotalMass(c)
    for i in range(m.njnt):
        joint = m.joint(i)
        j = p.GetJointByName(joint.name)
        v = m.jnt_dofadr[i]
        low, high = m.jnt_range[i] if m.jnt_limited[i] else (-np.inf, np.inf)
        yield joint.name + " lower limit", np.full(j.num_positions(), low), j.position_lower_limits()
        yield joint.name + " upper limit", np.full(j.num_positions(), high), j.position_upper_limits()
        if m.jnt_type[i] == mujoco.mjtJoint.mjJNT_FREE:
            # Drake stores angular velocity first.
            damping = m.dof_damping[v:v + 6]
            yield joint.name + " damping", np.roll(damping, 3), j.GetDampingVector(c)
        else:
            yield joint.name + " damping", m.dof_damping[v], j.GetDamping(c)
            yield joint.name + " dry friction", m.dof_frictionloss[v], j.GetDryFriction(c)
    yield from motors(m, d, p)


def peg_friction(m, sim):
    """Compare the materials at the peg, before it gets near the hole."""
    inspector = sim.plant.get_geometry_query_input_port().Eval(sim.ctx).inspector()

    def material(body):
        gid = next(g for g, i in sim.geom.items() if m.geom_bodyid[i] == m.body(body).id)
        props = inspector.GetProximityProperties(gid)
        return sim.geom[gid], props.GetProperty("material", "coulomb_friction")

    peg, a = material("peg")
    for name in ("r_left_finger", "world"):
        other, b = material(name)
        if m.geom_priority[peg] <= m.geom_priority[other]:
            raise ValueError("Expected the peg to set the friction")
        actual = CalcContactFrictionFromSurfaceProperties(a, b).dynamic_friction()
        print(f"  peg against {name}: sliding friction {m.geom_friction[peg, 0]} vs {actual}")


def models():
    print("Panda. Exact comparisons. MuJoCo then Drake. Angles in radians, distances in metres.")
    for task in run.TASKS:
        m, d, _ = scene(task)
        sim = make("drake", m, d)
        print(f"{task}: {m.njnt} joints, {m.nu} motors. Mass and differences:")
        if task == "peg":
            peg_friction(m, sim)
        for label, a, b in properties(m, d, sim):
            if label.startswith("mass") or not np.array_equal(a, b):
                print(f"  {label}: {np.asarray(a).tolist()} vs {np.asarray(b).tolist()}")


def arms():
    for body in run.BODIES:
        for task in ("tray", "button"):
            try:
                out = run.run(dict(body=body, task=task, brain="watch", sim="drake"), record=False)
                print(body, task, "passed" if out["passed"] else out["why"])
            except (ValueError, RuntimeError) as exc:
                print(body, task, exc)


def sag():
    print("Panda hand drop in one second with starting targets held. No commands from a brain.")
    for kind in ("mujoco", "drake"):
        m, d, arm = scene()
        sim = make(kind, m, d)
        start = arm.tcp()[2]
        for _ in range(round(1 / m.opt.timestep)):
            sim.step()
        print(f"{kind}: {(start - arm.tcp()[2]) * 1000:.9g} mm")


def trace(sim):
    """Continue with unchanged commands to see the steps between readings."""
    block = sim.d.joint("block")
    start = block.qpos[:3].copy()
    print("Next support relative to block centre (x, y in mm), velocity (mm/s), spin (rad/s)")
    for i in range(8):
        if hasattr(sim, "results"):
            got = sim.results.Eval(sim.ctx)
            points = [got.point_pair_contact_info(k).contact_point() for k in range(got.num_point_pair_contacts())]
            if i == 0 and len(points) == 1:
                contact = got.point_pair_contact_info(0)
                print(f"  overlap {contact.point_pair().depth * 1000:.4f} mm, "
                      f"support moving apart at {contact.separation_speed() * 1000:.4f} mm/s")
            if got.num_hydroelastic_contacts():
                area = sum(got.hydroelastic_contact_info(k).contact_surface().total_area()
                           for k in range(got.num_hydroelastic_contacts()))
                print(f"  support area {area * 1e6:.2f} mm²")
        else:
            points = sim.d.contact.pos
        xy = [((p[:2] - block.qpos[:2]) * 1000).round(1).tolist() for p in points]
        print(" ", xy, (block.qvel[:3] * 1000).round(4), block.qvel[3:].round(4))
        sim.step()
    print(f"Net centre movement over eight steps: {np.linalg.norm(block.qpos[:3] - start) * 1000:.6g} mm")


def tray():
    print("Panda, 40 mm block. Mean normal force per finger while the block centre is above 120 mm.")
    for kind in ("mujoco", "drake"):
        readings = []
        sim = None

        def capture(*args):
            nonlocal sim
            sim = make(*args)
            return sim

        def observe(now, move, done):
            if now.seen["block"][2] <= 0.12:
                return
            force = dict(r_left_finger=0., r_right_finger=0.)
            for a, b, n in sim.contacts():
                pair = {sim.m.body(sim.m.geom_bodyid[g]).name for g in (a, b)}
                if "block" in pair:
                    for finger in pair.intersection(force):
                        force[finger] += n
            readings.append(list(force.values()))

        # Keep the job, controller, settings and stopping rule unchanged.
        with patch.object(run, "simulator", capture):
            result = run.run(dict(body="panda", task="tray", brain="watch", sim=kind), watch=observe)
        row = dict(zip(result["columns"], result["rows"][-1]))
        force = np.mean(readings, axis=0).round(4) if readings else "no lift"
        print(f"{kind}: passed {result['passed']}, left/right {force} N. "
              f"Final speed {row['speed']} mm/s, bottom {row['height']} mm above table.")
        trace(sim)


if __name__ == "__main__":
    tests = dict(models=models, tray=tray, sag=sag, arms=arms)
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("test", choices=tests, nargs="?")
    args = parser.parse_args()
    for name in [args.test] if args.test else tests:
        tests[name]()
