"""MPD BCAAPC from the maker’s revision L drawing. Dimensions in mm."""
from pathlib import Path
import sys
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
    scale = 1.0  # No published weight. Keep the absolute material estimate.
    values = {k: properties(x * scale) for k, x in weights.items()}
    values["whole"] = properties(sum(weights.values()) * scale)
    for name, record in values.items():
        print(name)
        for field, value in record.items():
            print(field, "=", np.where(abs(value) < 1e-20, 0, value).tolist())
    if "--print" in sys.argv:
        return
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


def join(meshes):
    offsets = np.cumsum([0] + [len(v) for v, _ in meshes[:-1]])
    return np.vstack([v for v, _ in meshes]), np.vstack([f + k for k, (_, f) in zip(offsets, meshes)])


def floor():
    # Outer plate and through holes. The two small holes are revision L.
    # The other pair's centres are dimensioned, their diameter is estimated.
    from scipy.spatial import Delaunay

    xy = np.array([[-29.85, -8.2], [29.85, -8.2], [29.85, 8.2], [-29.85, 8.2]])
    holes = [(-22.25, 5.1, 1.15), (22.25, -5.1, 1.15),
             (-14.5, 4, .89), (14.5, -4, .89)]
    a = np.arange(24) * (-2 * np.pi / 24)
    rings = [np.arange(4)]
    for x, y, r in holes:
        rings.append(len(xy) + np.arange(len(a)))
        xy = np.vstack([xy, np.c_[x + r * np.cos(a), y + r * np.sin(a)]])
    n = len(xy)
    f = Delaunay(xy).simplices
    for ring in rings[1:]:
        f = f[~np.isin(f, ring).all(axis=1)]
    walls = []
    for ring in rings:
        for i, j in zip(ring, np.roll(ring, -1)):
            walls += [[i, j, j + n], [i, j + n, i + n]]
    v = np.vstack([np.c_[xy, np.full(n, z)] for z in (0, 1.2)])
    return v, np.vstack([f[:, ::-1], f + n, walls])


def spring(tip_x=-15.0):
    """Return the three turns and the pieces that meet the cell, in mm. tip_x is the contact plane.

    Recompute the pitch for a particular position, keeping the base attached.
    The reference shapes cover the empty and seated examples only. Neither
    defines a physical travel limit or a force law.
    """
    assert -23.400001 <= tip_x <= -14.999999
    tube = .35
    start = -26.75
    theta = np.linspace(0, 6 * np.pi, 181)
    t = theta / (6 * np.pi)
    radius = 4.35 - 1.35 * t
    pitch = tip_x - tube - start
    path = np.c_[start + pitch * t, radius * np.cos(theta), 8.45 + radius * np.sin(theta)]
    # In the wire cross-section, one axis points radially outwards.
    radial = np.c_[np.zeros_like(t), np.cos(theta), np.sin(theta)]
    tangent = np.gradient(path, axis=0)
    tangent /= np.linalg.norm(tangent, axis=1, keepdims=True)
    across = np.cross(tangent, radial)
    across /= np.linalg.norm(across, axis=1, keepdims=True)
    up = np.cross(across, tangent)
    phi = np.arange(10) * (2 * np.pi / 10)
    rings = path[:, None, :] + tube * (np.cos(phi)[:, None] * up[:, None, :]
                                      + np.sin(phi)[:, None] * across[:, None, :])
    # Register the wire end against the specified contact plane.
    rings[-1, :, 0] += tip_x - rings[-1, :, 0].max()
    def tube_of(first, last):
        """Rings first to last as a closed tube."""
        some, faces = rings[first:last + 1], []
        for i in range(len(some) - 1):
            for j in range(10):
                k = (j + 1) % 10
                a, b = i * 10 + j, i * 10 + k
                faces += [[a, b, b + 10], [a, b + 10, a + 10]]
        end = len(some) * 10 - 10
        for j in range(1, 9):
            faces += [[0, j + 1, j], [end, end + j, end + j + 1]]
        return some.reshape(-1, 3), np.array(faces)

    turns = [tube_of(60 * k, 60 * k + 60) for k in range(3)]
    # Short radial leg attaches the first turn to the rear rivet.
    a = np.arange(12) * np.pi / 6
    leg = convex([[start + tube * np.cos(z), y, 8.45 + tube * np.sin(z)]
                  for z in a for y in (1.8, 4.35)])
    turns[0] = join([turns[0], leg])
    # Only the front of the last turn meets the cell. Pressed in, it stays clear of the rivet behind it.
    return turns, [np.vstack([rings[i], rings[i + 10]]) for i in range(130, 180, 10)]


def holder():
    pieces = []
    tray = [floor()]
    rivets, pins = [], []

    def add(name, xyz, group):
        v, f = convex(xyz)
        group.append((v, f))
        pieces.append((name, v))

    # Keep the two larger drill holes clear with square openings. Bridge
    # the two smaller holes, whose radius is below the contact tolerance.
    def plate(left, right, low=-8.2, high=8.2):
        pieces.append(("floor", np.array([[x, y, z] for x in (left, right)
                                         for y in (low, high) for z in (0, 1.2)])))

    plate(-29.85, -23.40)
    plate(-21.10, 21.10)
    plate(23.40, 29.85)
    for x, y in ((-22.25, 5.1), (22.25, -5.1)):
        plate(x - 1.15, x + 1.15, -8.2, y - 1.15)
        plate(x - 1.15, x + 1.15, y + 1.15, 8.2)
    for side in (-1, 1):
        profile = [(-8.2, 1.2), (8.2, 1.2), (8.2, 9), (7.4, 11.6), (6, 12.8),
                   (4, 13.25), (-4, 13.25), (-6, 12.8), (-7.4, 11.6), (-8.2, 9)]
        add("wall", [[side * x, y, z] for x in (28.25, 29.85) for y, z in profile], tray)
        add("wall", [[x, side * y, z] for x in (-28.25, 28.25)
                     for y in (7.5, 8.2) for z in (1.2, 5)], tray)
        add("clip", [[x, side * y, z] for y in (7.5, 8.2)
                     for x, z in [(-8.2, 5), (8.2, 5), (8.2, 9.7), (7.3, 10.6),
                                  (-7.3, 10.6), (-8.2, 9.7)]], tray)
        for end in (-1, 1):
            add("clip", [[end * x, side * y, z] for y in (7.5, 8.2)
                         for x, z in [(25, 5), (28.25, 5), (28.25, 9)]], tray)
        angle = np.arange(40) * np.pi / 20
        add("rivet", [[side * x, 2.6 * np.cos(a), 8.45 + 2.6 * np.sin(a)]
                      for x in (27.1, 28.25) for a in angle], rivets)
        add("pin", [[side * x, y, z] for x in (27.5, 28.0) for y in (-.45, .45)
                    for z in (-10.85, 5.86)], pins)

    turns, front = spring()
    pieces.extend(("front", p) for p in front)
    wires = {f"turn_{k + 1}": t for k, t in enumerate(turns)}
    visual = dict(tray=join(tray), **wires, rivets=join(rivets), pins=join(pins))
    density = dict(tray=.90, **dict.fromkeys(wires, 7.85), rivets=8.5, pins=8.8)
    weights = {k: moments(v, density[k]) for k, v in visual.items()}
    # Subtract the two pin slots where they pass through the plate.
    for side in (-1, 1):
        slot = convex([[side * x, y, z] for x in (27.5, 28.0) for y in (-.45, .45)
                       for z in (0, 1.2)])
        weights["tray"] -= moments(slot, .90)
    assert np.allclose(np.ptp(visual["tray"][0], axis=0), [59.7, 16.4, 13.25])
    assert np.isclose(spring(-23.4)[0][2][0][:, 0].max(), 27.1 - 50.5)
    assert all(x[0] > 0 for x in weights.values())
    build(visual, weights, pieces)


if __name__ == "__main__":
    holder()
