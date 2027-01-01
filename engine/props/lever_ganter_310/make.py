"""Ganter GN 310 from catalogue dimensions, in mm. Origin at the shoulder."""
from pathlib import Path
import tomllib

import numpy as np
from scipy.spatial import ConvexHull

HERE = Path(__file__).resolve().parent
SPEC = tomllib.loads((HERE / "product.toml").read_text())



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


def lever():
    # Type A. The ball has a flat below its equator, 32.5 mm from its top.
    centre = 125 - 35 / 2
    seat = 125 - 32.5

    def ball(steps):
        angles = np.linspace(np.arcsin((seat - centre) / 17.5), np.pi / 2, steps + 1)
        return ([(0, seat)] + [(17.5 * np.cos(a), centre + 17.5 * np.sin(a))
                               for a in angles[:-1]] + [(0, 125)])

    # Plain M12 envelope. The lead-in chamfer is an estimate.
    steel = turn([(0, -16), (5.25, -16), (6, -15.25), (6, 0),
                  (7, 0), (7, seat), (0, seat)], 64)
    resin = turn(ball(28), 64)
    # The steel continues inside the screwed-on ball. Estimate the hidden
    # attachment as a Ø10 x 15 mm insert, replacing the same volume of resin.
    insert = turn([(0, seat), (5, seat), (5, seat + 15), (0, seat + 15)], 64)
    weights = dict(steel=moments(steel, 7.85) + moments(insert, 7.85),
                   ball=moments(resin, 1.4) - moments(insert, 1.4))
    pieces = [
        ("stud", turn([(5.25, -16), (6, -15.25), (6, 0)], 32)[0]),
        ("shaft", turn([(7, 0), (7, seat)], 32)[0]),
        ("ball", turn(ball(14), 32)[0]),
    ]
    build(dict(steel=steel, ball=resin), weights, pieces)


if __name__ == "__main__":
    lever()
