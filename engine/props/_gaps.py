"""Sample both surfaces in mm. Ignore only the shared faces between touching hulls."""
import numpy as np
from scipy.spatial import ConvexHull, cKDTree


def sample(triangles, spacing):
    # Bisect the longest edges. Short skinny triangles along the handle need
    # far fewer samples this way than with a uniform barycentric grid.
    pts = []
    t = np.asarray(triangles, dtype=float)
    while len(t):
        lengths = ((t - np.roll(t, -1, axis=1)) ** 2).sum(axis=2)
        short = lengths.max(1) <= spacing**2
        pts.append(t[short].mean(1))
        if short.all():
            break
        longest = lengths[~short].argmax(1)
        a, b, c = t[~short][np.arange(len(longest))[:, None],
                           (longest[:, None] + np.arange(3)) % 3].transpose(1, 0, 2)
        mid = (a + b) / 2
        t = np.concatenate((np.stack((a, mid, c), 1), np.stack((mid, b, c), 1)))
    return np.vstack(pts)


def outside(hulls, i, points):
    # A shared internal cut through a handle is not a place a finger can touch.
    mask = np.ones(len(points), dtype=bool)
    for j, (low, high, eq) in enumerate(hulls):
        if i == j:
            continue
        near = np.flatnonzero(mask & (points >= low).all(1) & (points <= high).all(1))
        for start in range(0, len(near), 1024):
            indices = near[start:start+1024]
            mask[indices] = (points[indices] @ eq[:, :3].T + eq[:, 3]).max(1) > 0.0001
    return points[mask]


def distances(a, part, region, spacing=0.35):
    """Sample the exposed contact surface and compare it both ways to the
    original scan and the display mesh. All internal distances are in mm.
    region(p, margin) expands the search to include neighbours just outside
    the area of interest. Test points themselves use zero margin.
    """
    def samples(triangles):
        t = triangles[region(triangles, 10).any(axis=1)]
        if not len(t):
            return np.empty((0, 3))
        x = sample(t, spacing)
        return x[region(x, 2)]

    def compare(points, lookup):
        p = points[region(points, 0)]
        d = lookup.query(p)[0]
        return float(d.max()), p[d.argmax()].round(3).tolist()

    pieces = [a[f"touch_{i}"].astype(float) * 1000 for i in range(len(a["touch_names"]))]
    hulls = [ConvexHull(p) for p in pieces]
    bounds = [(p.min(0) - 0.0001, p.max(0) + 0.0001, h.equations)
              for p, h in zip(pieces, hulls)]
    touch = []
    for i, (p, h) in enumerate(zip(pieces, hulls)):
        x = outside(bounds, i, samples(p[h.simplices]))
        touch.append(x)
    joint = np.vstack(touch)
    neighbour = cKDTree(joint)
    for key in ("scan", part):
        if key not in ("scan", "mug", "plate"):
            faces = np.concatenate([a[name + "_v"][a[name + "_f"]] for name in ("handle", "head")])
        else:
            faces = a[key + "_v"][a[key + "_f"]]
        x = samples(faces.astype(float) * 1000)
        lookup = cKDTree(x)
        yield key + " to contact", compare(x, neighbour)
        for i, p in enumerate(touch):
            if region(p, 0).any():
                yield f"contact {i} to {key}", compare(p, lookup)
