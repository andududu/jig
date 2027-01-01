"""Build GN 726.1 from the catalogue dimensions in mm. No vendor CAD needed."""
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


def turn(profile, n=96):
    """Close a radial section around +Z. Radii may vary by azimuth."""
    angle = np.arange(n) * (2 * np.pi / n)
    vertices = []
    rings = []
    for radius, z in profile:
        if np.all(np.asarray(radius) == 0):
            rings.append(np.full(n, len(vertices)))
            vertices.append((0, 0, z))
        else:
            rings.append(np.arange(n) + len(vertices))
            vertices.extend(zip(radius * np.cos(angle), radius * np.sin(angle), np.full(n, z)))
    faces = []
    for a, b in zip(rings, rings[1:] + rings[:1]):
        for j in range(n):
            k = (j + 1) % n
            if a[j] != a[k]:
                faces.append([a[j], a[k], b[k]])
            if b[j] != b[k]:
                faces.append([a[j], b[k], b[j]])
    return np.array(vertices, dtype=float), np.array(faces)


def knob():
    # d1 42, d7 40, d2 10, d4 32, d5 30. Section heights h4, h2, h3, h1.
    # Flute depth, pitch, chamfers and cover construction are estimates.
    n = 144
    radius = 21 - .65 * (np.arange(n) % 2)
    radius[68:77] = 21  # smooth seat at the screw
    metal = turn([(5, 0), (20, 0), (20, 11), (radius, 12), (radius, 32.5),
                  (19.5, 34), (15, 34), (15, 32), (16, 32), (16, 28), (5, 28)], n)
    cover = turn([(0, 32), (15, 32), (15, 34), (0, 34)], n)
    # The M5 screw replaces aluminium in the radial hole. Use a plain shank
    # for balance and just its flush end for the visible finish, opposite zero.
    v, f = turn([(0, 5), (2.5, 5), (2.5, 21), (0, 21)], 32)
    screw = np.column_stack((-v[:, 2], v[:, 1], v[:, 0] + 16)), f
    v, f = turn([(0, 20.8), (2.48, 20.8), (2.48, 21.03), (0, 21.03)], 32)
    face = np.column_stack((-v[:, 2], v[:, 1], v[:, 0] + 16)), f
    # White finish only. The arrow points down the skirt towards the panel.
    arrow = convex([[x, y, z] for x in (19.84, 20.04)
                    for y, z in ((0, 1), (-2.1, 9.5), (2.1, 9.5))])
    visible = dict(body=metal, cover=cover, screw=face, arrow=arrow)
    weights = dict(body=moments(metal, 2.70) - moments(screw, 2.70),
                   cover=moments(cover, 1.1), screw=moments(screw, 7.9))

    # Tangent bore with room for the Ø10 shaft. A separate top keeps the
    # centre closed. Each sector is convex, bridging the narrow flutes.
    pieces = []
    half = np.pi / 8
    for j in range(8):
        a = np.linspace(-half, half, 13) + j * 2 * half
        inner = 5 / np.cos(half)
        v = [[inner * np.cos(t), inner * np.sin(t), z] for t in a[[0, -1]] for z in (0, 32)]
        for r, z in ((19.55, 0), (20.65, 12), (20.65, 32)):
            v.extend([r * np.cos(t), r * np.sin(t), z] for t in a)
        pieces.append(("grip", np.array(v)))
    top = turn([(0, 32), (20.65, 32), (20.65, 32.5), (19.5, 34), (0, 34)])
    pieces.append(("grip", top[0]))
    build(visible, weights, pieces)


if __name__ == "__main__":
    knob()
