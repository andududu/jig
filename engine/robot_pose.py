"""Inspect the first frame of a table arm without running or scoring a job.

    python -m engine.robot_pose piper tray pose.png
"""
import argparse

import mujoco
import numpy as np

from .bodies import standing_clear
from .run import BODIES, TASKS, _place, build, clean


def _backdrop(scene):
    if not any(tex.type == mujoco.mjtTexture.mjTEXTURE_SKYBOX for tex in scene.textures):
        scene.add_texture(name="pose_sky", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX,
                          builtin=mujoco.mjtBuiltin.mjBUILTIN_FLAT, rgb1=(0.79, 0.84, 0.89), width=64, height=384)


def pose(body, task, settings=None, picture=False):
    config = clean(dict(body=body, task=task, brain="watch", settings=settings))
    job, m, info = build(config, dress=_backdrop if picture else None)
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    _place(m, d, job.MOVES, np.array([0, config["settings"]["shift"] / 1000, 0]))
    arm = standing_clear(m, d, info, (0.42, 0.0, 0.28))
    return m, d, arm


def overlaps(m, d, arm):
    """Active collision pairs. MuJoCo skips the fixed base against the table, so check its vertices too."""
    for contact in d.contact:
        a, b = contact.geom
        if contact.dist < -1e-6 and (a in arm.robot_geoms or b in arm.robot_geoms):
            names = [m.body(m.geom_bodyid[g]).name if m.geom_bodyid[g] else m.geom(g).name for g in (a, b)]
            yield f"{' against '.join(names)} by {-contact.dist * 1000:.3f} mm"
    for g in arm.robot_geoms:
        if m.body_weldid[m.geom_bodyid[g]] or m.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH:
            continue
        mesh = m.geom_dataid[g]
        start = m.mesh_vertadr[mesh]
        vertices = m.mesh_vert[start:start + m.mesh_vertnum[mesh]]
        low = d.geom_xpos[g, 2] + np.min(np.einsum("ij,j->i", vertices, d.geom_xmat[g, 6:]))
        if low < -1e-6:
            yield f"{m.body(m.geom_bodyid[g]).name} below the tabletop by {-low * 1000:.3f} mm"


def pictures(m, d, path):
    from PIL import Image

    m.vis.headlight.ambient[:], m.vis.headlight.diffuse[:] = 0.47, 0.65
    cam = mujoco.MjvCamera()
    cam.lookat[:], cam.distance = (0.33, 0, 0.28), 1.11
    images = []
    with mujoco.Renderer(m, 440, 520) as renderer:
        for cam.azimuth, cam.elevation in ((90, -5), (180, -10), (132, -38)):
            renderer.update_scene(d, cam)
            images.append(renderer.render().copy())
    Image.fromarray(np.hstack(images)).save(path)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("body", choices=BODIES)
    parser.add_argument("task", choices=TASKS)
    parser.add_argument("picture", nargs="?", help="three views side by side, requires Pillow")
    for key in ("size", "height", "shift"):
        parser.add_argument("--" + key, type=float, help=f"job setting {key}, in mm")
    args = parser.parse_args()
    settings = {k: v for k, v in vars(args).items() if k in ("size", "height", "shift") and v is not None}
    try:
        m, d, arm = pose(args.body, args.task, settings, bool(args.picture))
    except (ValueError, RuntimeError) as error:
        parser.error(str(error))
    row = BODIES[args.body]
    gap = row.get("hand", row).get("opening")
    if gap:
        print(f"Declared jaw gap {(gap[2] if len(gap) > 2 else 0) * 1000:g} to {gap[0] * 1000:g} mm")
    for name in row.get("fingers_open", {}):
        print(f"{name} starts at {d.joint('r_' + name).qpos[0]:g}")
    print(f"Explicit contact exclusions {m.nexclude}")
    print("Grip point (mm)", (arm.tcp() * 1000).round(1), "requested", (arm.ref * 1000).round(1))
    miss = np.linalg.norm(arm.tcp() - arm.ref) * 1000
    if miss > 1:
        print(f"Grip point misses the requested start by {miss:.1f} mm. Check the mounting position and joint limits.")
    print("Hand points along", d.site_xmat[arm.site].reshape(3, 3)[:, 2].round(3))
    print("Arm joints (rad)", arm.q.round(3))
    issues = list(overlaps(m, d, arm))
    if args.picture:
        pictures(m, d, args.picture)
    if issues:
        raise SystemExit("\n".join(issues))
    print("No overlap found in active robot contacts or fixed base meshes.")


if __name__ == "__main__":
    main()
