"""Run the compiled scene in Genesis on the CPU (genesis-world 1.7.0).

Genesis 1.7 exposes the parts of its MJCF reader. We use its internal description
and collision mask APIs to keep the compiled scene in memory. Run
python -B -m engine.sims.check_genesis after changing Genesis versions.
"""
from dataclasses import replace

import genesis as gs
import mujoco
import numpy as np
import torch
from genesis.engine.entities.rigid_entity.description import Resolution, RigidEntityDescription, RigidEqualityDescription
from genesis.utils import mjcf

from . import Sim as Base


def _apart(m, a, b):
    """Skip explicitly excluded bodies, welded parts and direct neighbours except the world."""
    if (int(a) << 16 | int(b)) in m.exclude_signature:
        return True
    x, y = m.body_weldid[a], m.body_weldid[b]
    if x == y or not x or not y:
        return x == y
    return m.body_weldid[m.body_parentid[y]] == x or m.body_weldid[m.body_parentid[x]] == y


def _surfaces(geom, rank, groups):
    """Genesis takes the larger friction and the average contact softness.

    Give each priority and softness combination a collision bit. The original
    meets its equals. A frictionless copy facing a higher group takes that
    group's softness, so both settings come from the higher priority shape.
    Only one pair can meet, and the copies add no mass.
    """
    bit = groups[rank, tuple(geom.sol_params)]
    peers = sum(mask for (level, _), mask in groups.items() if level == rank)
    yield replace(geom, contype=bit, conaffinity=peers)
    higher = {}
    for (level, params), mask in groups.items():
        if level > rank:
            higher[params] = higher.get(params, 0) | mask
    for params, mask in higher.items():
        yield replace(geom, contype=0, conaffinity=mask, sol_params=np.array(params),
                      friction=0., friction_torsional=0., friction_rolling=0.)


class Sim(Base):
    def __init__(self, m, d):
        super().__init__(m, d)
        if not gs._initialized:
            gs.init(backend=gs.cpu, precision="64", logging_level="error")
        if gs.backend != gs.cpu:
            raise ValueError("Genesis needs the CPU for these jobs.")
        self._build()

    def _build(self):
        m, d = self.m, self.d
        self.active = d.eq_active.copy()
        options = gs.options.RigidOptions(
            enable_mujoco_compatibility=True, integrator=gs.integrator.implicitfast,
            friction_cone=gs.friction_cone.elliptic, impratio=m.opt.impratio, constraint_timeconst=None,
            enable_torsional_friction=True, enable_rolling_friction=bool(np.any(m.geom_condim == 6)),
            iterations=m.opt.iterations, box_box_detection=True,
            enable_neutral_collision=True, enable_adjacent_collision=True)
        self.scene = gs.Scene(sim_options=gs.options.SimOptions(dt=m.opt.timestep, gravity=tuple(m.opt.gravity)),
                              rigid_options=options, show_viewer=False, show_FPS=False)
        self.geom, self.fixed, self.extra = [], [], []
        self.balance = []
        self.solid = (m.geom_contype | m.geom_conaffinity) != 0
        if np.any(m.geom_contype[self.solid] != 1) or np.any(m.geom_conaffinity[self.solid] != 1):
            raise ValueError("Genesis needs ordinary collision masks for this arm.")
        self.groups = {}
        for g in np.flatnonzero(self.solid):
            params = (*m.geom_solref[g], *m.geom_solimp[g])
            self.groups.setdefault((m.geom_priority[g], params), 1 << len(self.groups))
        if not np.isin(m.eq_type, [mujoco.mjtEq.mjEQ_JOINT, mujoco.mjtEq.mjEQ_CONNECT]).all():
            raise ValueError("Genesis cannot carry over this joint layout.")
        self.equalities = mjcf.parse_equalities(m, 1.)
        for root in np.unique(m.body_rootid):
            self._tree(root, options)
        self.scene.build()
        self.solver = self.scene.rigid_solver
        if self.solver.n_qs != m.nq or self.solver.n_geoms != len(self.geom):
            raise ValueError("Genesis changed the number of joints or shapes.")
        self._motors()
        self._push()
        self._pull()

    def _tree(self, root, options):
        m, d = self.m, self.d
        bodies = np.flatnonzero(m.body_rootid == root)
        if not m.body_geomnum[bodies].any():
            return
        # The morph supplies mesh processing options. We feed the compiled parts straight
        # to Genesis's MJCF reader, so no file is opened and no numbers are rounded.
        morph = gs.morphs.MJCF(file="<mujoco/>", visualization=False, align=False,
                               convexify=True, decimate=False, default_armature=None)
        # Gravity compensation is per assembly in Genesis. The motor on the arm
        # carries its weight. For a mixed assembly apply the extra forces below.
        moving = bodies[m.body_weldid[bodies] != 0]
        compensate = len(moving) > 0 and np.all(m.body_gravcomp[moving] == 1)
        material = gs.materials.Rigid(gravity_compensation=float(compensate))
        spec = gs.entities.Rigid(morph=morph, material=material, name=m.body(root).name, vis=gs.options.EntityVisOptions())
        desc = RigidEntityDescription(spec, gs.surfaces.Default())
        resolution = Resolution(options, True)
        local = {i: k for k, i in enumerate(bodies)}
        for i in bodies:
            link, joints = mjcf.parse_link(m, i, 1.)
            link.update(parent_idx=-1 if i == root else local[m.body_parentid[i]], root_idx=0,
                        is_robot=m.body(i).name.startswith("r_"))
            if m.body_mocapid[i] >= 0:
                k = m.body_mocapid[i]
                link.update(pos=d.mocap_pos[k].copy(), quat=d.mocap_quat[k].copy())
            link["contact_exclusions"] = [m.body(b).name for b in bodies if b > i and _apart(m, i, b)]
            for offset in range(m.body_jntnum[i]):
                j = m.body_jntadr[i] + offset
                v = m.jnt_dofadr[j]
                # Genesis has one softness setting for both friction and stops.
                if m.dof_frictionloss[v] and not m.jnt_limited[j]:
                    joints[offset]["sol_params"] = np.r_[m.dof_solref[v], m.dof_solimp[v]]
                q = m.jnt_qposadr[j]
                offset_spring = m.jnt_stiffness[j] and m.qpos_spring[q] != m.qpos0[q]
                if offset_spring or np.any(m.jnt_stiffnesspoly[j]) or (m.body_gravcomp[i] and not compensate):
                    # Include springs whose rest position differs from the start
                    # (Robotiq). Only add weight support if the assembly lacks it.
                    joints[offset]["dofs_stiffness"][:] = 0
                    self.extra.append(v)
                    self.balance.append(not compensate)
            ids = np.flatnonzero((m.geom_bodyid == i) & self.solid)
            geoms = [mjcf.parse_geom(m, g, 1., desc.surface, "")[0] for g in ids]
            desc._resolve_geoms_values(morph, [(link["name"],)], [geoms], resolution)
            desc._resolve_link(link, [j for j in joints if j["n_dofs"]], geoms, morph, resolution)
            shapes = desc.links[-1].geoms
            desc.links[-1].geoms = []
            for g, shape in zip(ids, shapes, strict=True):
                for surface in _surfaces(shape, m.geom_priority[g], self.groups):
                    desc.links[-1].geoms.append(surface)
                    self.geom.append(int(g))
        for e, eq in enumerate(self.equalities):
            first = m.eq_obj1id[e]
            body = m.jnt_bodyid[first] if m.eq_type[e] == mujoco.mjtEq.mjEQ_JOINT else first
            if self.active[e] and body in local:
                desc.equalities.append(RigidEqualityDescription(**eq))
        entity = self.scene.sim.add_entity(desc=desc)
        # MJCF masks are local by default. Here they cover the whole scene.
        entity._is_local_collision_mask = False
        if m.body_mocapid[root] >= 0:
            self.fixed.append((entity, m.body_mocapid[root]))

    def _motors(self):
        m = self.m
        self.arm = np.flatnonzero(m.actuator_trntype == mujoco.mjtTrn.mjTRN_JOINT)
        self.dofs = m.jnt_dofadr[m.actuator_trnid[self.arm, 0]]
        self.grip, = np.flatnonzero(m.actuator_trntype == mujoco.mjtTrn.mjTRN_TENDON)
        t = m.actuator_trnid[self.grip, 0]
        at = m.tendon_adr[t]
        parts = slice(at, at + m.tendon_num[t])
        fingers = m.wrap_objid[parts]
        self.weights = m.wrap_prm[parts]
        self.q, self.v = m.jnt_qposadr[fingers], m.jnt_dofadr[fingers]
        self.limits = np.where(m.actuator_ctrllimited[:, None], m.actuator_ctrlrange, [-np.inf, np.inf]).T
        self.last = None

    def _push(self):
        d = self.d
        self.solver.set_qpos(d.qpos.copy())
        self.solver.set_dofs_velocity(d.qvel.copy())
        for entity, k in self.fixed:
            entity.set_pos(d.mocap_pos[k].copy(), zero_velocity=False)
            entity.set_quat(d.mocap_quat[k].copy(), zero_velocity=False)

    def _pull(self):
        m, d = self.m, self.d
        d.qpos[:] = self.solver.get_qpos().numpy()
        d.qvel[:] = self.solver.get_dofs_velocity().numpy()
        mujoco.mj_kinematics(m, d)
        mujoco.mj_camlight(m, d)        # a camera on the hand goes with the hand: without this its picture stays where the run began
        mujoco.mj_comPos(m, d)
        mujoco.mj_tendon(m, d)
        mujoco.mj_transmission(m, d)
        mujoco.mj_comVel(m, d)
        self.mirror = [x.copy() for x in (d.qpos, d.qvel, d.mocap_pos, d.mocap_quat)]

    def step(self):
        m, d = self.m, self.d
        if not np.array_equal(self.active, d.eq_active):
            # Genesis fixes joint couplings at build time. Rebuild at the same pose
            # and speed with the remaining couplings and updated turning resistance.
            self._build()
        if any(not np.array_equal(x, y) for x, y in zip(self.mirror, (d.qpos, d.qvel, d.mocap_pos, d.mocap_quat))):
            self._push()
        if not np.array_equal(self.last, d.ctrl):
            self.last = d.ctrl.copy()
            self.ctrl = np.clip(d.ctrl, *self.limits)
            self.solver.control_dofs_position(torch.as_tensor(self.ctrl[self.arm], dtype=gs.tc_float), self.dofs)
        if self.extra:
            mujoco.mj_passive(m, d)
            force = d.qfrc_gravcomp[self.extra] * self.balance + d.qfrc_spring[self.extra]
            self.solver.control_dofs_force(torch.as_tensor(force, dtype=gs.tc_float), self.extra)
        # The two fingers share one position motor. Limit its force before splitting it.
        a, w = self.grip, self.weights
        bias, pos, vel = m.actuator_biasprm[a, :3]
        force = m.actuator_gainprm[a, 0] * self.ctrl[a] + bias + pos * (w @ d.qpos[self.q]) + vel * (w @ d.qvel[self.v])
        fingers = w * np.clip(force, *m.actuator_forcerange[a])
        self.solver.control_dofs_force(torch.as_tensor(fingers, dtype=gs.tc_float), self.v)
        self.scene.step(update_visualizer=False)
        d.time += m.opt.timestep
        self._pull()

    def contacts(self):
        c = self.solver.collider.get_contacts(to_torch=False)
        if c is None or c["force"] is None:
            return []
        loads = np.abs(np.einsum("ij,ij->i", c["normal"], c["force"]))
        return [(self.geom[a], self.geom[b], float(n)) for a, b, n in zip(c["geom_a"], c["geom_b"], loads) if n > 0]
