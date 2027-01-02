"""GP GN15A built from the maker’s drawing. Dimensions in mm, positive end +X."""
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


def along_x(profile):
    v, f = turn(profile, 96)
    return v[:, [2, 0, 1]], f


def battery():
    lo, seam, radius = np.array(SPEC["use"]["sleeve"]) * 1000
    start, hi, r = np.array(SPEC["use"]["button"]) * 1000
    assert start == seam and 1 <= hi - seam and 2 * r <= 5.5
    assert 49.5 <= hi - lo <= 50.5 and 13.7 <= 2 * radius <= 14.5
    bottom = lo + .15
    profile = [(0, bottom)]
    # A half-millimetre roll on both ends of the foil jacket.
    for x, angles in [(bottom + .5, (-90, 0)), (seam - .5, (0, 90))]:
        for a in np.deg2rad(np.linspace(*angles, 6)):
            profile.append((radius - .5 + .5 * np.cos(a), x + .5 * np.sin(a)))
    profile.append((0, seam))
    sleeve = along_x(profile)
    button = along_x([(0, seam), (r, seam), (r, hi), (0, hi)])
    cavity = along_x([(0, seam), (r - .2, seam), (r - .2, hi - .2), (0, hi - .2)])
    negative = along_x([(0, lo), (3.5, lo), (3.5, bottom), (0, bottom)])
    plus = moments(button, 7.85) - moments(cavity, 7.85)
    minus = moments(negative, 7.85)
    body = moments(sleeve, 1)
    body *= (SPEC["mass_g"] * 1e-3 - plus[0] - minus[0]) / body[0]
    build(dict(sleeve=sleeve, button=button, negative=negative),
          dict(sleeve=body, button=plus, negative=minus), [])


if __name__ == "__main__":
    battery()
