"""Offline tools to read and thin YCB google_16k scans. No texture or material files needed."""
from pathlib import Path

import numpy as np
from scipy.spatial import ConvexHull


def read(path):
    vertices, faces = [], []
    for line in Path(path).read_text().splitlines():
        if line.startswith("v "):
            vertices.append([float(x) for x in line.split()[1:]])
        elif line.startswith("f "):
            faces.append([int(x.split("/")[0]) - 1 for x in line.split()[1:]])
    return np.array(vertices), np.array(faces)


def thin(v, f, target=5000):
    """Collapse edges in order of squared distance to the surrounding face planes.
    Keep one original endpoint, never join nearby sheets across a gap.
    """
    a, b, c = v[f].transpose(1, 0, 2)
    normal = np.cross(b - a, c - a)
    normal /= np.maximum(np.linalg.norm(normal, axis=1, keepdims=True), 1e-20)
    planes = np.column_stack((normal, -(a * normal).sum(1)))
    error = np.zeros((len(v), 4, 4))
    for corner in f.T:
        np.add.at(error, corner, planes[:, :, None] * planes[:, None, :])
    homogeneous = np.column_stack((v, np.ones(len(v))))
    while len(f) > target:
        edges = np.concatenate([f[:, [i, (i+1) % 3]] for i in range(3)])
        src, dst = edges.T
        x = homogeneous[dst]
        cost = np.einsum("ij,ijk,ik->i", x, error[src] + error[dst], x)
        neighbours = [set() for _ in v]
        for i, j in edges.tolist():
            neighbours[i].add(j)
            neighbours[j].add(i)
        keep, busy = np.arange(len(v)), set()
        left = (len(f) - target + 1) // 2
        for k in np.argsort(cost):
            i, j = edges[k]
            if i in busy or j in busy or len(neighbours[i] & neighbours[j]) != 2:
                continue
            keep[i] = j
            error[j] += error[i]
            busy.update(neighbours[i] | neighbours[j])
            left -= 1
            if not left:
                break
        if not busy:
            raise ValueError("No mesh edges left to collapse")
        f = keep[f]
        f = f[(f != np.roll(f, 1, axis=1)).all(axis=1)]
    used, index = np.unique(f.ravel(), return_inverse=True)
    return v[used].astype(np.float32), index.reshape(-1, 3).astype(np.int32)


def save(folder, seen, pieces):
    """Use the same convex hull for collision and for distributing mass by volume."""
    data = dict(seen)
    volumes, kinds = [], []
    for i, (name, points) in enumerate(pieces):
        hull = ConvexHull(points)
        data[f"touch_{i}"] = points[hull.vertices].astype(np.float32)
        volumes.append(hull.volume)
        kinds.append(name)
    np.savez_compressed(folder / "shape.npz", **data, touch_names=kinds, touch_volumes=volumes)
