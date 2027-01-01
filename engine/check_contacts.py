"""Compare simulated sliding friction for Panda scenes and let the drawer coast.

    python -m engine.check_contacts
    python -m engine.check_contacts --runs     also time the five Panda jobs in Drake
"""
from collections import defaultdict
from itertools import combinations
import sys

import mujoco
from pydrake.multibody.plant import CalcContactFrictionFromSurfaceProperties

from .bodies import Arm
from .run import TASKS, build, clean, run
from .sims import make


def scene(task):
    return build(clean(dict(body="panda", brain="watch", task=task)))


def pairs(task):
    """Candidate contacts, grouped by part. A pair need not meet during a successful run."""
    _, m, _ = scene(task)
    # Only inspect materials and collision filters. Drake cannot build the
    # switch's negative spring, which plays no part in either.
    m.jnt_stiffness[m.jnt_stiffness < 0] = 0
    sim = make("drake", m, mujoco.MjData(m))
    inspector = sim.plant.get_geometry_query_input_port().Eval(sim.ctx).inspector()
    surfaces = defaultdict(list)
    for gid, g in sim.geom.items():
        surfaces[g].append(gid)

    def material(gid):
        return inspector.GetProximityProperties(gid).GetProperty("material", "coulomb_friction")

    parts = {}
    for g in range(m.ngeom):
        if not (m.geom_contype[g] or m.geom_conaffinity[g]):
            continue
        b = m.geom_bodyid[g]
        name = m.body(b).name
        if name.startswith("r_"):
            if "finger" not in name:
                continue
            name = "finger"
        elif not b:
            name = "table"
        else:
            name = ("fixed " if m.body_mocapid[b] >= 0 else "") + name
        parts[g] = name
    rows = set()
    for g, h in combinations(parts, 2):
        a, b = sorted(map(int, m.geom_bodyid[[g, h]]))
        if m.body_weldid[a] == m.body_weldid[b] or (a << 16 | b) in m.exclude_signature:
            continue
        if a and m.body_parentid[b] == a:
            continue
        if not (m.geom_contype[g] & m.geom_conaffinity[h] or m.geom_contype[h] & m.geom_conaffinity[g]):
            continue
        first = max((g, h), key=lambda i: (m.geom_priority[i], m.geom_friction[i, 0]))
        active = [(x, y) for x in surfaces[g] for y in surfaces[h] if not inspector.CollisionFiltered(x, y)]
        if len(active) != 1:
            raise ValueError(f"{parts[g]} and {parts[h]} have {len(active)} Drake collision pairs, expected one")
        x, y = active[0]
        mu = CalcContactFrictionFromSurfaceProperties(material(x), material(y)).dynamic_friction()
        rows.add((*sorted((parts[g], parts[h])), m.geom_friction[first, 0], mu))
    return sorted(rows)


def coast(kind):
    """Start the partly open drawer at 150 mm/s with the hand clear. Measure travel in 250 ms."""
    _, m, info = scene("drawer")
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    Arm(m, d, info, (0.42, 0, 0.28))
    slide = d.joint("slider")
    slide.qpos[0], slide.qvel[0] = 0.03, 0.15
    sim = make(kind, m, d)
    for _ in range(round(0.25 / m.opt.timestep)):
        sim.step()
    return (slide.qpos[0] - 0.03) * 1000


if __name__ == "__main__":
    failed = False
    print("Possible contacts at default settings. * marks different sliding coefficients.")
    print("The switch spring is omitted for this material check. No switch motion is simulated.")
    print(f"{'Job':12}{'Part':18}{'Other part':18}{'MuJoCo':>10}{'Drake':>10}")
    for task in TASKS:
        for a, b, mj, dr in pairs(task):
            different = abs(mj - dr) > 1e-9
            failed |= different
            print(f"{task:12}{a:18}{b:18}{mj:10.4f}{dr:10.4f}" + (" *" if different else ""))
    for kind in ("mujoco", "drake"):
        print(f"{kind} drawer coasting from 150 mm/s for 250 ms moved {coast(kind):.3f} mm", flush=True)
    if "--runs" in sys.argv:
        for task in ("tray", "stack", "button", "drawer", "peg"):
            result = run(dict(body="panda", brain="watch", task=task, sim="drake"), record=False)
            failed |= not result["passed"]
            print(task, result["compute"], "s", "pass" if result["passed"] else "fail",
                  {c["key"]: c["got"] for c in result["checks"]}, flush=True)
    sys.exit(int(failed))
