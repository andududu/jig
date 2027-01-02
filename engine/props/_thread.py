"""Shapes of a nut and a bolt from the sizes in a catalogue, with a thread to look at. Millimetres, z up.
Every surface is a closed grid: rows of points round the axis, each joined to the next and the last to the first."""
import numpy as np

STEEL = 7.85        # g/cm³
ROUND = 48          # points round the axis: every corner of a hexagon is one of them


def ring(radius, height, n=ROUND):
    """One row. radius and height may be a number or a function of the angle."""
    a = np.arange(n) * 2 * np.pi / n
    r = radius(a) if callable(radius) else np.full(n, float(radius))
    z = height(a) if callable(height) else np.full(n, float(height))
    return np.column_stack((r * np.cos(a), r * np.sin(a), z))


def ridge(small, large, pitch, z):
    """The radius of a right-hand thread at this height, as a function of the angle."""
    def at(a):
        phase = ((z - pitch * a / (2 * np.pi)) / pitch) % 1
        return small + (large - small) * (1 - abs(2 * phase - 1))
    return at


def grid(rows, around=True):
    """Triangles over the rows. around: the last row joins the first, for a thing with a hole; else both ends are closed."""
    n, rows = len(rows[0]), [np.asarray(r) for r in rows]
    points, faces = np.vstack(rows), []
    for i in range(len(rows) if around else len(rows) - 1):
        j = (i + 1) % len(rows)
        for k in range(n):
            a, b, c, d = i * n + k, i * n + (k + 1) % n, j * n + k, j * n + (k + 1) % n
            faces += [[a, b, d], [a, d, c]]
    if not around:
        for row, turn in ((0, -1), (len(rows) - 1, 1)):
            points = np.vstack((points, rows[row].mean(0)))
            for k in range(n):
                edge = [row * n + k, row * n + (k + 1) % n, len(points) - 1]
                faces.append(edge[::turn])
    return points, np.array(faces)


def block(x, y, low, high):
    """A box, as a grid of two rows of four."""
    corner = np.array([[x, y], [-x, y], [-x, -y], [x, -y]], float)
    return grid([np.column_stack((corner, np.full(4, z))) for z in (low, high)], around=False)


def weigh(bodies, density=STEEL):
    """Mass in kg, middle in m and inertia about it (xx yy zz xy xz yz) of closed surfaces that don't overlap."""
    mass, first, second = 0.0, np.zeros(3), np.zeros((3, 3))
    for v, f in bodies:
        t = v[f] / 1000
        m = np.linalg.det(t) * density * 1000 / 6
        s = t.sum(1)
        mass += m.sum()
        first += m @ s / 4
        second += (np.einsum("i,ij,ik->jk", m, s, s) + np.einsum("i,ipj,ipk->jk", m, t, t)) / 20
    com = first / mass
    spread = second - mass * np.outer(com, com)
    inertia = np.trace(spread) * np.eye(3) - spread
    return mass, com, inertia[np.triu_indices(3)][[0, 3, 5, 1, 2, 4]]


def join(bodies):
    points, faces, n = [], [], 0
    for v, f in bodies:
        points.append(v)
        faces.append(f + n)
        n += len(v)
    return np.vstack(points), np.vstack(faces)


def note(folder, name, mass, com, inertia):
    """Write what was weighed into the product's file: once for its one part, once for the whole."""
    import re
    path = folder / "product.toml"
    text = path.read_text()
    text = re.sub(r"(?m)^mass_g = .*$", f"mass_g = {1000 * mass:.3f}", text)
    text = re.sub(r"(?m)^mass = .*$", f"mass = {mass:.9f}", text)
    text = re.sub(r"(?m)^com = .*$", f"com = {[float(f'{x:.6g}') + 0.0 for x in np.where(abs(com) < 1e-9, 0, com)]}", text)
    text = re.sub(r"(?m)^inertia = .*$", f"inertia = {[float(f'{x:.6g}') + 0.0 for x in np.where(abs(inertia) < 1e-12, 0, inertia)]}", text)
    path.write_text(text)
    print(name, f"{1000 * mass:.1f} g, middle {(1000 * com).round(2).tolist()} mm")
