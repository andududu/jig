"""Run the compiled scene in PyBullet. MuJoCo still supplies the model and reads back the pose.

Bullet solves contacts one impulse at a time. We report the normal force at each loaded point in newtons.
Bullet multiplies sliding friction coefficients. Give one surface its coefficient and the other 1.
Higher priority wins, then greater sliding friction, then spin to break ties. This approximates pairs
where different objects win on slide and spin. Six-dimensional contacts also resist rolling.

The motors use the model's position and speed gains and force limits. Hinges in finger linkages approximate
motor inertia with a disc on each link, slides without a motor with mass. Other joints omit motor inertia. Contact softness and the way a joint
meets a stop also differ.
Hinges and slides, several on one body, free objects, fixed tendons, linear joint couplings and point connections are handled.
"""
import os
import sys
import tempfile
from itertools import combinations

import mujoco
import numpy as np
import pybullet as pb
from mujoco import mjtGeom, mjtJoint
from pybullet_utils.bullet_client import BulletClient

from . import Sim as Base


# Bullet wraps every mesh in a skin of 1 mm unless told otherwise, so two mesh parts come to rest 2 mm apart. A skin
# this thin leaves 0.02 mm at most, and nothing sinks in at up to 4 m/s or under 50 N.
SKIN = 0.00001      # m
# Bullet keeps 127 parts per body and drops the rest without a word. A scan of a real thing has 135 to 385 shapes, everything
# else here at most 27. From this many on, the shapes of one surface go into one part together (_bundle).
MANY = 100


def _xyzw(q):
    return (q[1], q[2], q[3], q[0])


def _rotate(quat, point):
    out = np.empty(3)
    mujoco.mju_rotVecQuat(out, point, quat)
    return out


def _hull(m, g):
    """The corners of a mesh shape. MuJoCo already has its hull, and large meshes exceed Bullet's vertex buffer:
    two counts, one edge address per vertex, then the original vertex indices."""
    i = m.geom_dataid[g]
    points, at = m.mesh_vert[m.mesh_vertadr[i]:m.mesh_vertadr[i] + m.mesh_vertnum[i]], m.mesh_graphadr[i]
    if at >= 0:
        n = m.mesh_graph[at]
        points = points[m.mesh_graph[at + 2 + n:at + 2 + 2*n]]
    return points


def _bundle(m, held):
    """{first shape: all shapes with the same surface} for a body of very many mesh shapes, and nothing for the others."""
    alike = {}
    if len(held) > MANY:
        for g in held:
            if m.geom_type[g] == mjtGeom.mjGEOM_MESH:
                alike.setdefault((m.geom_priority[g], *m.geom_friction[g], m.geom_condim[g], m.geom_contype[g], m.geom_conaffinity[g]), []).append(g)
    return {same[0]: same for same in alike.values()}


def _thin(p, shape):
    """The skin can only be set on a body's base, not on the links of an arm. All bodies made from this shape share it,
    so a body made for a moment and taken away again passes it on."""
    body = p.createMultiBody(0, shape)
    p.changeDynamics(body, -1, collisionMargin=SKIN)
    p.removeBody(body)
    return shape


def _shapes(p, m, held, pivot):
    """Many mesh shapes as one. Bullet makes a hull of each object in a file; there is no way to hand them over directly."""
    lines, at = [], 1
    for g in held:
        lines.append(f"o shape_{g}")
        points = [m.geom_pos[g] - pivot + _rotate(m.geom_quat[g], v) for v in _hull(m, g).astype(float)]
        lines += ["v {:.9g} {:.9g} {:.9g}".format(*v) for v in points]
        # Bullet takes the corners from the faces. Which faces is all the same, as long as every corner is in one.
        lines += [f"f {at} {at + k} {at + k + 1}" for k in range(1, len(points) - 1)]
        at += len(points)
    with tempfile.TemporaryDirectory() as folder:
        file = os.path.join(folder, "shapes.obj")
        with open(file, "w") as f:
            f.write("\n".join(lines) + "\n")
        return _thin(p, p.createCollisionShape(pb.GEOM_MESH, fileName=file))


def _shape(p, m, g, pivot):
    pose = dict(collisionFramePosition=m.geom_pos[g] - pivot, collisionFrameOrientation=_xyzw(m.geom_quat[g]))
    t, (a, b, _) = m.geom_type[g], m.geom_size[g]
    if t == mjtGeom.mjGEOM_BOX:
        return p.createCollisionShape(pb.GEOM_BOX, halfExtents=m.geom_size[g], **pose)
    if t == mjtGeom.mjGEOM_SPHERE:
        return p.createCollisionShape(pb.GEOM_SPHERE, radius=a, **pose)
    if int(t) in (mjtGeom.mjGEOM_CYLINDER, mjtGeom.mjGEOM_CAPSULE):
        kind = pb.GEOM_CYLINDER if t == mjtGeom.mjGEOM_CYLINDER else pb.GEOM_CAPSULE
        return p.createCollisionShape(kind, radius=a, height=2*b, **pose)
    if t == mjtGeom.mjGEOM_MESH:
        # Vertices without triangle indices ask Bullet for a convex hull.
        return _thin(p, p.createCollisionShape(pb.GEOM_MESH, vertices=_hull(m, g).tolist(), **pose))
    raise ValueError(f"PyBullet cannot use collision shape {g} of type {t}.")


def _name(m, g):
    return m.geom(g).name or f"shape {g} of {m.body(m.geom_bodyid[g]).name}"


def _surfaces(m, solid):
    """Give the winning surface its coefficient and the other one 1, even for two plain shapes.

    Only a shape that wins some comparisons and loses others needs a second surface.
    Equal slide and rank leave spin to decide, as for two objects in the gripper.
    """
    order = sorted(solid, key=lambda g: (m.geom_priority[g], *m.geom_friction[g, :2]))
    pairs = [(g, h) for g, h in combinations(order, 2) if not _apart(m, g, h)]
    # A coefficient of 1 can still carry spin or roll. Keep the existing spin/roll rules.
    own = {h for g, h in pairs if m.geom_friction[h, 0] != 1 or m.geom_condim[h] == 6
           or (m.geom_condim[h] == 4 and m.geom_priority[h] >= 2)}
    neutral_pairs = {(g, h) for g, h in pairs if g in own}
    return own, neutral_pairs


def _unmarked(m):
    """Explicit sliding coefficients that the two ordinary surfaces cannot supply."""
    found = []
    for a, b, f in zip(m.pair_geom1, m.pair_geom2, m.pair_friction):
        winner = max((a, b), key=lambda g: (m.geom_priority[g], m.geom_friction[g, 0]))
        if m.geom_friction[winner, 0] != f[0] and not _apart(m, a, b):
            found.append((int(a), int(b), float(f[0])))
    return found


def _apart(m, g, h):
    a, b = sorted((int(m.geom_bodyid[g]), int(m.geom_bodyid[h])))
    if (a << 16 | b) in m.exclude_signature:
        return True
    if not (m.geom_contype[g] & m.geom_conaffinity[h] or m.geom_contype[h] & m.geom_conaffinity[g]):
        return True
    # Welded parts form one body. Neighbouring joints skip contact except against the world.
    x, y = m.body_weldid[a], m.body_weldid[b]
    # A fixed arm base is welded to the world too. Its first link can overlap the mount.
    if a and m.body_parentid[b] == a:
        return True
    if x == y or not x or not y:
        return x == y
    return m.body_weldid[m.body_parentid[y]] == x or m.body_weldid[m.body_parentid[x]] == y


def _transmission(m):
    """Each row maps joint positions to one motor's length. Its transpose shares the force back out."""
    weights = np.zeros((m.nu, m.njnt))
    for a in range(m.nu):
        kind, target = m.actuator_trntype[a], m.actuator_trnid[a, 0]
        if m.actuator_biasprm[a, 1] >= 0 or m.actuator_biasprm[a, 0] or m.actuator_dyntype[a]:
            raise ValueError("PyBullet needs a position motor.")
        if kind == mujoco.mjtTrn.mjTRN_JOINT:
            weights[a, target] = 1
        elif kind == mujoco.mjtTrn.mjTRN_TENDON:
            at = m.tendon_adr[target]
            for k in range(at, at + m.tendon_num[target]):
                if m.wrap_type[k] != mujoco.mjtWrap.mjWRAP_JOINT:
                    raise ValueError("PyBullet needs a fixed tendon.")
                weights[a, m.wrap_objid[k]] = m.wrap_prm[k]
        else:
            raise ValueError("PyBullet cannot use this motor connection.")
    return weights * m.actuator_gear[:, :1]


class _Joints:
    """One tree of links in Bullet. Keep its moving joints in Bullet order."""

    def __init__(self, p, m, body, links, joints, weights):
        self.body, self.links = body, links
        self.q, self.v = m.jnt_qposadr[joints], m.jnt_dofadr[joints]
        self.spring, self.rest = m.jnt_stiffness[joints], m.qpos_spring[self.q]
        self.nonlinear = np.flatnonzero(m.jnt_stiffnesspoly[joints].any(axis=1))
        direct = set(m.actuator_trnid[m.actuator_trntype == mujoco.mjtTrn.mjTRN_JOINT, 0])
        for link, j in zip(links, joints):
            opts = dict(jointDamping=m.dof_damping[m.jnt_dofadr[j]])
            # Passive and tendon-driven hinges need the reflected motor inertia to
            # resist acceleration. Bullet has only link inertia. Add the diagonal
            # of a thin disc spinning about the pin, in the link's principal axes.
            rotor = m.dof_armature[m.jnt_dofadr[j]]
            if rotor and j not in direct and m.jnt_type[j] == mjtJoint.mjJNT_HINGE:
                i = m.jnt_bodyid[j]
                axis = _rotate(m.body_iquat[i] * [1, -1, -1, -1], m.jnt_axis[j])
                opts.update(localInertiaDiagonal=m.body_inertia[i] + rotor * (1 + axis**2) / 2)
            elif rotor and m.jnt_type[j] == mjtJoint.mjJNT_SLIDE and not weights[:, j].any():
                # A light part on a stiff spring, such as one turn of a battery spring (0.07 g), flies apart at this time step without
                # the extra inertia the scene gives its joint. As mass it only resists: weight is put on separately, from the model.
                opts.update(mass=m.body_mass[m.jnt_bodyid[j]] + rotor)
            if m.jnt_limited[j]:
                lo, hi = m.jnt_range[j] - m.qpos0[m.jnt_qposadr[j]]
                opts.update(jointLowerLimit=lo, jointUpperLimit=hi)
            p.changeDynamics(body, link, **opts)
        a = self.act = np.flatnonzero(weights[:, joints].any(axis=1))
        self.w = weights[a][:, joints]
        self.gain = m.actuator_gainprm[a, 0]
        self.kp, self.kv = -m.actuator_biasprm[a, 1], -m.actuator_biasprm[a, 2]
        self.damping = m.opt.timestep * self.w.T * self.kv
        # For sliding jaws use the measured tendon speed alone. The free-motion
        # prediction ignores the block and damps even a stationary grip.
        tendon = m.actuator_trntype[a] == mujoco.mjtTrn.mjTRN_TENDON
        drives_hinge = self.w[:, m.jnt_type[joints] == mjtJoint.mjJNT_HINGE].any(axis=1)
        self.damping[:, tendon & ~drives_hinge] = 0
        # The fixed transmission makes this term constant across steps.
        self.joint_damping = np.einsum("ij,jk->ik", self.damping, self.w)
        self.limits = np.where(m.actuator_forcelimited[a, None], m.actuator_forcerange[a], [-np.inf, np.inf]).T
        self.ctrl = np.where(m.actuator_ctrllimited[a, None], m.actuator_ctrlrange[a], [-np.inf, np.inf]).T
        self.joint_limits = np.where(m.jnt_actfrclimited[joints, None], m.jnt_actfrcrange[joints], [-np.inf, np.inf]).T

    def drive(self, p, m, d):
        q, v = d.qpos[self.q], d.qvel[self.v]
        torque = self.spring * (self.rest - q)
        if self.nonlinear.size:
            # A snap spring has zero torque at both stops. Its linear term alone
            # would keep pushing into each stop. Use the full curve at this pose.
            mujoco.mj_passive(m, d)
            torque[self.nonlinear] = d.qfrc_spring[self.v[self.nonlinear]]
        if len(self.act):
            # Bullet's built-in position gains are fractions of an error per step. Use physical gains
            # instead. Predict the next speed for damping so a light wrist doesn't oscillate.
            target = np.clip(d.ctrl[self.act], *self.ctrl)
            force = self.gain * target - self.kp * (self.w @ q) - self.kv * (self.w @ v)
            mass = np.asarray(p.calculateMassMatrix(self.body, (q - m.qpos0[self.q]).tolist()))
            # A dry brake can hold a joint still. Ignoring it here predicts motion
            # even at rest and can damp away nearly all the motor torque. Estimate
            # its reaction from the last step. Bullet applies the brake itself.
            demand = torque + self.w.T @ force
            if self.braked.size:
                demand[self.braked] += self.reaction
            accel = np.linalg.solve(mass + self.joint_damping, demand)
            motor = self.w.T @ np.clip(force - self.damping.T @ accel, *self.limits)
            torque += np.clip(motor, *self.joint_limits)
        p.setJointMotorControlArray(self.body, self.links, pb.TORQUE_CONTROL, forces=torque.tolist())


class Sim(Base):
    # Bullet stops a knock within one step, whatever the step's length. So the force at one step says how long the step is, not how hard
    # the knock was: with half the step it stayed within 20 % in 2 of 24 runs, the mean over 3 ms in 22 (MuJoCo: 29 and 27 of 30).
    knock = 0.003

    def __init__(self, m, d):
        super().__init__(m, d)
        p = self.p = BulletClient(connection_mode=pb.DIRECT)
        p.setTimeStep(m.opt.timestep)
        # How many times Bullet goes over the contacts and joints within a step. Its own default is 50, and at 50 a
        # strong grip is not worked out to the end: a square peg turned 31 degrees in the 2F-85's fingers and a held
        # block crept 2.2 mm, where from 200 up they stay put and the readings stop moving.
        # ENGINE_BULLET_PASSES tries another number, to see whether an answer depends on it.
        p.setPhysicsEngineParameter(numSolverIterations=int(os.environ.get("ENGINE_BULLET_PASSES", 200)))
        p.setGravity(0, 0, 0)
        self.geom, self.bodies, self.trees, self.free, self.fixed, self.weight = {}, {}, [], [], [], []
        children, shapes = [[] for _ in range(m.nbody)], [[] for _ in range(m.nbody)]
        for g in range(m.ngeom):
            if m.geom_contype[g] or m.geom_conaffinity[g]:
                shapes[m.geom_bodyid[g]].append(g)
        # The neutral copy contributes unit slide, zero spin and zero roll.
        # Each pair meets once, and both surfaces report the same shape number.
        # Where many shapes make one part, the first stands for all of them, here and in what contacts() says.
        self.bundles = {}
        for i, held in enumerate(shapes):
            self.bundles.update(found := _bundle(m, held))
            rest = {g for same in found.values() for g in same[1:]}
            shapes[i] = [g for g in held if g not in rest]
        solid = [g for group in shapes for g in group]
        self.slide, neutral_pairs = _surfaces(m, solid)
        self.unmarked = _unmarked(m)
        if self.unmarked:
            g, h, mu = self.unmarked[0]
            print(f"PyBullet: explicit sliding friction differs from the surface rule for {len(self.unmarked)} "
                  f"pair(s), first {_name(m, g)} and {_name(m, h)} (scene asks for {mu:g}).", file=sys.stderr)
        self.neutral = dict.fromkeys(g for g, h in neutral_pairs)
        for g in sorted(self.neutral):
            shapes[m.geom_bodyid[g]].append(g)
        roots = [0]
        for i in range(1, m.nbody):
            j = m.body_jntadr[i]
            if m.body_mocapid[i] >= 0 or (j >= 0 and m.jnt_type[j] == mjtJoint.mjJNT_FREE):
                roots.append(i)
            else:
                children[m.body_parentid[i]].append(i)
        self.joint_links, self.gears, self.locks = {}, {}, {}
        weights = _transmission(m)
        for root in roots:
            self._tree(root, children, shapes, weights)

        def skip(link, g, h):
            use_neutral = (g, h) in neutral_pairs
            return g in self.neutral and (link == self.neutral[g]) != use_neutral

        for ((a, i), g), ((b, j), h) in combinations(self.geom.items(), 2):
            if _apart(m, g, h) or skip((a, i), g, h) or skip((b, j), h, g):
                p.setCollisionFilterPair(a, b, i, j, 0)
        # Two parts that the job joins in the middle of a run, a nut on its thread: made then, at the pose the job writes down (_constraints).
        self.welds, self.joined = [e for e in range(m.neq) if m.eq_type[e] == mujoco.mjtEq.mjEQ_WELD and not d.eq_active[e]], {}
        for e in range(m.neq):
            if not d.eq_active[e]:
                continue
            if m.eq_type[e] == mujoco.mjtEq.mjEQ_CONNECT and m.eq_objtype[e] == mujoco.mjtObj.mjOBJ_BODY:
                # The two pins coincide. Bullet measures anchors from each centre of mass in its principal axes.
                a, b = m.eq_obj1id[e], m.eq_obj2id[e]
                pins = [_rotate(m.body_iquat[i] * [1, -1, -1, -1], point - m.body_ipos[i])
                        for i, point in zip((a, b), m.eq_data[e, :6].reshape(2, 3))]
                p.createConstraint(*self.bodies[a], *self.bodies[b], pb.JOINT_POINT2POINT, [0]*3, *pins)
                continue
            if m.eq_type[e] != mujoco.mjtEq.mjEQ_JOINT or np.any(m.eq_data[e, 2:5]):
                raise ValueError("PyBullet needs a linear coupling between two joints.")
            a, i = self.joint_links[m.eq_obj1id[e]]
            if m.eq_obj2id[e] < 0:
                self.locks[e] = (a, i)
                continue
            b, j = self.joint_links[m.eq_obj2id[e]]
            if a != b:
                raise ValueError("PyBullet needs the coupled joints on the same assembly.")
            gear = p.createConstraint(a, i, b, j, pb.JOINT_GEAR, [1, 0, 0], [0]*3, [0]*3)
            self.gears[e] = gear
        self._constraints()
        self._push()
        self._pull()

    def _constraints(self):
        # A threaded lid releases its locks, screw coupling and turning resistance together.
        p, m = self.p, self.m
        self.active = self.d.eq_active.copy()
        # Zero-speed brakes supply dry friction. Zero force disables the default motors.
        for tree in self.trees:
            tree.braked = np.flatnonzero(m.dof_frictionloss[tree.v]) if len(tree.act) else np.array([], int)
            tree.reaction = np.zeros(len(tree.braked))
            p.setJointMotorControlArray(tree.body, tree.links, pb.VELOCITY_CONTROL,
                                        forces=m.dof_frictionloss[tree.v].tolist())
        for e, (body, link) in self.locks.items():
            if self.active[e]:
                p.setJointMotorControl2(body, link, pb.POSITION_CONTROL, targetPosition=m.eq_data[e, 0], force=1e6)
        for e in self.welds:
            if self.active[e] and e not in self.joined:
                one, two = m.eq_obj1id[e], m.eq_obj2id[e]
                frames = []
                for i, pos, quat in ((one, m.eq_data[e, 3:6], m.eq_data[e, 6:10]), (two, m.eq_data[e, :3], np.array([1., 0, 0, 0]))):
                    back, turn = m.body_iquat[i] * [1, -1, -1, -1], np.empty(4)     # Bullet measures from the centre of mass in its principal axes
                    mujoco.mju_mulQuat(turn, back, quat)
                    frames.append((_rotate(back, pos - m.body_ipos[i]).tolist(), turn[[1, 2, 3, 0]].tolist()))
                self.joined[e] = p.createConstraint(*self.bodies[one], *self.bodies[two], pb.JOINT_FIXED, [0] * 3, frames[0][0], frames[1][0], frames[0][1], frames[1][1])
                p.changeConstraint(self.joined[e], maxForce=1e6)
                self._touching(one, two, 0)     # joined parts are one part: their touch and the joint pushed against each other, and a let-go nut ran on by itself
            elif not self.active[e] and e in self.joined:
                p.removeConstraint(self.joined.pop(e))
                self._touching(m.eq_obj1id[e], m.eq_obj2id[e], 1)
        for e, gear in self.gears.items():
            p.changeConstraint(gear, gearRatio=-m.eq_data[e, 1], relativePositionTarget=m.eq_data[e, 0],
                               maxForce=1e6 if self.active[e] else 0, erp=0.2)

    def _touching(self, one, two, on):
        """Whether the shapes of these two parts may touch each other. Pairs the scene keeps apart stay apart."""
        mine = {i: [(key, g) for key, g in self.geom.items() if self.m.geom_bodyid[g] == i] for i in (one, two)}
        for (a, i), g in mine[one]:
            for (b, j), h in mine[two]:
                if not _apart(self.m, g, h):
                    self.p.setCollisionFilterPair(a, b, i, j, on)

    def _tree(self, root, children, shapes, weights):
        m, p = self.m, self.p
        # Bullet identifies a contact by link. Give each extra shape a weightless fixed link of its own.
        rows, chain = [], {}

        def visit(i, parent):
            # One link per axis. Apply the body pose on the first, mass and shapes on the last.
            if m.body_jntnum[i] > 1:
                first = m.body_jntadr[i]
                last = first + m.body_jntnum[i] - 1
                for j in range(first, last):
                    chain[len(rows)] = (j, i if j == first else None)
                    rows.append((None, parent, None))
                    parent = len(rows) - 1
                chain[len(rows)] = (last, None)
            index = len(rows)
            rows.append((i, parent, shapes[i][0] if shapes[i] else None))
            for g in shapes[i][1:]:
                rows.append((None, index, g))
            for child in children[i]:
                visit(child, index)

        visit(root, -1)

        free = m.body_jntadr[root] >= 0
        mass, collision, pos, rot, com, axes, kinds, directions = [], [], [], [], [], [], [], []
        links, joints = [], []
        pivots = np.zeros((len(rows), 3))
        for k, (i, parent, g) in enumerate(rows):
            j, pose = chain.get(k, (m.body_jntadr[i] if i is not None else -1, i))
            # Bullet hinges at the link origin. Shift the origin to the pin, leaving
            # the mass, shapes and child mounts where they were in the scene.
            if j >= 0 and k:
                pivots[k] = m.jnt_pos[j]
            collision.append(-1 if g is None else _shapes(p, m, self.bundles[g], pivots[k]) if g in self.bundles else _shape(p, m, g, pivots[k]))
            mass.append(m.body_mass[i] if i is not None and (k or free) else 0.)
            pos.append(m.body_pos[pose] + _rotate(m.body_quat[pose], pivots[k]) if pose is not None else np.zeros(3))
            if k:
                pos[-1] -= pivots[parent]
            rot.append(_xyzw(m.body_quat[pose]) if pose is not None else [0, 0, 0, 1])
            com.append(m.body_ipos[i] - pivots[k] if mass[-1] else [0]*3)
            axes.append(_xyzw(m.body_iquat[i]) if mass[-1] else [0, 0, 0, 1])
            if not k:
                continue
            if j < 0:
                kinds.append(pb.JOINT_FIXED)
                directions.append([0]*3)
                continue
            if m.jnt_type[j] == mjtJoint.mjJNT_BALL:
                raise ValueError(f"PyBullet cannot use joint {m.joint(j).name}.")
            kinds.append(pb.JOINT_REVOLUTE if m.jnt_type[j] == mjtJoint.mjJNT_HINGE else pb.JOINT_PRISMATIC)
            directions.append(m.jnt_axis[j])
            links.append(k - 1)
            joints.append(j)
        body = p.createMultiBody(baseMass=mass[0], baseCollisionShapeIndex=collision[0],
            basePosition=pos[0], baseOrientation=rot[0], baseInertialFramePosition=com[0],
            baseInertialFrameOrientation=axes[0], linkMasses=mass[1:], linkCollisionShapeIndices=collision[1:],
            linkVisualShapeIndices=[-1]*len(kinds), linkPositions=pos[1:], linkOrientations=rot[1:],
            linkInertialFramePositions=com[1:], linkInertialFrameOrientations=axes[1:],
            linkParentIndices=[r[1] for r in rows[1:]], linkJointTypes=kinds, linkJointAxis=directions,
            flags=pb.URDF_USE_SELF_COLLISION | pb.URDF_USE_SELF_COLLISION_INCLUDE_PARENT)
        if body < 0:
            raise ValueError("PyBullet could not build the assembly.")
        if p.getNumJoints(body) != len(kinds):
            raise ValueError(f"PyBullet takes {p.getNumJoints(body)} parts per body, this one has {len(kinds)}.")
        p.changeDynamics(body, -1, linearDamping=0, angularDamping=0)
        seen = set()
        for k, (i, _, g) in enumerate(rows):
            link = k - 1
            if i is not None:
                self.bodies[i] = (body, link)
            if mass[k]:
                p.changeDynamics(body, link, localInertiaDiagonal=m.body_inertia[i])
                # Gravity starts at zero. Only the weight left after compensation acts on each part.
                if m.body_gravcomp[i] != 1:
                    self.weight.append((body, link, i, m.opt.gravity * mass[k] * (1 - m.body_gravcomp[i])))
            if g is not None:
                self.geom[body, link] = g
                if g in seen:
                    self.neutral[g] = (body, link)
                    p.changeDynamics(body, link, lateralFriction=1.)
                    continue
                seen.add(g)
                if g not in self.slide:
                    p.changeDynamics(body, link, lateralFriction=1.)
                    continue
                p.changeDynamics(body, link, lateralFriction=m.geom_friction[g, 0])
                if m.geom_condim[g] == 4 and m.geom_priority[g] >= 2:
                    p.changeDynamics(body, link, spinningFriction=m.geom_friction[g, 1])
                if m.geom_condim[g] == 6:
                    # The last two coefficients are resisting torque per newton of normal force (metres).
                    _, spin, roll = m.geom_friction[g]
                    p.changeDynamics(body, link, spinningFriction=spin, rollingFriction=roll)
        if free:
            if joints:
                raise ValueError("PyBullet needs a loose object with no moving joints.")
            j = m.body_jntadr[root]
            self.free.append((body, root, m.jnt_qposadr[j], m.jnt_dofadr[j]))
        if m.body_mocapid[root] >= 0:
            self.fixed.append((body, m.body_mocapid[root]))
        if links:
            self.joint_links.update((j, (body, link)) for j, link in zip(joints, links))
            self.trees.append(_Joints(p, m, body, links, joints, weights))

    def _push(self):
        """A placement or knock may have changed the scene between steps."""
        p, m, d = self.p, self.m, self.d
        mujoco.mj_kinematics(m, d)
        mujoco.mj_camlight(m, d)        # a camera on the hand goes with the hand: without this its picture stays where the run began
        mujoco.mj_comPos(m, d)
        for body, k in self.fixed:
            p.resetBasePositionAndOrientation(body, d.mocap_pos[k], _xyzw(d.mocap_quat[k]))
        for t in self.trees:
            for link, q, v in zip(t.links, t.q, t.v):
                p.resetJointState(t.body, link, d.qpos[q] - m.qpos0[q], d.qvel[v])
        for body, i, _, v in self.free:
            # Bullet tracks the centre of mass. MuJoCo tracks the body origin and stores spin locally.
            quat = np.empty(4)
            mujoco.mju_mulQuat(quat, d.xquat[i], m.body_iquat[i])
            spin = d.xmat[i].reshape(3, 3) @ d.qvel[v+3:v+6]
            p.resetBasePositionAndOrientation(body, d.xipos[i], _xyzw(quat))
            p.resetBaseVelocity(body, d.qvel[v:v+3] + np.cross(spin, d.xipos[i] - d.xpos[i]), spin)

    def _pull(self):
        p, m, d = self.p, self.m, self.d
        for t in self.trees:
            state = p.getJointStates(t.body, t.links)
            d.qpos[t.q] = m.qpos0[t.q] + [s[0] for s in state]
            d.qvel[t.v] = [s[1] for s in state]
            if t.braked.size:
                t.reaction[:] = [state[i][3] for i in t.braked]
        for body, i, q, v in self.free:
            pos, quat = p.getBasePositionAndOrientation(body)
            speed, spin = p.getBaseVelocity(body)
            orient = d.qpos[q+3:q+7]
            mujoco.mju_mulQuat(orient, np.roll(quat, 1), m.body_iquat[i] * [1, -1, -1, -1])
            r = np.empty(9)
            mujoco.mju_quat2Mat(r, orient)
            offset = r.reshape(3, 3) @ m.body_ipos[i]
            d.qpos[q:q+3] = pos - offset
            d.qvel[v:v+3] = speed - np.cross(spin, offset)
            d.qvel[v+3:v+6] = r.reshape(3, 3).T @ spin
        mujoco.mj_kinematics(m, d)
        mujoco.mj_camlight(m, d)        # a camera on the hand goes with the hand: without this its picture stays where the run began
        mujoco.mj_comPos(m, d)
        mujoco.mj_comVel(m, d)
        mujoco.mj_tendon(m, d)
        mujoco.mj_transmission(m, d)
        self.mirror = [x.copy() for x in (d.qpos, d.qvel, d.mocap_pos, d.mocap_quat)]

    def step(self):
        p, m, d = self.p, self.m, self.d
        if any(not np.array_equal(x, y) for x, y in zip(self.mirror, (d.qpos, d.qvel, d.mocap_pos, d.mocap_quat))):
            self._push()
        if not np.array_equal(d.eq_active, self.active):
            self._constraints()
        for body, link, i, weight in self.weight:
            p.applyExternalForce(body, link, weight, d.xipos[i], pb.WORLD_FRAME)
        for body, i, _, _ in self.free:
            if d.xfrc_applied[i].any():     # a force from outside on a loose part's centre of mass (a knock by push)
                p.applyExternalForce(body, -1, d.xfrc_applied[i, :3], d.xipos[i], pb.WORLD_FRAME)
                p.applyExternalTorque(body, -1, d.xfrc_applied[i, 3:], pb.WORLD_FRAME)
        for tree in self.trees:
            tree.drive(p, m, d)
        p.stepSimulation()
        if self.watch:
            self.watch.pushes(self.downward(self.watch.geoms))
        d.time += m.opt.timestep
        self._pull()

    def downward(self, geoms):
        for c in self.p.getContactPoints():
            a, b = self.geom[c[1], c[3]], self.geom[c[2], c[4]]
            if (a in geoms) == (b in geoms) or c[9] <= 0:
                continue
            # Normal and both friction forces on A. Positions 5 and 6 are on A and B.
            z = c[9]*c[7][2] + c[10]*c[11][2] + c[12]*c[13][2]
            if a in geoms and z < 0:
                yield b, c[6]
            elif b in geoms and z > 0:
                yield a, c[5]

    def contacts(self):
        return [(self.geom[c[1], c[3]], self.geom[c[2], c[4]], c[9])
                for c in self.p.getContactPoints() if c[9] > 0]
