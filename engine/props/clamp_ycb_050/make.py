"""python -m engine.props.clamp_ycb_050.make /path/to/050_medium_clamp/google_16k/textured.obj

The scan shows the clamp closed and in one piece. Here it is cut in two through its hinge pin and between its jaws.
In millimetres while it is worked on, in metres in the files: origin in the middle of the pin, x to the jaws, z along the pin."""
import re
import sys
from pathlib import Path

import numpy as np

from .._sections import corners, slice_plane, span
from .._sheet import properties
from .._ycb import read, save, thin

HERE = Path(__file__).parent
PIN = (16.6, -14.35)        # the middle of the pin's two ends in the scan; they agree to within 0.5 mm
TURN = 187.5                # degrees. The direction in which the two sides mirror each other best, to 0.4 mm on average
CAP, AROUND = 8.3, 10.0     # further out than this along the pin, and nearer to it than this, is the pin's own head
MASS = 0.059                # kg, Calli et al. 2017, Table 1
PAD = 33.5                  # from here on to the tips are the jaws' orange pads
CUTS = dict(handle=(-40, -32, -22, -10), middle=(-10, 10), arm=(10, 20, PAD), pad=(PAD, 46))      # convex pieces along x


def own_frame(v):
    a = np.radians(TURN)
    ex, ey = np.array([np.cos(a), np.sin(a)]), np.array([-np.sin(a), np.cos(a)])
    flat = v[:, :2] - PIN
    return np.column_stack((flat @ ex, flat @ ey, v[:, 2] - (v[:, 2].min() + v[:, 2].max()) / 2))


def outline(t):
    """Closed lines where the surface crosses y = 0, as lists of (x, z)."""
    lines = []
    for q in t:
        s = q[:, 1]
        pts = [q[a] + (q[b] - q[a]) * s[a] / (s[a] - s[b]) for a, b in ((0, 1), (1, 2), (2, 0)) if (s[a] < 0) != (s[b] < 0)]
        if len(pts) == 2:
            lines.append([tuple(p[[0, 2]].round(4)) for p in pts])
    after = {}
    for a, b in lines:
        after.setdefault(a, []).append(b)
        after.setdefault(b, []).append(a)
    loops = []
    while after:
        loop = [next(iter(after))]
        while True:
            here = loop[-1]
            onward = after.get(here)
            if not onward:
                break
            there = onward.pop()
            after[there].remove(here)
            for p in (here, there):
                if not after[p]:
                    del after[p]
            if there == loop[0]:
                break
            loop.append(there)
        if len(loop) > 5:
            loops.append(np.array(loop))
    return loops


def fill(loop):
    """Triangles over a closed line without holes, cut off ear by ear."""
    cross = lambda o, a, b: (a[0] - o[0]) * (b[1] - o[1]) - (a[1] - o[1]) * (b[0] - o[0])
    area = sum(a[0] * b[1] - b[0] * a[1] for a, b in zip(loop, np.roll(loop, -1, 0)))
    left, out = list(range(len(loop))) if area > 0 else list(range(len(loop)))[::-1], []
    while len(left) > 3:
        for k in range(len(left)):
            i, j, l = left[k - 1], left[k], left[(k + 1) % len(left)]
            a, b, c = loop[i], loop[j], loop[l]
            if cross(a, b, c) <= 0:
                continue
            if any(cross(a, b, loop[p]) > 0 and cross(b, c, loop[p]) > 0 and cross(c, a, loop[p]) > 0 for p in left if p not in (i, j, l)):
                continue
            out.append((i, j, l))
            left.pop(k)
            break
        else:
            break       # a line that touches itself; what is filled so far is enough to look at
    out.append(tuple(left[:3]))
    return loop[np.array(out)]


def build(path):
    v, f = read(path)
    v, f = thin(own_frame(v * 1000), f, 8000)
    t = v[f].astype(float)
    middle = t.mean(1)
    pin = (np.hypot(middle[:, 0], middle[:, 1]) < AROUND) & (abs(middle[:, 2]) > CAP)
    halves = {"near": slice_plane(t[~pin], [0, -1, 0], 0), "far": slice_plane(t[~pin], [0, 1, 0], 0)}
    caps = [fill(loop) for loop in outline(t[~pin])]
    seen, touch = {}, []
    groups = {name: slice_plane(tri, [-1, 0, 0], -PAD) for name, tri in halves.items()} | {name + "_jaw": slice_plane(tri, [1, 0, 0], PAD) for name, tri in halves.items()} | {"pin": t[pin]}
    for name, tri in groups.items():
        shown = tri
        if name != "pin" and caps:
            flat = np.concatenate(caps)
            lid = np.stack((flat[..., 0], np.zeros(flat.shape[:2]), flat[..., 1]), -1)
            lid = slice_plane(lid, [1, 0, 0], PAD) if name.endswith("jaw") else slice_plane(lid, [-1, 0, 0], -PAD)
            shown = np.concatenate((tri, lid if name.startswith("far") else lid[:, ::-1]))      # seen from the gap between the halves
        points, index = np.unique(shown.reshape(-1, 3).round(4), axis=0, return_inverse=True)
        seen[name + "_v"], seen[name + "_f"] = (points / 1000).astype("f4"), index.reshape(-1, 3).astype("i4")
    for name, tri in halves.items():
        for kind, at in CUTS.items():
            touch += [(f"{name}_{kind}", corners(span(tri, 0, low, high)) / 1000) for low, high in zip(at, at[1:])]
    touch.append(("pin", corners(t[pin]) / 1000))
    save(HERE, seen, touch)
    areas = {name: properties(1, [(tri, 1)])[0] for name, tri in groups.items()}
    rows = {name: (MASS * areas[name] / sum(areas.values()), [(tri, 1)]) for name, tri in groups.items()}
    rows["whole"] = (MASS, [(tri, 1) for tri in groups.values()])
    text = (HERE / "product.toml").read_text()
    for name, (mass, faces) in rows.items():
        _, com, inertia = properties(mass, faces)
        i = text.index("[whole]" if name == "whole" else f'name = "{name}"')
        for key, value in (("mass", float(mass)), ("com", com.round(9).tolist()), ("inertia", [float(f"{x:.6g}") for x in inertia])):
            if name != "whole" or key != "mass":
                text = text[:i] + re.sub(rf"(?m)^{key} = .*$", f"{key} = {value}", text[i:], count=1)
    (HERE / "product.toml").write_text(text)
    far = halves["far"].reshape(-1, 3)
    print("faces", {k: len(x) for k, x in seen.items() if k.endswith("_f")}, "caps", [len(c) for c in caps], "masses g", {k: round(1000 * m, 1) for k, (m, _) in rows.items()})
    print("handle widest at", far[far[:, 0] < -25][far[far[:, 0] < -25][:, 1].argmax()].round(1), "jaw tip", far[far[:, 0].argmax()].round(1))


if __name__ == "__main__":
    build(sys.argv[1])
