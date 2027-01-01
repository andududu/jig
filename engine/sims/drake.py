"""The same scene in Drake. Built part by part from the compiled MuJoCo scene, so sizes, weights, joints,
motors and starting pose are the same numbers. What differs is how contact and friction are worked out.

What is carried over: bodies and their weight, hinges and slides with their limits, damping, dry friction, springs
and motor inertia, position motors with their force limits, finger linkages, every shape that can collide
(meshes as their outer hull, as in MuJoCo), pairs that are told not to collide, and the arm carrying its own weight.

Moving objects press against each other, the gripper and fixed surfaces over an area. The robot and fixtures
are rigid. Two rigid shapes or a pair involving a mesh touch at a point. With only points (ENGINE_DRAKE_PATCH=0),
a flat block on a flat floor sank 0.7 mm and kept turning slowly on one point, where MuJoCo rests it on four.
Drake combines friction from both surfaces. See _friction for how we preserve the scene's priorities.

Rolling friction is approximated between free bodies and against fixed surfaces.
Not here yet: twisting friction, ball joints, tendons other than a motor shared between paired joints.
A spring that is not a plain one (a switch that snaps over) is worked out by MuJoCo each step and applied in Drake.
"""
import os
from itertools import combinations

import mujoco
import numpy as np
from mujoco import mjtGeom, mjtJoint
from pydrake.common.eigen_geometry import Quaternion
from pydrake.geometry import (AddCompliantHydroelasticProperties, AddContactMaterial, AddRigidHydroelasticProperties,
                              Box, Capsule, CollisionFilterDeclaration, Convex, Cylinder,
                              Ellipsoid, GeometrySet, ProximityProperties, Sphere)
from pydrake.math import RigidTransform, RotationMatrix
from pydrake.multibody.math import SpatialForce, SpatialVelocity
from pydrake.multibody.plant import (AddMultibodyPlantSceneGraph, ContactModel, CoulombFriction,
                                     DiscreteContactApproximation, ExternallyAppliedSpatialForce)
from pydrake.multibody.tree import (FixedOffsetFrame, PdControllerGains, PrismaticJoint, PrismaticSpring,
                                    RevoluteJoint, RevoluteSpring, RotationalInertia, SpatialInertia)
from pydrake.systems.framework import DiagramBuilder

from . import Sim as Base

STIFF = 2e5         # N/m for each surface where two shapes meet at a point. Two in series give 1e5: 20 N sinks in 0.2 mm.
RUBBER = 1e7        # Pa for moving objects that deform over a contact area, about as hard as a car tyre.
PATCH = os.environ.get("ENGINE_DRAKE_PATCH", "1") == "1"    # flat faces touch over an area, not at one point


def _pose(pos, quat):
    return RigidTransform(RotationMatrix(Quaternion(np.asarray(quat, float) / np.linalg.norm(quat))), np.asarray(pos, float))


def _shape(m, g):
    t, (a, b, c) = m.geom_type[g], m.geom_size[g]
    if t == mjtGeom.mjGEOM_BOX:
        return Box(2 * a, 2 * b, 2 * c)
    if t == mjtGeom.mjGEOM_SPHERE:
        return Sphere(a)
    if t == mjtGeom.mjGEOM_CYLINDER:
        return Cylinder(a, 2 * b)
    if t == mjtGeom.mjGEOM_CAPSULE:
        return Capsule(a, 2 * b)
    if t == mjtGeom.mjGEOM_ELLIPSOID:
        return Ellipsoid(a, b, c)
    if t == mjtGeom.mjGEOM_MESH:
        i = m.geom_dataid[g]
        points = m.mesh_vert[m.mesh_vertadr[i]: m.mesh_vertadr[i] + m.mesh_vertnum[i]]
        return Convex(points.T.astype(float), f"mesh{g}")
    raise ValueError(f"Drake: no shape for geom type {t}")


def _resolution(m, g):
    # Length says nothing about the circle a pad meets. Even a 2 mm lower
    # bound on the edge length would leave the small cup ribs angular.
    if int(m.geom_type[g]) in (mjtGeom.mjGEOM_CYLINDER, mjtGeom.mjGEOM_CAPSULE):
        return float(m.geom_size[g, 0]) / 4
    return max(0.002, float(m.geom_size[g].max()) / 4)


def _friction(m, solid):
    """Yield shape, Drake coefficient and shapes to exclude from this surface.

    Order by priority, then friction. The earlier surface contributes H, the later
    contributes uH/(2H-u), so Drake's harmonic mean gives the winner's u exactly.
    A shape that can both win and lose may need two collision surfaces. Their
    filters are disjoint so each pair meets just once. Neither adds mass.
    """
    order = sorted(solid, key=lambda g: (m.geom_priority[g], m.geom_friction[g, 0]))
    high = max(m.geom_friction[g, 0] for g in solid)
    for i, g in enumerate(order):
        u = m.geom_friction[g, 0]
        if not i or u == high:
            yield g, high, ()
        else:
            yield g, u * high / (2 * high - u), order[i + 1:]
            if i + 1 < len(order):
                yield g, high, order[:i]


class Sim(Base):
    def __init__(self, m, d):
        super().__init__(m, d)
        builder = DiagramBuilder()
        plant, graph = AddMultibodyPlantSceneGraph(builder, time_step=m.opt.timestep)
        plant.SetUseSampledOutputPorts(False)
        plant.set_contact_model(ContactModel.kHydroelasticWithFallback if PATCH else ContactModel.kPoint)
        # Drake's own default, by a rule written before the counts. We had kSap until 1 January 2027.
        plant.set_discrete_contact_approximation(DiscreteContactApproximation.kLagged)
        things, robot = plant.AddModelInstance("things"), plant.AddModelInstance("robot")
        plant.set_gravity_enabled(robot, False)         # the arm's own controller carries its weight (gravcomp = 1)
        bodies, joints, free, self.odd = [plant.world_body()], {}, [], []
        self.mounts = {}
        for i in range(1, m.nbody):
            r = RotationMatrix(Quaternion(m.body_iquat[i])).matrix()
            inertia = r @ np.diag(m.body_inertia[i]) @ r.T
            mass = SpatialInertia.MakeFromCentralInertia(m.body_mass[i], m.body_ipos[i], RotationalInertia(
                *inertia.diagonal(), inertia[0, 1], inertia[0, 2], inertia[1, 2])) if m.body_mass[i] else SpatialInertia.Zero()
            if m.body_gravcomp[i] not in (0, 1):
                raise ValueError("Drake: partial gravity compensation is not carried over")
            b = plant.AddRigidBody(m.body(i).name or f"body{i}", robot if m.body_gravcomp[i] else things, mass)
            bodies.append(b)
            parent = bodies[m.body_parentid[i]]
            k = m.body_mocapid[i]
            if k >= 0:
                # A mocap body has a prescribed pose and zero velocity even during a knock.
                # Weld it to an adjustable frame so its shapes and child joints move with it.
                x = _pose(d.mocap_pos[k], d.mocap_quat[k])
                self.mounts[k] = plant.AddFrame(FixedOffsetFrame(f"fixture{k}", parent.body_frame(), x))
                plant.WeldFrames(self.mounts[k], b.body_frame())
                continue
            x = _pose(m.body_pos[i], m.body_quat[i])
            if not m.body_jntnum[i]:
                plant.WeldFrames(parent.body_frame(), b.body_frame(), x)
                continue
            j = m.body_jntadr[i]
            if m.jnt_type[j] == mjtJoint.mjJNT_FREE:
                free.append((i, j, b))
                continue
            # One link per axis in scene order. Only the last carries mass and shapes.
            end = j + m.body_jntnum[i]
            for j in range(j, end):
                if m.jnt_type[j] == mjtJoint.mjJNT_BALL:
                    raise ValueError(f"Drake: joint {m.joint(j).name} is of a kind not carried over")
                link = b if j == end - 1 else plant.AddRigidBody(f"axis{j}", b.model_instance(), SpatialInertia.Zero())
                # The Robotiq finger pivots away from the body origin. Move both frames to the
                # pin so the body still has its original pose when the joint angle is zero.
                child = link.body_frame()
                if np.any(m.jnt_pos[j]):
                    offset = RigidTransform(m.jnt_pos[j])
                    x = x @ offset
                    child = plant.AddFrame(FixedOffsetFrame(f"pivot{j}", child, offset))
                frame = plant.AddFrame(FixedOffsetFrame(f"mount{j}", parent.body_frame(), x))
                hinge = m.jnt_type[j] == mjtJoint.mjJNT_HINGE
                # The body sits where the scene puts it when the joint reads `zero` (MuJoCo's ref). Drake's joint reads 0 there.
                zero = m.qpos0[m.jnt_qposadr[j]]
                low, high = m.jnt_range[j] - zero if m.jnt_limited[j] else (-np.inf, np.inf)
                v = m.jnt_dofadr[j]
                joint = plant.AddJoint((RevoluteJoint if hinge else PrismaticJoint)(
                    m.joint(j).name or f"joint{j}", frame, child, m.jnt_axis[j], low, high, m.dof_damping[v]))
                if m.dof_frictionloss[v]:
                    joint.set_default_dry_friction(m.dof_frictionloss[v])
                if m.jnt_stiffness[j] < 0 or np.any(m.jnt_stiffnesspoly[j]):
                    self.odd.append((joint, v))     # a spring that is not a plain one, such as a switch that snaps over
                elif m.jnt_stiffness[j]:
                    plant.AddForceElement((RevoluteSpring if hinge else PrismaticSpring)(
                        joint, m.qpos_spring[m.jnt_qposadr[j]] - zero, m.jnt_stiffness[j]))
                joints[j] = joint
                parent, x = link, RigidTransform()

        # Motors. MuJoCo: force = gain * ctrl - kp * length - kv * speed, within a limit. Drake: the same as a
        # position motor on each joint. A motor shared between joints by a tendon gives each joint its share.
        targets = []        # (ctrl index, ctrl -> target position) in robot actuator order
        share = {}
        for a in range(m.nu):
            gain, kp, kv = m.actuator_gainprm[a, 0], -m.actuator_biasprm[a, 1], -m.actuator_biasprm[a, 2]
            most = m.actuator_forcerange[a, 1] if m.actuator_forcelimited[a] else np.inf
            kind, target = m.actuator_trntype[a], m.actuator_trnid[a, 0]
            if kind == mujoco.mjtTrn.mjTRN_JOINT:
                parts = [(target, 1.0)]
            elif kind == mujoco.mjtTrn.mjTRN_TENDON:
                at, n = m.tendon_adr[target], m.tendon_num[target]
                parts = [(int(m.wrap_objid[at + k]), float(m.wrap_prm[at + k])) for k in range(n)]
                if abs(sum(c for _, c in parts) - 1) > 1e-9:
                    raise ValueError("Drake: this shared motor is of a kind not carried over")
            else:
                raise ValueError("Drake: this motor is of a kind not carried over")
            if kp <= 0 or m.actuator_biasprm[a, 0]:
                raise ValueError("Drake: only position motors are carried over")
            for j, c in parts:
                share[j] = (a, gain / kp, c * kp, c * kv, c * most)
        for j, joint in joints.items():
            armature = m.dof_armature[m.jnt_dofadr[j]]
            if j not in share and not armature:
                continue
            # Drake stores rotor inertia on an actuator. A passive hinge gets no controller
            # or applied torque, but still occupies a slot in the desired-state input.
            a, scale, kp, kv, most = share.get(j, (0, 0, 0, 0, np.inf))
            motor = plant.AddJointActuator(f"motor{j}", joint, most)
            motor.set_default_rotor_inertia(armature)
            if j in share:
                motor.set_controller_gains(PdControllerGains(p=kp, d=kv))
            if motor.model_instance() == robot:
                targets.append((a, scale, m.qpos0[m.jnt_qposadr[j]]))
        self.locks, self.couplers = {}, {}
        self.friction = [(joint, m.jnt_dofadr[j]) for j, joint in joints.items() if m.dof_frictionloss[m.jnt_dofadr[j]]]
        for e in range(m.neq):
            if m.eq_type[e] == mujoco.mjtEq.mjEQ_CONNECT and m.eq_active0[e] and m.eq_objtype[e] == mujoco.mjtObj.mjOBJ_BODY:
                # Close each finger loop by keeping the two local anchor points together.
                plant.AddBallConstraint(bodies[m.eq_obj1id[e]], m.eq_data[e, :3], bodies[m.eq_obj2id[e]], m.eq_data[e, 3:6])
                continue
            if m.eq_type[e] != mujoco.mjtEq.mjEQ_JOINT or not m.eq_active0[e] or np.any(m.eq_data[e, 2:5]):
                raise ValueError("Drake: this coupling between parts is of a kind not carried over")
            j, other = m.eq_obj1id[e], m.eq_obj2id[e]
            if other < 0:
                if m.eq_data[e, 0] or d.qpos[m.jnt_qposadr[j]] != m.qpos0[m.jnt_qposadr[j]]:
                    raise ValueError("Drake can only lock a joint at its starting reference.")
                self.locks[e] = joints[j]
            else:
                self.couplers[e] = plant.AddCouplerConstraint(joints[j], joints[other], m.eq_data[e, 1], m.eq_data[e, 0])

        solid = [g for g in range(m.ngeom) if m.geom_contype[g] or m.geom_conaffinity[g]]
        meshed = any(m.geom_type[g] == mjtGeom.mjGEOM_MESH and m.body_weldid[m.geom_bodyid[g]] and not m.body(m.geom_bodyid[g]).name.startswith("r_") for g in solid)
        loose = lambda body: m.body_weldid[body] != 0 and m.body_mocapid[body] < 0
        self.geom, on, filters = {}, {}, {}
        for g, rub, skip in _friction(m, solid):
            props = ProximityProperties()
            # No damping of our own: Drake's default, 50 s/m. We had 1.0, which kSap ignored and which let a grip rattle with kLagged.
            AddContactMaterial(point_stiffness=STIFF, friction=CoulombFriction(rub, rub), properties=props)
            mesh, hand = m.geom_type[g] == mjtGeom.mjGEOM_MESH, m.body(m.geom_bodyid[g]).name.startswith("r_")
            if PATCH and meshed and not hand and (mesh or loose(m.geom_bodyid[g])):
                # A thing made of meshes is hard and the pads give way, so that they touch over an area too. One point per
                # piece let a box turn in the fingers at a fifth of what the same box as a plain shape holds (test_twist.py).
                # Soft pieces don't work: some of a scan's are so thin that Drake stops.
                # A loose plain shape in such a scene is hard too: the wire of a battery spring sank 1.7 mm into a soft battery.
                AddRigidHydroelasticProperties(0.01 if mesh else _resolution(m, g), props)       # a mesh has its own corners; a round shape needs them, or it is a prism
            elif PATCH and meshed and hand and not mesh:
                AddCompliantHydroelasticProperties(_resolution(m, g), RUBBER, props)
            elif PATCH and not mesh:
                # Only one side needs to deform for a patch. Rigid gripper pads
                # and fixtures save intersecting two volume meshes each step.
                resolution = _resolution(m, g)
                body = m.geom_bodyid[g]
                if m.body_weldid[body] == 0 or m.body_mocapid[body] >= 0 or m.body(body).name.startswith("r_"):
                    AddRigidHydroelasticProperties(resolution, props)
                else:
                    AddCompliantHydroelasticProperties(resolution, RUBBER, props)
            gid = plant.RegisterCollisionGeometry(bodies[m.geom_bodyid[g]], _pose(m.geom_pos[g], m.geom_quat[g]),
                                                  _shape(m, g), f"shape{g}_{len(self.geom)}", props)
            self.geom[gid] = g
            if skip:
                filters[gid] = set(skip)
            on.setdefault(int(m.geom_bodyid[g]), []).append(gid)
        plant.Finalize()
        # Pairs the scene says must not collide. Parent and child never do, in either simulator.
        apart = graph.collision_filter_manager()
        for gid, skip in filters.items():
            others = GeometrySet([k for k, g in self.geom.items() if g in skip])
            apart.Apply(CollisionFilterDeclaration().ExcludeBetween(GeometrySet([gid]), others))
        # Drake leaves out only parts joined directly. MuJoCo takes parts bolted together as one: ALOHA's gripper is bolted to the link that
        # turns on the wrist, overlaps the wrist, and was pressed on it with 390 N here until 1 January 2027.
        for a, b in combinations(on, 2):
            x, y = m.body_weldid[a], m.body_weldid[b]
            if x != y and x and y and (m.body_weldid[m.body_parentid[y]] == x or m.body_weldid[m.body_parentid[x]] == y):
                apart.Apply(CollisionFilterDeclaration().ExcludeBetween(GeometrySet(on[a]), GeometrySet(on[b])))
        for sig in m.exclude_signature:
            one, two = on.get(int(sig) >> 16), on.get(int(sig) & 0xFFFF)
            if one and two:
                apart.Apply(CollisionFilterDeclaration().ExcludeBetween(GeometrySet(one), GeometrySet(two)))

        self.diagram = builder.Build()
        self.root = self.diagram.CreateDefaultContext()
        self.plant, self.robot, self.free = plant, robot, free
        self.ctx = plant.GetMyMutableContextFromRoot(self.root)
        self.q = np.array([[joints[j].position_start(), m.jnt_qposadr[j]] for j in joints], int).reshape(-1, 2)
        self.v = np.array([[joints[j].velocity_start(), m.jnt_dofadr[j]] for j in joints], int).reshape(-1, 2)
        # The desired-state port wants positions then speeds, in the plant's own motor order for this instance.
        self.ctrl = np.array([a for a, _, _ in targets], int)
        self.scale = np.array([s for _, s, _ in targets])
        self.rest = np.array([z for _, _, z in targets])
        self.zero = m.qpos0[self.q[:, 1]] if len(self.q) else np.zeros(0)
        self.push = plant.get_applied_generalized_force_input_port()
        self.shove, self.shoved, self.bodies = plant.get_applied_spatial_force_input_port(), False, bodies
        self.want, self.results = plant.get_desired_state_input_port(robot), plant.get_contact_results_output_port()
        self.fixed, self.orientation = d.mocap_pos.copy(), d.mocap_quat.copy()
        # Rolling resistance may come from a fixed support or from the object itself.
        self.rolling = {g for g in solid if m.geom_condim[g] == 6}
        self.angular_start = {i: b.floating_velocities_start_in_v() for i, _, b in free} if self.rolling else {}
        self._push()
        self._constraints()
        self._pull()

    def _constraints(self):
        # A threaded lid releases its locks, screw coupling and turning resistance together.
        self.active = self.d.eq_active.copy()
        for e, joint in self.locks.items():
            if self.active[e]:
                joint.Lock(self.ctx)
            else:
                joint.Unlock(self.ctx)
        for e, constraint in self.couplers.items():
            self.plant.SetConstraintActiveStatus(self.ctx, constraint, bool(self.active[e]))
        for joint, v in self.friction:
            joint.SetDryFriction(self.ctx, self.m.dof_frictionloss[v])

    def _push(self):
        """Set Drake's state from d: at the start, and when something outside moved a thing (a knock)."""
        m, d, plant, ctx = self.m, self.d, self.plant, self.ctx
        q, v = plant.GetPositions(ctx), plant.GetVelocities(ctx)
        q[self.q[:, 0]], v[self.v[:, 0]] = d.qpos[self.q[:, 1]] - self.zero, d.qvel[self.v[:, 1]]
        plant.SetPositions(ctx, q)
        plant.SetVelocities(ctx, v)
        for i, j, body in self.free:
            qa, va = m.jnt_qposadr[j], m.jnt_dofadr[j]
            x = _pose(d.qpos[qa:qa + 3], d.qpos[qa + 3:qa + 7])
            plant.SetFreeBodyPose(ctx, body, x)
            # MuJoCo keeps the turning speed in the body's own frame, Drake in the world's.
            plant.SetFreeBodySpatialVelocity(ctx, body, SpatialVelocity(x.rotation().matrix() @ d.qvel[va + 3:va + 6], d.qvel[va:va + 3]))

    def _pull(self):
        m, d, plant, ctx = self.m, self.d, self.plant, self.ctx
        q, v = plant.GetPositions(ctx), plant.GetVelocities(ctx)
        d.qpos[self.q[:, 1]], d.qvel[self.v[:, 1]] = q[self.q[:, 0]] + self.zero, v[self.v[:, 0]]
        for i, j, body in self.free:
            qa, va = m.jnt_qposadr[j], m.jnt_dofadr[j]
            x, s = plant.EvalBodyPoseInWorld(ctx, body), plant.EvalBodySpatialVelocityInWorld(ctx, body)
            d.qpos[qa:qa + 3], d.qpos[qa + 3:qa + 7] = x.translation(), x.rotation().ToQuaternion().wxyz()
            d.qvel[va:va + 3], d.qvel[va + 3:va + 6] = s.translational(), x.rotation().matrix().T @ s.rotational()
        mujoco.mj_kinematics(m, d)
        mujoco.mj_camlight(m, d)        # a camera on the hand goes with the hand: without this its picture stays where the run began
        mujoco.mj_comPos(m, d)
        mujoco.mj_comVel(m, d)
        # The brain reads the gripper motor's travel, including its shared tendon.
        mujoco.mj_tendon(m, d)
        mujoco.mj_transmission(m, d)
        self.mirror = (d.qpos.copy(), d.qvel.copy())

    def step(self):
        d = self.d
        if self.mounts and (not np.array_equal(d.mocap_pos, self.fixed) or not np.array_equal(d.mocap_quat, self.orientation)):
            for k, frame in self.mounts.items():
                frame.SetPoseInParentFrame(self.ctx, _pose(d.mocap_pos[k], d.mocap_quat[k]))
            self.fixed[:], self.orientation[:] = d.mocap_pos, d.mocap_quat
        if not (np.array_equal(d.qpos, self.mirror[0]) and np.array_equal(d.qvel, self.mirror[1])):
            self._push()
        if not np.array_equal(d.eq_active, self.active):
            self._constraints()
        target = d.ctrl[self.ctrl] * self.scale - self.rest
        self.want.FixValue(self.ctx, np.concatenate([target, np.zeros(len(target))]))
        if self.odd or self.rolling:
            force = np.zeros(self.plant.num_velocities())
            if self.odd:
                # MuJoCo supplies the force of a spring that snaps over at this pose.
                mujoco.mj_passive(self.m, d)
                for joint, v in self.odd:
                    force[joint.velocity_start()] = d.qfrc_spring[v]
            self.push.FixValue(self.ctx, force)
            if self.rolling:
                self._resist_rolling(force)
        if self.shoved or d.xfrc_applied.any():
            # A force from outside on a body's centre of mass, as MuJoCo reads xfrc_applied (a knock by push).
            forces = []
            for i in np.flatnonzero(d.xfrc_applied.any(axis=1)):
                f = ExternallyAppliedSpatialForce()
                f.body_index, f.p_BoBq_B = self.bodies[i].index(), self.m.body_ipos[i]
                f.F_Bq_W = SpatialForce(d.xfrc_applied[i, 3:], d.xfrc_applied[i, :3])
                forces.append(f)
            self.shove.FixValue(self.ctx, forces)
            self.shoved = bool(forces)
        if self.watch:
            self.watch.pushes(self.downward(self.watch.geoms))
        self.ctx.SetDiscreteState(self.plant.EvalUniquePeriodicDiscreteUpdate(self.ctx).get_value().copy())
        d.time += self.m.opt.timestep
        self._pull()

    def _resist_rolling(self, force):
        """Estimate contact load, then oppose relative rolling. Leave spin about the normal alone."""
        m, dt = self.m, self.m.opt.timestep
        v = self.plant.GetVelocities(self.ctx)
        omega = {i: v[j:j + 3].copy() for i, j in self.angular_start.items()}
        for a, b, load, normal in self._loads():
            if not load or (a not in self.rolling and b not in self.rolling):
                continue
            if m.geom_priority[a] < m.geom_priority[b] or (m.geom_priority[a] == m.geom_priority[b] and b in self.rolling):
                a, b = b, a
            if a not in self.rolling:
                continue
            radius = m.geom_friction[a, 2]
            if m.geom_priority[a] == m.geom_priority[b]:
                radius = max(radius, m.geom_friction[b, 2])
            i, j = m.geom_bodyid[a], m.geom_bodyid[b]
            if i not in omega:
                i, j = j, i
            if i not in omega or (j not in omega and m.body_weldid[j] != 0 and m.body_mocapid[j] < 0):
                continue
            relative = omega[i] - omega.get(j, 0.0)
            roll = relative - (relative @ normal) * normal
            speed = np.linalg.norm(roll)
            if not speed:
                continue

            # One brake per pair. The least principal inertia bounds the speed change.
            # Account for previous impulses so several contacts cannot each stop the same ball.
            inv_i = 1 / min(m.body_inertia[i])
            inv_j = 1 / min(m.body_inertia[j]) if j in omega else 0.0
            torque = -min(load * radius / speed, 1 / (dt * (inv_i + inv_j))) * roll
            start = self.angular_start[i]
            force[start:start + 3] += torque
            omega[i] += dt * inv_i * torque
            if j in omega:
                start = self.angular_start[j]
                force[start:start + 3] -= torque
                omega[j] -= dt * inv_j * torque
        self.push.FixValue(self.ctx, force)

    def downward(self, geoms):
        got = self.results.Eval(self.ctx)
        for k in range(got.num_point_pair_contacts()):
            c = got.point_pair_contact_info(k)
            p = c.point_pair()
            a, b = self.geom[p.id_A], self.geom[p.id_B]
            z = c.contact_force()[2]     # on B
            if a in geoms and z > 0:
                yield b, p.p_WCb
            elif b in geoms and z < 0:
                yield a, p.p_WCa
        for k in range(got.num_hydroelastic_contacts()):
            c = got.hydroelastic_contact_info(k)
            patch = c.contact_surface()
            a, b = self.geom[patch.id_M()], self.geom[patch.id_N()]
            z = c.F_Ac_W().translational()[2]     # on M
            if (a in geoms and z < 0) or (b in geoms and z > 0):
                mesh = patch.tri_mesh_W() if patch.is_triangle() else patch.poly_mesh_W()
                for i in range(patch.num_vertices()):
                    yield (b if a in geoms else a), mesh.vertex(i)

    def _loads(self):
        got = self.results.Eval(self.ctx)
        for k in range(got.num_point_pair_contacts()):
            c = got.point_pair_contact_info(k)
            pair = c.point_pair()
            normal = pair.nhat_BA_W
            yield self.geom[pair.id_A], self.geom[pair.id_B], float(abs(c.contact_force() @ normal)), normal
        for k in range(got.num_hydroelastic_contacts()):
            c = got.hydroelastic_contact_info(k)
            patch = c.contact_surface()
            normal = sum(patch.area(i) * patch.face_normal(i) for i in range(patch.num_faces()))
            length = max(np.linalg.norm(normal), 1e-12)
            push = abs(c.F_Ac_W().translational() @ normal) / length
            yield self.geom[patch.id_M()], self.geom[patch.id_N()], float(push), normal / length

    def contacts(self):
        return [(a, b, load) for a, b, load, _ in self._loads()]
