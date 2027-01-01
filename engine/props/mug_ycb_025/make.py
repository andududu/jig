"""python -m engine.props.mug_ycb_025.make /path/to/025_mug/google_16k/textured.obj

Work in millimetres in the original scan's upright frame. All output lengths in metres.
"""
from pathlib import Path
import sys
import tomllib

import numpy as np
from scipy.optimize import minimize
from scipy.spatial import ConvexHull

from .._sections import corners, slice_plane, span, wedge
from .._sheet import lathe, report
from .._ycb import read, save, thin

HERE = Path(__file__).parent
WALL = 41.25
# Approximate midline of the metal sheet, from the centre of the base to the rolled lip.
SHEET = [(0, 0.5), (35, 0.5), (38.5, 2), (40, 6), (40.3, 76), (41.5, 78), (45.8, 79)]
def centre(v):
    rim = v[v[:, 2] > 77]
    v[:, :2] -= (rim.min(0) + rim.max(0))[:2] / 2
    handle = v[v[:, 0] > 52]
    angle = np.arctan2(handle[:, 1].mean(), handle[:, 0].mean())
    c, s = np.cos(angle), np.sin(angle)
    v[:, :2] = v[:, :2] @ [[c, -s], [s, c]]
    return v


def handle(triangles):
    # Fan out along the arc of the handle. Both arms of the loop have
    # a channel down the middle, between two ridges.
    angles = np.deg2rad([-90, -88, -84, -78, -65, -52, -46, -42, -35, -28, 0, 22, 35, 42, 46, 52, 64, 78, 84, 88, 90])
    for a, b in zip(angles, angles[1:]):
        origin = [40.95 if a < 0 else WALL, 0, 40]
        low = np.array([-np.sin(a), 0, np.cos(a)])
        high = np.array([np.sin(b), 0, -np.cos(b)])
        heights = {-35: 24.7, -28: 27.2, 35: 55.8}
        x, y = round(np.rad2deg(a)), round(np.rad2deg(b))
        part = (slice_plane(triangles, [0, 0, 1], heights[x]) if x in heights
                else slice_plane(triangles, low, low @ origin))
        part = (slice_plane(part, [0, 0, -1], -heights[y]) if y in heights
                else slice_plane(part, high, high @ origin))
        group = None
        for left, right in ((-10, -4.5), (-4.5, -3.4), (-3.4, -3), (-3, -2), (-2, -1), (-1, 1), (1, 2), (2, 3), (3, 4.5), (4.5, 10)):
            strip = corners(span(part, 1, left, right))
            if group is not None:
                joint = np.vstack((group, strip))
                if not -35 <= x < 64 and ConvexHull(joint).volume <= 1.04 * (ConvexHull(group).volume + ConvexHull(strip).volume):
                    group = joint
                    continue
                yield group
            group = strip
        yield group


def aperture(loop, wall):
    # Look along the peg. Intersect rays from a point inside the loop with
    # the projected contact pieces. This also tests the full width of the handle.
    planes = [ConvexHull(p[:, [0, 2]]).equations for p in loop]
    planes.append(np.array([[1., 0., -wall]]))
    t = np.arange(64) * np.pi / 32
    rays = np.array([np.cos(t), np.sin(t)])
    centre = np.array([51., 40.013])
    lengths = np.full(len(t), np.inf)
    for eq in planes:
        scale = eq[:, :2] @ rays
        offset = -eq[:, 2] - eq[:, :2] @ centre
        parallel = abs(scale) < 1e-12
        along = offset[:, None] / np.where(parallel, 1, scale)
        enter = np.max(np.where(scale < -1e-12, along, -np.inf), axis=0)
        leave = np.min(np.where(scale > 1e-12, along, np.inf), axis=0)
        clear = np.all(~parallel | (offset[:, None] >= 0), axis=0)
        lengths = np.where(clear & (enter > 0) & (enter <= leave + 1e-7), np.minimum(lengths, enter), lengths)
    assert np.isfinite(lengths).all(), np.flatnonzero(~np.isfinite(lengths))
    outline = centre + rays.T * lengths[:, None]
    # Closest distance to any edge of the hole, for a round peg.
    delta = np.roll(outline, -1, axis=0) - outline

    def radius(p):
        u = np.clip(((p - outline) * delta).sum(1) / (delta * delta).sum(1), 0, 1)
        return np.linalg.norm(p - outline - u[:, None] * delta, axis=1).min()

    fit = minimize(lambda p: -radius(p), centre, method="Nelder-Mead", bounds=((48, 55), (32, 49)))
    print("Largest centred peg radius (mm)", -fit.fun, "at", fit.x)
    return outline, fit.x


def build(path):
    v, f = read(path)
    v = centre(v * 1000)
    offset = (v[:, 2].min() + v[:, 2].max()) / 2
    shift = np.array([0, 0, offset])
    t = v[f]
    body = span(t, 2, 6, 73)
    # The wall tapers slightly towards the lower attachment.
    lower, upper = span(body, 2, 6, 31), span(body, 2, 31, 73)
    strap = np.concatenate([slice_plane(lower, [1, 0, 0], 40.95), slice_plane(upper, [1, 0, 0], WALL)])
    body = np.concatenate([slice_plane(lower, [-1, 0, 0], -40.95), slice_plane(upper, [-1, 0, 0], -WALL)])
    loop = list(handle(strap))
    outline, target = aperture(loop, WALL)
    parts = [("base", corners(slice_plane(t, [0, 0, -1], -6)))]
    # Separate the upper wall and rolled edge. The partitions meet exactly.
    profiles = [
        ("wall", np.concatenate((span(body, 2, 43, 73), span(t, 2, 73, 76))), 24),
        ("lip", span(t, 2, 76, 77.45), 28),
        ("lip", slice_plane(t, [0, 0, 1], 77.45), 28),
    ]
    for name, band, count in profiles:
        for i in range(count):
            a, b = (np.array([i - 0.5, i + 0.5]) * 2 * np.pi / count)
            patch = wedge(band, a, b)
            if band[:, :, 2].min() > 77.4:
                direction = np.array([np.cos((a + b) / 2), np.sin((a + b) / 2), 0])
                for sign in (-1, 1):
                    parts.append((name, corners(slice_plane(patch, sign * direction, sign * 43))))
            else:
                parts.append((name, corners(patch)))
    # Follow the varying height where the scan's lower cavity turns back
    # into the wall. A single horizontal cut would fill that lip at the handle.
    angle = np.r_[-0.34, -0.24, -0.16, -0.08, 0, 0.10, 0.18, 0.25,
                  np.linspace(0.34, 2 * np.pi - 0.34, 25)]
    level = np.r_[39., 39.5, 38.5, 37.6, 36.5, 36.6, 37.5, 38.4, np.full(25, 39.)]
    for a, b, z1, z2 in zip(angle, angle[1:], level, level[1:]):
        part = wedge(body, a, b)
        normal = np.array([0, -(z2 - z1) / (39 * (np.sin(b) - np.sin(a))), 1]) if z1 != z2 else np.array([0, 0, 1])
        intercept = z1 + normal[1] * 39 * np.sin(a)
        parts.append(("wall", corners(slice_plane(part, -normal, -intercept))))
        angles = np.linspace(a, b, 5)
        parts.append(("wall", np.array([[r * np.cos(t), r * np.sin(t), z] for t in angles
                                        for r in (39.6, 40.95)
                                        for z in (intercept - normal[1] * r * np.sin(t), 43)])))
    parts.extend(("handle", p) for p in loop)
    seen, faces = thin((v - shift) / 1000, f, target=6400)
    save(HERE, {"mug_v": seen, "mug_f": faces, "scan_v": (v - shift).astype('f') / 1000,
                "scan_f": f.astype('i')}, [(name, (p - shift) / 1000) for name, p in parts])
    mass = tomllib.loads((HERE / "product.toml").read_text())["part"][0]["mass"]
    report(mass, [(lathe(SHEET) - shift, 1), (strap - shift, 0.5)], t - shift)
    print("base =", round((offset - v[:, 2].min()) / 1000, 8))
    print("peg_target =", ((target - shift[[0, 2]]) / 1000).round(6).tolist())
    print("loop =", ((outline - shift[[0, 2]]) / 1000).round(6).tolist())


if __name__ == "__main__":
    build(sys.argv[1])
