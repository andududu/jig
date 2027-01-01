"""A lighter copy of a robot's model: the same physics in a smaller process that starts faster.

    python -B -m engine.light franka_fr3_duo/fr3_duo.xml           the model as the engine names it, inside the models folder
    python -B -m engine.light unitree_g1/g1_with_hands.xml 1 75    with the cell in mm and the finest share of a part's length
    python -B -m engine.light unitree_g1/g1_with_hands.xml outlines   also slim the shapes that touch (see below)

Written next to the maker's files, which stay untouched: MODEL_light.xml and a folder light/ with the new shapes.
The engine loads MODEL_light.xml when it is there (bodies._load); ENGINE_SHAPES=maker loads the maker's own file.

What changes and what does not:
- A shape that is only seen (no contact) with more than OVER corners is thinned: corners closer together than the cell
  (1 mm), or than a 75th of the part's length where that is less, become one, placed where it keeps the surface best.
  So a finger keeps finer detail than a trunk, and no surface moves by more than the cell. Where the maker's file says
  how the light falls on each corner, the copy keeps that, so a round part still looks round.
- A shape that touches is left exactly as it is, file and all, so every run comes out the same number for number
  (60 of 60 runs on the Franka FR3 Duo). Where the maker uses one file both for what is seen and for what touches,
  as on the Unitree G1, that leaves little to gain.
- With `outlines` as a last word, a touching shape with more than OVER corners keeps only the corners of its convex
  outline, which is all MuJoCo touches with, and the seen copy is thinned separately. The outline is the same to a
  hundredth of a millimetre but its corners are listed in another order, and that moves small numbers: on the G1, 18 of
  60 runs differed (a peak torque by 0.3 N·m, a slide by 0.1 mm, pressing on itself by 10 N) while all 60 passed
  both ways. So it is not the default.
- Masses, joints, motors, sizes and every other number of the model file are the maker's: the file is copied entry for
  entry and only the mesh entries are rewritten. same() checks this on the compiled models, here and in test_light.
"""
import os, struct, sys
import xml.etree.ElementTree as ET
from pathlib import Path

import numpy as np

OVER, FINE = 2000, 75


def read(path):
    """Corners (n, 3), triangles (m, 3) and, where the file gives them, the way each triangle's corner faces (m, 3, 3),
    from a binary STL or an OBJ file."""
    raw = Path(path).read_bytes()
    if path.suffix.lower() == ".stl":
        n = struct.unpack("<I", raw[80:84])[0]
        assert len(raw) == 84 + 50 * n, f"{path.name} is not a binary STL"
        tri = np.frombuffer(raw, dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count=n, offset=84)["v"]
        v, f = np.unique(tri.reshape(-1, 3), axis=0, return_inverse=True)
        return v.astype(np.float64), f.reshape(-1, 3), None
    v, vn, f, fn = [], [], [], []
    for line in raw.decode("utf-8", "replace").splitlines():
        if line.startswith("v "):
            v.append(line.split()[1:4])
        elif line.startswith("vn "):
            vn.append(line.split()[1:4])
        elif line.startswith("f "):
            ids = [(p.split("/") + ["", ""])[:3] for p in line.split()[1:]]
            for k in range(1, len(ids) - 1):       # a flat face of many corners as a fan
                f.append([int(ids[i][0]) for i in (0, k, k + 1)])
                fn.append([int(ids[i][2] or 0) for i in (0, k, k + 1)])
    v, vn, f, fn = np.array(v, dtype=np.float64), np.array(vn, dtype=np.float64), np.array(f, dtype=np.int64), np.array(fn, dtype=np.int64)
    f = np.where(f < 0, f + len(v), f - 1)
    return v, f, (vn[np.where(fn < 0, fn + len(vn), fn - 1)] if len(vn) and (fn != 0).all() else None)


def write(path, v, f, vn=None, fn=None):
    if path.suffix == ".obj":
        rows = [f"# lighter copy made by engine/light.py"]
        rows += ["v %.7g %.7g %.7g" % tuple(p) for p in v] + ["vn %.4f %.4f %.4f" % tuple(n) for n in vn]
        rows += ["f %d//%d %d//%d %d//%d" % (a[0], b[0], a[1], b[1], a[2], b[2]) for a, b in zip(f + 1, fn + 1)]
        path.write_text("\n".join(rows) + "\n")
        return
    t = v[f]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])
    n /= np.maximum(np.linalg.norm(n, axis=1), 1e-30)[:, None]
    o = np.zeros(len(t), dtype=np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
    o["n"], o["v"] = n, t
    path.write_bytes(b"lighter copy made by engine/light.py".ljust(80, b" ") + struct.pack("<I", len(t)) + o.tobytes())


def thin(v, f, facing, cell):
    """Corners that fall in the same cube of side `cell` and belong to the same side of a wall become one. It is placed
    where the planes of the triangles that met there are best kept (so an edge stays an edge), never further than half a
    cell from the middle of the old corners. The light falls on the new surface as on the old one: each new corner keeps
    the average of the ways the old corners faced, and a sharp edge keeps one for each of its sides.
    Returns corners, triangles, facings and each triangle's three facings."""
    t = v[f]
    n = np.cross(t[:, 1] - t[:, 0], t[:, 2] - t[:, 0])                 # length is twice the area: a big triangle counts more
    area = np.linalg.norm(n, axis=1)
    unit = n / np.maximum(area, 1e-30)[:, None]
    around = np.zeros_like(v)
    for c in range(3):
        np.add.at(around, f[:, c], n)
    way = np.abs(around).argmax(axis=1)                                # two sides of a thin wall face opposite ways and stay apart
    way = way * 2 + (np.take_along_axis(around, way[:, None], axis=1)[:, 0] < 0)
    used = np.unique(f)
    _, where = np.unique(np.column_stack([np.floor(v[used] / cell).astype(np.int64), way[used]]), axis=0, return_inverse=True)
    group = np.full(len(v), -1)
    group[used] = where.reshape(-1)
    k = group.max() + 1
    mean = np.zeros((k, 3))
    np.add.at(mean, group[used], v[used])
    mean /= np.bincount(group[used], minlength=k)[:, None]
    d = np.einsum("ij,ij->i", unit, t[:, 0])
    A, b = np.zeros((k, 3, 3)), np.zeros((k, 3))
    for c in range(3):
        np.add.at(A, group[f[:, c]], area[:, None, None] * unit[:, :, None] * unit[:, None, :])
        np.add.at(b, group[f[:, c]], (area * d)[:, None] * unit)
    w, U = np.linalg.eigh(A)
    inv = np.where(w > 1e-3 * w[:, -1:], 1 / np.maximum(w, 1e-30), 0)      # flat places decide nothing along themselves
    step = np.einsum("kij,kj,klj,kl->ki", U, inv, U, b - np.einsum("kij,kj->ki", A, mean))
    far = np.linalg.norm(step, axis=1)
    pos = mean + step * np.minimum(1, cell / 2 / np.maximum(far, 1e-30))[:, None]
    g = group[f]
    keep = (g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 0] != g[:, 2])
    keep[keep] &= np.isin(np.arange(keep.sum()), np.unique(np.sort(g[keep], axis=1), axis=0, return_index=True)[1])
    if facing is None:                    # the file says nothing about the light: MuJoCo works it out for the copy as it does for the maker's
        return pos, g[keep], None, None
    g, facing, area = g[keep], facing[keep], area[keep]
    _, side = np.unique(np.column_stack([g.reshape(-1), np.round(facing.reshape(-1, 3) * 2).astype(np.int64)]), axis=0, return_inverse=True)
    side = side.reshape(-1)
    normal = np.zeros((side.max() + 1, 3))
    np.add.at(normal, side, facing.reshape(-1, 3) * np.repeat(area, 3)[:, None])
    normal /= np.maximum(np.linalg.norm(normal, axis=1), 1e-30)[:, None]
    return pos, g, normal, side.reshape(-1, 3)


def outline(v):
    """The corners of the convex outline, exactly as they are in the file, and its triangles facing outward."""
    from scipy.spatial import ConvexHull
    hull = ConvexHull(v, qhull_options="Qt")
    ids = np.unique(hull.simplices)
    f = np.searchsorted(ids, hull.simplices)
    p = v[ids]
    out = np.einsum("ij,ij->i", np.cross(p[f[:, 1]] - p[f[:, 0]], p[f[:, 2]] - p[f[:, 0]]), p[f[:, 0]] - p.mean(axis=0)) < 0
    f[out] = f[out][:, ::-1]
    return p, f


def bodies_in_order(body):
    """Bodies as MuJoCo numbers them: each with its own shapes first, then its children."""
    yield body
    for child in body:
        if child.tag == "body":
            yield from bodies_in_order(child)


def make(name, cell=0.001, outlines=False):
    import mujoco
    from .bodies import MODELS
    src = MODELS / name
    out, tree = src.with_name(src.stem + "_light.xml"), ET.parse(src)
    root = tree.getroot()
    assert not root.findall(".//include") and not root.findall(".//frame") and not root.findall(".//replicate"), \
        "this tool reads plain model files: no include, frame or replicate"
    old = mujoco.MjModel.from_xml_path(str(src))
    meshdir = src.parent / (root.find("compiler").get("meshdir") or "")
    geoms = [g for body in bodies_in_order(root.find("worldbody")) for g in body if g.tag == "geom"]
    assert len(geoms) == old.ngeom, f"{len(geoms)} shapes in the file, {old.ngeom} in the model"
    seen, touch = {}, {}
    for i, g in enumerate(geoms):
        if old.geom_type[i] == mujoco.mjtGeom.mjGEOM_MESH:
            mesh = old.mesh(old.geom_dataid[i]).name
            assert g.get("mesh") == mesh, f"shape {i}: the file says {g.get('mesh')}, the model {mesh}"
            (touch if old.geom_contype[i] or old.geom_conaffinity[i] else seen).setdefault(mesh, []).append(g)
    light = src.parent / "light"
    light.mkdir(exist_ok=True)
    for stale in [*light.glob("*_seen.obj"), *light.glob("*_seen.stl"), *light.glob("*_touch.stl")]:
        stale.unlink()                    # an earlier copy made with other settings
    asset, rows = root.find("asset"), []
    for entry in list(asset):
        if entry.tag != "mesh":
            continue
        file = Path(entry.get("file"))
        mesh, corners = entry.get("name") or file.stem, int(old.mesh(entry.get("name") or file.stem).vertnum[0])
        if corners <= OVER or file.suffix.lower() not in (".stl", ".obj"):
            continue
        scale = [float(x) for x in (entry.get("scale") or "1 1 1").split()]
        if mesh in seen and not (scale[0] == scale[1] == scale[2] > 0):
            continue                      # a mirrored or stretched shape is left as the maker made it
        if mesh in touch and not outlines:
            continue                      # what touches stays the maker's file, and what is seen with it
        v, f, facing = read(meshdir / file)
        both = mesh in seen and mesh in touch
        if mesh in touch:
            p, t = outline(v)
            write(light / (mesh + "_touch.stl"), p, t)
            entry.set("file", os.path.relpath(light / (mesh + "_touch.stl"), meshdir))
            entry.set("name", mesh)
            rows.append((mesh, "touches", corners, len(p)))
        if mesh in seen:
            p, t, n, tn = thin(v * scale[0], f, facing, min(cell, np.ptp(v[np.unique(f)] * scale[0], axis=0).max() / FINE))
            target = entry
            if both:                      # the same file was seen and touched: the seen copy becomes a shape of its own
                target = ET.Element("mesh", {k: x for k, x in entry.attrib.items() if k not in ("name", "inertia")})
                asset.insert(list(asset).index(entry) + 1, target)
                for g in seen[mesh]:
                    g.set("mesh", mesh + "_seen")
            new = light / (mesh + ("_seen.stl" if n is None else "_seen.obj"))
            write(new, p / scale[0], t, n, tn)
            target.set("file", os.path.relpath(new, meshdir))
            target.set("name", mesh + "_seen" if both else mesh)
            rows.append((mesh, "seen", corners, len(p)))
    root.insert(0, ET.Comment(f" A lighter copy of {src.name}, made by engine/light.py with a {cell * 1000:g} mm cell. Shapes that are only "
                              "seen are thinned; shapes that touch " + ("keep exactly the corners of the outline they touch with. " if outlines
                                                                        else "are the maker's files. ") +
                              "Every other entry is the maker's. Do not edit: make it again from the maker's file. "))
    tree.write(out, encoding="unicode")
    (light / "SOURCE").write_text(f"Made from the files in {meshdir.name}/ of this folder by engine/light.py of the engine, "
                                  f"cell {cell * 1000:g} mm. The licence of this folder applies to them.\n")
    new = mujoco.MjModel.from_xml_path(str(out))
    same(old, new)
    for mesh, kind, a, b in rows:
        print(f"  {mesh:34s} {kind:8s} {a:8,d} -> {b:7,d} corners")
    print(f"{name}: corners {old.nmeshvert:,} -> {new.nmeshvert:,}, triangles {old.nmeshface:,} -> {new.nmeshface:,}, "
          f"model {old.nbuffer / 1e6:.0f} -> {new.nbuffer / 1e6:.0f} MB. Written: {out}")


def same(old, new):
    """Everything the physics reads is the same in both models, the touching outlines to a hundredth of a millimetre."""
    import mujoco
    for field in ("nbody", "njnt", "ngeom", "nu", "nq", "nv", "nsite", "ntendon", "neq"):
        assert getattr(old, field) == getattr(new, field), field
    for field in ("body_mass", "body_inertia", "body_ipos", "body_iquat", "body_pos", "body_quat", "jnt_range", "jnt_axis", "jnt_pos",
                  "dof_armature", "dof_damping", "dof_frictionloss", "actuator_gainprm", "actuator_biasprm", "actuator_forcerange",
                  "actuator_ctrlrange", "geom_type", "geom_contype", "geom_conaffinity", "geom_friction", "geom_solref",
                  "geom_solimp", "geom_margin", "geom_priority", "geom_condim", "site_pos", "site_quat", "qpos0"):
        assert np.array_equal(getattr(old, field), getattr(new, field)), f"{field} differs"
    a, b = mujoco.MjData(old), mujoco.MjData(new)
    mujoco.mj_forward(old, a), mujoco.mj_forward(new, b)
    for g in range(old.ngeom):
        if not (old.geom_contype[g] or old.geom_conaffinity[g]):
            continue
        assert np.allclose(old.geom_size[g], new.geom_size[g], atol=1e-5) or old.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH, f"shape {g}: size"
        if old.geom_type[g] != mujoco.mjtGeom.mjGEOM_MESH:
            assert np.allclose(a.geom_xpos[g], b.geom_xpos[g], atol=1e-9), f"shape {g}: place"
            continue
        clouds = []
        for m, d in ((old, a), (new, b)):       # the outline's corners in the world, from each model's own mesh frame
            i = m.geom_dataid[g]
            v = m.mesh_vert[m.mesh_vertadr[i]:m.mesh_vertadr[i] + m.mesh_vertnum[i]][hull_corners(m, i)]
            clouds.append(v @ d.geom_xmat[g].reshape(3, 3).T + d.geom_xpos[g])
        gap = max(outside(clouds[0], clouds[1]), outside(clouds[1], clouds[0]))
        assert gap < 1e-5, f"shape {g}: the outline moved {gap * 1000:.3f} mm"


def outside(points, cloud):
    """How far the furthest of `points` lies outside the convex outline of `cloud`, in metres."""
    from scipy.spatial import ConvexHull
    eq = ConvexHull(cloud.astype(np.float64)).equations
    return float((points @ eq[:, :3].T + eq[:, 3]).max())


def hull_corners(m, i):
    """Which corners of mesh i make its convex outline (all of them if the model keeps no outline for it)."""
    at = m.mesh_graphadr[i]
    if at < 0:
        return np.arange(m.mesh_vertnum[i])
    n = m.mesh_graph[at]
    return m.mesh_graph[at + 2 + n:at + 2 + 2 * n]


if __name__ == "__main__":
    words = [w for w in sys.argv[2:] if w != "outlines"]
    if len(words) > 1:
        FINE = float(words[1])
    make(sys.argv[1], float(words[0]) / 1000 if words else 0.001, "outlines" in sys.argv)
