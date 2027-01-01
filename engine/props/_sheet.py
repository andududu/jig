"""Mass properties of a thin, uniform sheet. Lengths in mm, mass in kg."""
import numpy as np


def lathe(profile, count=128):
    """Triangles along the middle of a sheet with circular symmetry."""
    angles = np.arange(count) * 2 * np.pi / count
    rings = [np.column_stack((r * np.cos(angles), r * np.sin(angles), np.full(count, z))) for r, z in profile]
    faces = []
    for a, b in zip(rings, rings[1:]):
        c, d = np.roll(a, 1, axis=0), np.roll(b, 1, axis=0)
        faces.extend((np.stack((a, b, c), 1), np.stack((b, c, d), 1)))
    return np.vstack(faces)


def properties(mass, groups):
    """Integrate the first and second moments over each triangle, including
    its extent. Each group has a factor for surfaces counted more than once.
    """
    area, first, second = 0., np.zeros(3), np.zeros((3, 3))
    for faces, factor in groups:
        a, b, c = faces.transpose(1, 0, 2)
        weights = np.linalg.norm(np.cross(b - a, c - a), axis=1) * factor / 2
        total = a + b + c
        area += weights.sum()
        first += weights @ total / 3
        for p in (a, b, c, total):
            second += p.T @ (weights[:, None] * p) / 12
    com = first / area
    covariance = second / area - np.outer(com, com)
    inertia = mass * (np.eye(3) * np.trace(covariance) - covariance) / 1e6
    six = inertia[[0, 1, 2, 0, 0, 1], [0, 1, 2, 1, 2, 2]]
    return area, com / 1000, six


def report(mass, groups, scan):
    area, com, inertia = properties(mass, groups)
    a, b, c = scan.transpose(1, 0, 2)
    volume = abs(np.einsum("ij,ij->", a, np.cross(b, c))) / 6
    print("Scan volume in cm³, implied bulk density in g/cm³:", volume / 1000, mass * 1e6 / volume)
    print("Sheet area in cm², thickness in mm if steel:", area / 100, mass * 1e6 / (7.85 * area))
    print("com =", com.round(10).tolist())
    print("inertia =", inertia.round(13).tolist())
