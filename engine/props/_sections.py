"""Offline helpers to split a triangle surface at exact planes."""
import numpy as np


def slice_plane(triangles, normal, distance):
    """Keep the positive side. Split crossing triangles so neighbouring hulls meet."""
    side = triangles @ normal - distance
    kept = [triangles[(side >= 0).all(1)]]
    for count in (1, 2):
        which = (side >= 0).sum(1) == count
        if not which.any():
            continue
        t, s = triangles[which], side[which]
        # Isolate the vertex on its own side of the cut.
        order = (np.argmax(s >= 0 if count == 1 else s < 0, axis=1)[:, None] + np.arange(3)) % 3
        rows = np.arange(len(t))[:, None]
        a, b, c = t[rows, order].transpose(1, 0, 2)
        x, y, z = s[rows, order].T
        ab = a + (b - a) * (x / (x - y))[:, None]
        ac = a + (c - a) * (x / (x - z))[:, None]
        if count == 1:
            kept.append(np.stack((a, ab, ac), axis=1))
        else:
            kept.extend((np.stack((b, c, ac), axis=1), np.stack((b, ac, ab), axis=1)))
    return np.concatenate(kept)


def span(t, axis, low, high):
    d = np.eye(3)[axis]
    return slice_plane(slice_plane(t, d, low), -d, -high)


def wedge(t, a, b):
    """Sector of a surface of revolution about z."""
    t = slice_plane(t, [-np.sin(a), np.cos(a), 0], 0)
    return slice_plane(t, [np.sin(b), -np.cos(b), 0], 0)


def corners(t):
    return np.unique(t.reshape(-1, 3).round(7), axis=0)
