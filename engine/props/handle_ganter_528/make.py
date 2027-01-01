"""Ganter GN 528, 94 mm between mounting centres. Catalogue dimensions in mm."""
from pathlib import Path
import tomllib

import numpy as np
from scipy.spatial import ConvexHull

HERE = Path(__file__).resolve().parent
SPEC = tomllib.loads((HERE / "product.toml").read_text())


def convex(points):
    hull = ConvexHull(points)
    faces = hull.simplices.copy()
    a, b, c = hull.points[faces].transpose(1, 0, 2)
    flip = (np.cross(b - a, c - a) * hull.equations[:, :3]).sum(axis=1) < 0
    faces[flip] = faces[flip, ::-1]
    indices, inverse = np.unique(faces.ravel(), return_inverse=True)
    return hull.points[indices], inverse.reshape(-1, 3)


def moments(mesh, density):
    """Integrate oriented tetrahedra. Input mm and g/cm³. Output kg, kg m and kg m²."""
    v, f = mesh
    tri = v[f] * 1e-3
    mass = np.linalg.det(tri) * (density * 1000 / 6)
    total = tri.sum(axis=1)
    second = (np.einsum("i,ij,ik->jk", mass, total, total)
              + np.einsum("i,ipj,ipk->jk", mass, tri, tri)) / 20
    return np.r_[mass.sum(), mass @ total / 4, second.ravel()]


def properties(values):
    mass = values[0]
    centre = values[1:4] / mass
    second = values[4:].reshape(3, 3) - mass * np.outer(centre, centre)
    tensor = second.trace() * np.eye(3) - second
    assert np.linalg.eigvalsh(tensor).min() > 0
    return dict(mass=mass, com=centre, inertia=tensor[np.triu_indices(3)][[0, 3, 5, 1, 2, 4]])


def build(visual, weights, touch):
    scale = SPEC["mass_g"] * 1e-3 / sum(weights.values())[0]
    values = {k: properties(x * scale) for k, x in weights.items()}
    values["whole"] = properties(sum(weights.values()) * scale)
    for name, record in values.items():
        print(name)
        for field, value in record.items():
            print(field, "=", np.where(abs(value) < 1e-20, 0, value).tolist())
    for record in [*SPEC["part"], dict(SPEC["whole"], name="whole", mass=SPEC["mass_g"] / 1000)]:
        if record["mass"] == 0:
            assert record["name"] not in weights
            continue
        for k, x in values[record["name"]].items():
            np.testing.assert_allclose(record[k], x, atol=1e-16, rtol=1e-7)
    out = {}
    for k, (vertices, faces) in visual.items():
        out[k + "_v"] = (vertices * .001).astype("f4")
        out[k + "_f"] = faces.astype("i4")
    out["touch_names"] = np.array([k for k, _ in touch], dtype="U24")
    volumes = []
    for i, (_, v) in enumerate(touch):
        hull = ConvexHull(v * .001)
        out[f"touch_{i}"] = hull.points[hull.vertices]
        volumes.append(hull.volume)
    out["touch_volumes"] = np.array(volumes)
    np.savez_compressed(HERE / "shape.npz", **out)


def foot():
    # Work in the mounting plane around the screw centre on the right foot.
    # Outer rectangle with small clipped corners, identical for both layers.
    corners = np.array([[-10, -9.5], [-9, -10.5], [6.5, -10.5], [7.5, -9.5],
                        [7.5, 9.5], [6.5, 10.5], [-9, 10.5], [-10, 9.5]])
    angle = np.arctan2(corners[:, 1], corners[:, 0])
    # Add rays through every sector boundary to split the perimeter exactly.
    angles = np.unique(np.round(np.r_[angle % (2 * np.pi), np.arange(120) * np.pi / 60], 13))
    rays = np.c_[np.cos(angles), np.sin(angles)]
    hull = ConvexHull(corners)
    inverse_radius = hull.equations[:, :2] / -hull.equations[:, 2:]
    outer = rays / (rays @ inverse_radius.T).max(axis=1, keepdims=True)

    # The published h2 and t put the shoulder at 6 and the top at 13.
    rings = [(3.25 * rays, 0), (outer, 0), (outer, 13), (5.25 * rays, 13),
             (5.25 * rays, 6), (3.25 * rays, 6)]
    n = len(angles)
    vertices = np.vstack([np.c_[xy, np.full(n, h)] for xy, h in rings])
    faces = []
    for i in range(len(rings)):
        a = i * n
        b = (i + 1) % len(rings) * n
        for j in range(n):
            k = (j + 1) % n
            faces.extend([[a + j, a + k, b + k], [a + j, b + k, b + j]])

    # Circumscribed polygons keep the whole nominal bore clear. Use the
    # fewest sides per layer for which the corners miss the circle by <1 mm.
    parts = []
    for r, sides, bottom, top in [(3.25, 5, 0, 6), (5.25, 6, 6, 13)]:
        half = np.pi / sides
        assert r * (1 / np.cos(half) - 1) < 1
        for i in range(sides):
            mid = i * 2 * half + np.pi
            a = np.array([mid - half, mid + half])
            inside = np.c_[np.cos(a), np.sin(a)] * r / np.cos(half)
            visible = np.cos(angles - mid) >= np.cos(half) - 1e-9
            xy = np.vstack((inside, outer[visible]))
            parts.append(np.vstack([np.c_[xy, np.full(len(xy), z)] for z in (bottom, top)]))
    return (vertices + [47, 0, 0], np.array(faces)), [p + [47, 0, 0] for p in parts]


def handle():
    # In construction coordinates u runs along the grip, v across it, w out
    # from the drawer. Rotate into the drawer job's axes without mirroring.
    def frame(p, side):
        return np.c_[-p[:, 2], side * p[:, 0], -side * p[:, 1]]

    meshes, pieces = [], []

    def solid(name, vertices, side=1):
        mesh = convex(frame(np.array(vertices), side))
        meshes.append(mesh)
        pieces.append((name, mesh[0]))

    grip = []
    for i in range(4):
        for a in np.linspace(0, np.pi / 2, 6) + i * np.pi / 2:
            v = (9 if i in (0, 3) else -9) + 1.5 * np.cos(a)
            w = 35 + (1.5 if i < 2 else -1.5) + 1.5 * np.sin(a)
            grip.extend([[u, v, w] for u in (-37, 37)])
    solid("grip", grip)
    (v, f), feet = foot()
    for side in (-1, 1):
        meshes.append((frame(v, side), f))
        pieces.extend(("foot", frame(p, side)) for p in feet)
        # Leave a clear path above each screw head. The ribs stand on
        # either side of that path. Their exact profiles are estimates.
        solid("web", [[u, z, w] for u, w in [(37, 13), (41, 13), (41, 36),
                      (40, 37.5), (39, 38), (37, 38)] for z in (-10.5, 10.5)], side)
        for sign in (-1, 1):
            solid("rib", [[u, sign * z, w] for u, w in [(41, 13), (53.5, 13), (41, 36)]
                          for z in (8, 10.5)], side)
    vertices = np.vstack([p for p, _ in meshes])
    offsets = np.cumsum([0] + [len(p) for p, _ in meshes[:-1]])
    faces = np.vstack([f + off for (_, f), off in zip(meshes, offsets)])
    assert np.allclose(np.ptp(vertices, axis=0), [38, 109, 21])
    assert all(moments(mesh, 1)[0] > 0 for mesh in meshes)
    model = (vertices, faces)
    build(dict(handle=model), dict(handle=moments(model, 1)), pieces)


if __name__ == "__main__":
    handle()
