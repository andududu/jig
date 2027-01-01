"""Check the simulated Panda copy, then run both jobs. No hardware measurements.

    python -B -m engine.sims.check_genesis
"""
from itertools import combinations

import mujoco
import numpy as np
from numpy.testing import assert_allclose

from .. import run
from . import make


def check_pairs(m, sim):
    """Each pair should meet at most once, with the higher priority surface setting the friction."""
    got = {}
    friction = sim.solver.get_geoms_friction().numpy()
    for a, b in sim.solver.collider._valid_geom_pairs:
        pair = tuple(sorted((sim.geom[a], sim.geom[b])))
        assert pair not in got, pair
        got[pair] = max(friction[a], friction[b])

    expected = {}
    solid = np.flatnonzero(m.geom_contype | m.geom_conaffinity)
    for g, h in combinations(solid, 2):
        a, b = map(int, m.geom_bodyid[[g, h]])
        x, y = m.body_weldid[[a, b]]
        if x == y or (a << 16 | b) in m.exclude_signature:
            continue
        if x and m.body_weldid[m.body_parentid[y]] == x:
            continue
        expected[g, h] = max((m.geom_priority[k], m.geom_friction[k, 0]) for k in (g, h))[1]
    assert got.keys() == expected.keys(), got.keys() ^ expected.keys()
    assert_allclose([got[p] for p in expected], list(expected.values()))
    return len(got)


def check_copy(job):
    config = run.clean(dict(body="panda", brain="watch", task=job))
    task, m, info = run.build(config)
    d = mujoco.MjData(m)
    run._place(m, d, task.MOVES, np.array([0, 0.035, 0]))
    arm = run.Arm(m, d, info, (0.42, 0, 0.28))
    sim = make("genesis", m, d)
    s = sim.solver
    bodies = [m.body(link.name).id for link in s.links]
    assert_allclose(s.get_links_mass(), m.body_mass[bodies])
    assert_allclose(s.get_links_pos(), d.xpos[bodies], atol=1e-10)
    assert_allclose(s.get_geoms_pos(), d.geom_xpos[sim.geom], atol=1e-7)
    assert_allclose(s.get_dofs_damping(), m.dof_damping)
    assert_allclose(s.get_dofs_armature(), m.dof_armature)
    j = np.flatnonzero(m.jnt_limited)
    assert_allclose(np.column_stack(s.get_dofs_limit())[m.jnt_dofadr[j]], m.jnt_range[j])
    assert_allclose(s.get_dofs_act_gain()[arm.vadr], m.actuator_gainprm[arm.act, 0])
    assert_allclose(np.column_stack(s.get_dofs_act_bias())[arm.vadr], m.actuator_biasprm[arm.act, :3])
    assert_allclose(np.column_stack(s.get_dofs_force_range())[arm.vadr], m.actuator_forcerange[arm.act])
    count = check_pairs(m, sim)
    sim.step()
    assert_allclose(d.time, m.opt.timestep)
    assert_allclose(s.get_dofs_control_force()[sim.v], sim.weights * m.actuator_forcerange[arm.grip, 1])
    for _ in range(999):
        sim.step()
    assert_allclose(arm.tcp(), [0.42, 0, 0.28], atol=0.001)
    if job == "tray":
        block = m.body("block").id
        load = sum(f for a, b, f in sim.contacts() if block in m.geom_bodyid[[a, b]])
        assert_allclose(load, -m.opt.gravity[2] * m.body_mass[block], atol=1e-4)
    else:
        j = m.joint("cap").id
        # Its weight pushes the spring in from the spring's own rest position, or the cap stands at its stop.
        rest = m.qpos_spring[m.jnt_qposadr[j]] - m.opt.gravity[2] * m.body("cap").mass / m.jnt_stiffness[j]
        assert_allclose(d.joint("cap").qpos, np.clip(rest, *m.jnt_range[j]), atol=1e-4 / m.jnt_stiffness[j])
        assert not sim.contacts()
    print(f"{job} copy checked, including {count} collision pairs.", flush=True)


if __name__ == "__main__":
    for job in ("button", "tray"):
        check_copy(job)
        for sim in ("mujoco", "genesis"):
            result = run.run(dict(body="panda", brain="watch", task=job, sim=sim), record=False)
            print(job, sim, result["passed"], [(c["key"], c["got"], c["unit"]) for c in result["checks"]], flush=True)
