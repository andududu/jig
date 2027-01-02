"""A scanned shape: a mesh file from outside, made ready for a run.

    python -m engine.scans FILE --name "Mustard bottle" --licence "own scan" [--unit m | --longest MM] [--up z] [--texture PICTURE] [--source TEXT]

FILE is an .obj (with its picture as --texture), an .stl, a .ply or a .glb. It prints the shape's size, so a wrong
unit or way up is seen before anything runs, and the line that runs it. A scan made from photos has no unit: then
--longest gives its real longest side in mm.
Needs scipy. With the coacd package a hollow or bent thing is cut into several convex pieces; without it the whole
scan is one convex hull, which fills a mug.

What a run needs of a shape is worked out once and kept in a folder of its own, outside this repo (ENGINE_SCANS, or
scans/ beside the runs), one folder per shape:

- the surface as it is seen, with the colours of its picture where the file has one;
- the convex pieces it is touched by. A simulator can only press convex things against each other, so a mug is cut
  into pieces that are each convex. How many there are and how far they are from the scan is written down with it;
- where its weight sits: the centre of mass and the inertia, worked out as if it were one material all through.
  That is a guess about a half-full bottle, and the shape says so.

The shape is put down on a table in the simulator and kept the way it comes to rest: a thing that leans in its file
stands straight, one given the wrong way up lies as it fell, and both say so. A scanner doesn't see the underside,
so where a thing rests on a flat, what is within 2 mm of the bottom is made one flat, for the scan and its pieces
alike. Then it is turned about the vertical so that its narrow side lies along x, and its body sits at the middle
of the box around it: width, depth and height mean for a scan what they mean for a block. rests() says whether it
stands still by itself, grip() where a two-finger hand takes it, who() which hands can.

A mesh file comes from outside. It is read here as numbers and nothing else: no file it names is opened, nothing in
it is run, and it may not be larger than LIMIT says.
"""
import argparse
import datetime
import hashlib
import io
import json
import os
import re
import struct
from functools import lru_cache
from pathlib import Path

import numpy as np

from .objects import OWN
from .props import NO_TWIST, SOME_TWIST

FOLDER = Path(os.environ.get("ENGINE_SCANS", OWN.parent / "scans"))
LIMIT = dict(bytes=60_000_000, corners=400_000, triangles=800_000, picture=40_000_000)      # picture: its pixels
SHOWN = 60_000          # triangles the page draws at most; a finer scan is thinned for the eye, not for the touch
PIECES, CORNERS = 24, 256        # at most this many convex pieces, each with at most this many corners
UNITS = dict(m=1.0, cm=0.01, mm=0.001, inch=0.0254)
UPS = {"z": (0, 0, 1), "-z": (0, 0, -1), "y": (0, 1, 0), "-y": (0, -1, 0), "x": (1, 0, 0), "-x": (-1, 0, 0)}
KEY = r"[a-z0-9_]{1,40}"


class Unreadable(ValueError):
    """The file can't be used, with the reason in a sentence for whoever gave it."""


# Reading the file: numbers only.

def _obj(data):
    v, vt, f, ft = [], [], [], []
    for line in data.decode("utf-8", "replace").splitlines():
        if line.startswith("v "):
            v.append(line.split()[1:4])
            if len(v) > LIMIT["corners"]:
                raise Unreadable(f"The file has more than {LIMIT['corners']:,} corners. Thin it out first.")
        elif line.startswith("vt "):
            vt.append(line.split()[1:3])
        elif line.startswith("f "):
            ids = [c.split("/") for c in line.split()[1:]]
            if len(ids) < 3:
                continue
            at = lambda text, n: int(text) - 1 if int(text) > 0 else n + int(text)      # a minus counts back from the last one read
            p = [at(c[0], len(v)) for c in ids]
            t = [at(c[1], len(vt)) for c in ids] if all(len(c) > 1 and c[1] for c in ids) else None
            for i in range(1, len(p) - 1):      # a face with more than three corners, as a fan
                f.append((p[0], p[i], p[i + 1]))
                ft.append((t[0], t[i], t[i + 1]) if t else (-1, -1, -1))
            if len(f) > LIMIT["triangles"]:
                raise Unreadable(f"The file has more than {LIMIT['triangles']:,} triangles. Thin it out first.")
    ft = np.array(ft, int).reshape(-1, 3)
    uv = np.array(vt, float)[ft] if len(vt) and len(ft) and (ft >= 0).all() and ft.max() < len(vt) else None
    return np.array(v, float).reshape(-1, 3), np.array(f, int).reshape(-1, 3), uv


def _stl(data):
    count = struct.unpack_from("<I", data, 80)[0] if len(data) >= 84 else -1
    if len(data) == 84 + 50 * count:        # the binary kind says how long it is
        if count > LIMIT["triangles"]:
            raise Unreadable(f"The file has more than {LIMIT['triangles']:,} triangles. Thin it out first.")
        rows = np.frombuffer(data, np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]), count, 84)
        v = rows["v"].reshape(-1, 3).astype(float)
    else:
        found = re.findall(rb"vertex\s+(\S+)\s+(\S+)\s+(\S+)", data[:LIMIT["bytes"]])
        if len(found) > 3 * LIMIT["triangles"]:
            raise Unreadable(f"The file has more than {LIMIT['triangles']:,} triangles. Thin it out first.")
        v = np.array(found, float).reshape(-1, 3)
    v = v[:len(v) // 3 * 3]
    return v, np.arange(len(v)).reshape(-1, 3), None


_PLY = dict(char="i1", int8="i1", uchar="u1", uint8="u1", short="i2", int16="i2", ushort="u2", uint16="u2", int="i4", int32="i4", uint="u4", uint32="u4", float="f4", float32="f4", double="f8", float64="f8")


def _ply(data):
    """A .ply as scanners write it: corners with x, y, z and perhaps red, green, blue; faces as lists of corners."""
    end = data.find(b"end_header\n", 0, 100_000)
    head = data[:end].decode("ascii", "replace").split("\n") if end > 0 and data[:3] == b"ply" else []
    kind = next((line.split()[1] for line in head if line.startswith("format ")), "")
    if kind not in ("ascii", "binary_little_endian"):
        raise Unreadable("That doesn't read as a .ply file (text or little-endian binary).")
    parts, body = [], data[end + 11:]
    for line in head:
        w = line.split()
        if w[:1] == ["element"]:
            parts.append([w[1], int(w[2]), []])
        elif w[:1] == ["property"] and parts:
            parts[-1][2].append((w[-1], "list", _PLY[w[2]], _PLY[w[3]]) if w[1] == "list" else (w[-1], _PLY[w[1]]))
    got, f, colour = {}, None, None
    text = body.decode("ascii", "replace").split("\n") if kind == "ascii" else None
    at = 0
    for name, count, props in parts:
        if count > (LIMIT["corners"] if name == "vertex" else LIMIT["triangles"]):
            raise Unreadable(f"The file has more than {LIMIT['corners']:,} corners or {LIMIT['triangles']:,} triangles. Thin it out first.")
        if text is not None:        # the text kind: one line per corner or face
            rows = [line.split() for line in text[at:at + count]]
            at += count
            if name == "vertex":
                table = np.array(rows, float).reshape(count, len(props))
                got = {p[0]: table[:, i] for i, p in enumerate(props)}
            elif name == "face":
                f = [[int(x) for x in r[1:1 + int(r[0])]] for r in rows]
        elif not any(p[1] == "list" for p in props):
            table = np.frombuffer(body, np.dtype([(p[0], "<" + p[1]) for p in props]), count, at)
            at += table.dtype.itemsize * count
            if name == "vertex":
                got = {p[0]: table[p[0]] for p in props}
        elif name == "face" and len(props) == 1:      # every face a list: read as triangles if they all are, which is what scanners write
            one = np.dtype([("n", "<" + props[0][2]), ("i", "<" + props[0][3], 3)])
            table = np.frombuffer(body, one, count, at)
            if count and not (table["n"] == 3).all():
                raise Unreadable("This .ply has faces with more than three corners. Export it as triangles.")
            at += one.itemsize * count
            f = table["i"].astype(int)
        else:
            raise Unreadable("This .ply has lists the reader doesn't know. Export it as plain triangles.")
    if not all(k in got for k in "xyz") or f is None or not len(f):
        raise Unreadable("This .ply has no corners or no faces. A cloud of points is not a shape: make a surface of it first.")
    v = np.column_stack([got[k] for k in "xyz"]).astype(float)
    tris = []
    for face in (f.tolist() if isinstance(f, np.ndarray) else f):
        tris.extend((face[0], face[i], face[i + 1]) for i in range(1, len(face) - 1))
    f = np.array(tris, int).reshape(-1, 3)
    if all(k in got for k in ("red", "green", "blue")) and len(f) and f.min() >= 0 and f.max() < len(v):
        rgb = np.column_stack([got[k] for k in ("red", "green", "blue")])
        colour = (rgb * 255 if rgb.max() <= 1 and rgb.dtype.kind == "f" else rgb).astype(np.uint8)[f]
    return v, f, colour


_GLB = {5120: "i1", 5121: "u1", 5122: "i2", 5123: "u2", 5125: "u4", 5126: "f4"}
_WIDE = dict(SCALAR=1, VEC2=2, VEC3=3, VEC4=4, MAT4=16)


def _glb(data):
    """A .glb as phone scanning apps write it: everything in the one file, its pictures too. Corners are moved to where
    the file's own tree of parts puts them; every corner gets its colour from its part's picture here, so the reader
    hands out colours, not places in a picture. Anything kept in another file, or packed, is refused."""
    if data[:4] != b"glTF" or len(data) < 20:
        raise Unreadable("That doesn't read as a .glb file.")
    size, kind = struct.unpack_from("<II", data, 12)
    if kind != 0x4E4F534A or size > 20_000_000 or 20 + size > len(data):
        raise Unreadable("That doesn't read as a .glb file.")
    doc = json.loads(data[20:20 + size])
    rest = 20 + size
    if rest + 8 > len(data) or struct.unpack_from("<I", data, rest + 4)[0] != 0x004E4942:
        raise Unreadable("This .glb keeps its shape in another file. Export it as one file.")
    blob = memoryview(data)[rest + 8:rest + 8 + struct.unpack_from("<I", data, rest)[0]]
    if packed := [x for x in doc.get("extensionsRequired", []) if "draco" in x.lower() or "meshopt" in x.lower()]:
        raise Unreadable(f"This .glb is packed ({packed[0]}). Export it without compression.")
    views, accessors = doc.get("bufferViews", []), doc.get("accessors", [])

    def raw(i):
        view = views[i]
        if view.get("buffer", 0) != 0 or "uri" in doc["buffers"][0]:
            raise Unreadable("This .glb keeps its shape in another file. Export it as one file.")
        start, size = view.get("byteOffset", 0), view["byteLength"]
        if not isinstance(start, int) or not isinstance(size, int) or start < 0 or size < 0 or start + size > len(blob):
            raise ValueError("a place outside the file")
        return blob[start:start + size], view.get("byteStride")

    def read(i):
        a = accessors[i]
        if "sparse" in a or "bufferView" not in a:
            raise Unreadable("This .glb stores its corners in a way the reader doesn't know. Export it plainly.")
        if a["count"] > 3 * LIMIT["triangles"]:
            raise Unreadable(f"The file has more than {LIMIT['triangles']:,} triangles. Thin it out first.")
        kind, wide = np.dtype("<" + _GLB[a["componentType"]]), _WIDE[a["type"]]
        bytes_, stride = raw(a["bufferView"])
        start, step = a.get("byteOffset", 0), stride or kind.itemsize * wide
        if not isinstance(a["count"], int) or a["count"] < 0 or not isinstance(start, int) or start < 0 or not isinstance(step, int) or step < kind.itemsize * wide:
            raise ValueError("a place outside the file")       # never read before or behind what was sent
        table = np.lib.stride_tricks.as_strided(np.frombuffer(bytes_, np.uint8, offset=start), (a["count"], kind.itemsize * wide), (step, 1)) if step != kind.itemsize * wide else np.frombuffer(bytes_, np.uint8, a["count"] * step, start).reshape(a["count"], step)
        if start + (a["count"] - 1) * step + kind.itemsize * wide > len(bytes_):
            raise ValueError("short")
        out = np.ascontiguousarray(table).view(kind).reshape(a["count"], wide).astype(float)
        return out / np.iinfo(kind).max if a.get("normalized") and kind.kind in "iu" else out

    pictures = {}

    def picture(material):
        """The pixels of a part's picture and the colour it is multiplied with."""
        m = doc.get("materials", [])[material].get("pbrMetallicRoughness", {}) if material is not None else {}
        tint = np.array(m.get("baseColorFactor", [1, 1, 1, 1])[:3], float)
        index = m.get("baseColorTexture", {}).get("index")
        if index is None:
            return None, tint
        image = doc["textures"][index].get("source")
        if image not in pictures:
            where = doc["images"][image]
            pictures[image] = _pixels(bytes(raw(where["bufferView"])[0])) if "bufferView" in where else None        # a picture in another file is left out, never fetched
        return pictures[image], tint

    def place(node):
        if "matrix" in node:
            return np.array(node["matrix"], float).reshape(4, 4).T
        m = np.eye(4)
        x, y, z, w = node.get("rotation", [0, 0, 0, 1])
        m[:3, :3] = np.array([[1 - 2 * (y * y + z * z), 2 * (x * y - z * w), 2 * (x * z + y * w)], [2 * (x * y + z * w), 1 - 2 * (x * x + z * z), 2 * (y * z - x * w)],
                              [2 * (x * z - y * w), 2 * (y * z + x * w), 1 - 2 * (x * x + y * y)]]) * np.array(node.get("scale", [1, 1, 1]), float)
        m[:3, 3] = node.get("translation", [0, 0, 0])
        return m

    corners, faces, colours, base = [], [], [], 0
    nodes = doc.get("nodes", [])
    todo = [(i, np.eye(4)) for i in (doc.get("scenes") or [dict(nodes=list(range(len(nodes))))])[doc.get("scene", 0)].get("nodes", [])]
    seen = 0
    while todo:
        i, above = todo.pop()
        seen += 1
        if seen > 10_000:
            raise Unreadable("This .glb has more parts than a single thing has.")
        here = above @ place(nodes[i])
        todo += [(c, here) for c in nodes[i].get("children", [])]
        if "mesh" not in nodes[i]:
            continue
        for part in doc["meshes"][nodes[i]["mesh"]]["primitives"]:
            if part.get("mode", 4) != 4 or "POSITION" not in part["attributes"]:
                continue
            p = read(part["attributes"]["POSITION"])[:, :3] @ here[:3, :3].T + here[:3, 3]
            f = read(part["indices"]).astype(int).reshape(-1, 3) if "indices" in part else np.arange(len(p) // 3 * 3).reshape(-1, 3)
            if len(f) and (f.min() < 0 or f.max() >= len(p)):
                raise ValueError("index")
            pixels, tint = picture(part.get("material"))
            if pixels is not None and "TEXCOORD_0" in part["attributes"]:
                uv = read(part["attributes"]["TEXCOORD_0"])[:, :2]
                h, w = pixels.shape[:2]
                c = pixels[np.clip((uv[:, 1] % 1.0 * h).astype(int), 0, h - 1), np.clip((uv[:, 0] % 1.0 * w).astype(int), 0, w - 1)] * tint
            elif "COLOR_0" in part["attributes"]:
                c = read(part["attributes"]["COLOR_0"])[:, :3] * 255 * tint
            else:
                c = np.tile(tint * 255, (len(p), 1))
            corners.append(p)
            faces.append(f + base)
            colours.append(np.clip(c, 0, 255).astype(np.uint8)[f])
            base += len(p)
            if base > LIMIT["corners"]:
                raise Unreadable(f"The file has more than {LIMIT['corners']:,} corners. Thin it out first.")
    if not corners:
        raise Unreadable("This .glb has no surface in it.")
    return np.concatenate(corners), np.concatenate(faces), np.concatenate(colours)


def _pixels(picture, most=1024):
    """A picture's bytes as an array of colours, at most `most` across. None if it can't be read: that costs the colours, not the shape."""
    try:
        from PIL import Image
        Image.MAX_IMAGE_PIXELS = LIMIT["picture"]
        with Image.open(io.BytesIO(picture)) as im:
            im.draft("RGB", (most, most))
            im = im.convert("RGB")
            im.thumbnail((most, most))
            return np.asarray(im)
    except Exception:
        return None


KINDS = {".obj": _obj, ".stl": _stl, ".ply": _ply, ".glb": _glb}
Y_UP = (".glb",)        # this kind of file says that y is up


def read(data, name):
    """A mesh file's bytes as corners (n, 3), triangles (m, 3) and, where it has them, each triangle's three places
    in its picture (m, 3, 2) or, from a file that carries its own colours, three colours (m, 3, 3 bytes).
    name is only looked at for its ending: .obj, .stl, .ply or .glb."""
    if len(data) > LIMIT["bytes"]:
        raise Unreadable(f"The file is larger than {LIMIT['bytes'] // 1_000_000} MB.")
    kind = Path(str(name)).suffix.lower()
    if kind not in KINDS:
        raise Unreadable("Give an .obj, .stl, .ply or .glb file.")
    try:
        v, f, uv = KINDS[kind](data)
    except Unreadable:
        raise
    except (ValueError, IndexError, KeyError, TypeError, struct.error, UnicodeDecodeError, RecursionError):
        raise Unreadable(f"That doesn't read as a {kind} file.") from None
    if len(f) < 4 or not np.isfinite(v).all() or f.min() < 0 or f.max() >= len(v):
        raise Unreadable("The file has no closed shape in it: too few triangles, or corners that aren't there.")
    return v, f, uv


# Working it out.

def _joined(v, f, uv):
    """Corners that sit on the same spot become one, so that the surface closes where the picture has a seam."""
    _, first, back = np.unique(np.round(v, 6), axis=0, return_index=True, return_inverse=True)
    f = back.reshape(-1)[f]
    keep = (f[:, 0] != f[:, 1]) & (f[:, 1] != f[:, 2]) & (f[:, 0] != f[:, 2])
    return v[first], f[keep], None if uv is None else uv[keep]


def _one(v, f, uv):
    """One thing per file. Crumbs a scanner leaves beside the thing (each under a twentieth of its surface) are dropped;
    two real things are refused. And a surface that is inside out is turned the right way."""
    from scipy.sparse import coo_matrix
    from scipy.sparse.csgraph import connected_components
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]]])
    count, of = connected_components(coo_matrix((np.ones(len(edges)), (edges[:, 0], edges[:, 1])), shape=(len(v), len(v))), directed=False)
    part = of[f[:, 0]]
    if len(np.unique(part)) > 1:
        area = np.bincount(part, np.linalg.norm(np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]]), axis=1), count)
        big = np.flatnonzero(area > area.max() / 20)
        if len(big) > 1:
            raise Unreadable(f"The file holds {len(big)} separate things. Give one thing per file.")
        keep = part == big[0]
        f, uv = f[keep], None if uv is None else uv[keep]
    used, back = np.unique(f, return_inverse=True)       # corners no triangle uses would still count for its size
    v, f = v[used], back.reshape(-1, 3)
    six = np.einsum("ij,ij->i", v[f[:, 0]], np.cross(v[f[:, 1]], v[f[:, 2]])).sum()
    if six < 0:
        f, uv = f[:, ::-1], None if uv is None else uv[:, ::-1]
    return v, f, uv


def _closed(f):
    """Every edge has a triangle on its other side, going the opposite way."""
    edges = np.concatenate([f[:, [0, 1]], f[:, [1, 2]], f[:, [2, 0]]])
    there = {tuple(e) for e in edges.tolist()}
    return all((b, a) in there for a, b in there)


def _weight(v, f):
    """Volume, centre and inertia about the centre for a weight of 1, of a closed surface filled evenly."""
    a, b, c = (v[f[:, i]] for i in range(3))
    six = np.einsum("ij,ij->i", a, np.cross(b, c))
    volume = six.sum() / 6
    if not volume > 1e-12:
        return None
    centre = (six[:, None] * (a + b + c)).sum(0) / 24 / volume
    s = a + b + c
    second = sum(np.einsum("i,ij,ik->jk", six, x, x) for x in (a, b, c, s)) / 120 / volume - np.outer(centre, centre)
    return volume, centre, np.trace(second) * np.eye(3) - second


def _upright(v, up, footprint=True):
    """Turned so that `up` points up, then about the vertical until the narrow side of its footprint lies along x."""
    z = np.array(UPS[up], float)
    x = np.cross([0, 1, 0], z) if abs(z[1]) < 0.9 else np.cross(z, [1, 0, 0])
    x /= np.linalg.norm(x)
    turn = np.array([x, np.cross(z, x), z])
    v = v @ turn.T
    if footprint:
        from scipy.spatial import ConvexHull
        edge = v[ConvexHull(v[:, :2]).vertices][:, :2]
        best = None
        for a, b in zip(edge, np.roll(edge, -1, 0)):
            along = (b - a) / max(np.linalg.norm(b - a), 1e-12)
            across = np.array([-along[1], along[0]])
            w, d = np.ptp(edge @ along), np.ptp(edge @ across)
            if best is None or w * d < best[0] - 1e-12:
                best = w * d, (along, across) if w <= d else (across, -along)
        ax, ay = best[1]
        if np.ptp(edge @ ax) < 0.97 * np.ptp(edge @ ay):        # a round or square footprint stays as it came
            spin = np.array([[*ax, 0], [*ay, 0], [0, 0, 1]])
            turn, v = spin @ turn, v @ spin.T
    middle = (v.min(0) + v.max(0)) / 2
    return v - middle, turn, middle


def _hull(points, most=CORNERS):
    """The corners of the convex shape around some points. With more than `most`, the ones furthest out in `most`
    directions spread evenly over the sphere are kept."""
    from scipy.spatial import ConvexHull
    p = points[ConvexHull(points).vertices]
    if len(p) > most:
        i = np.arange(most) + 0.5
        up, round_ = 1 - 2 * i / most, np.pi * (1 + 5 ** 0.5) * i
        ways = np.stack([np.sqrt(1 - up ** 2) * np.cos(round_), np.sqrt(1 - up ** 2) * np.sin(round_), up], 1)
        p = p[np.unique((p @ ways.T).argmax(0))]
    return p


def _outward(p):
    """The triangles of the convex shape around some points, each facing out."""
    from scipy.spatial import ConvexHull
    h = ConvexHull(p)
    s = h.simplices.copy()
    flip = np.einsum("ij,ij->i", np.cross(p[s[:, 1]] - p[s[:, 0]], p[s[:, 2]] - p[s[:, 0]]), h.equations[:, :3]) < 0
    s[flip] = s[flip][:, ::-1]
    return s


def _pieces(v, f, threshold=0.05):
    """The convex pieces, and what cut them. Without the coacd package there is one piece: the shape's convex hull."""
    try:
        import coacd
    except ImportError:
        return [_hull(v)], "one convex hull around the whole scan (the package that cuts a shape into pieces, coacd, isn't installed here)"
    coacd.set_log_level("error")
    parts = coacd.run_coacd(coacd.Mesh(v, f), threshold=threshold, max_convex_hull=PIECES, seed=1)
    lo, hi = v.min(0), v.max(0)        # the cutter rounds a little: no piece may stand out of the box around the scan, or it would start inside the table
    return [_hull(np.clip(np.asarray(p), lo, hi)) for p, _ in parts if len(p) >= 4], f"cut with CoACD, threshold {threshold:g}"


def _sprinkle(v, f, step=0.0015, most=400_000):
    """Points all over a surface, no further apart than `step`: every triangle's corners and a grid between them.
    With each point, the triangle it lies on."""
    tri = v[f]
    edge = np.max([np.linalg.norm(tri[:, i] - tri[:, i - 1], axis=1) for i in range(3)], axis=0)
    step = max(step, float(np.sqrt(0.5 * np.linalg.norm(np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]), axis=1).sum() / most)))
    cuts = np.clip(np.ceil(edge / step).astype(int), 1, 200)
    out, on = [], []
    for n in np.unique(cuts):
        i, j = np.meshgrid(np.arange(n + 1), np.arange(n + 1), indexing="ij")
        i, j = i[i + j <= n] / n, j[i + j <= n] / n
        which = np.flatnonzero(cuts == n)
        some = tri[which]
        out.append((some[:, None, 0] * (1 - i - j)[None, :, None] + some[:, None, 1] * i[None, :, None] + some[:, None, 2] * j[None, :, None]).reshape(-1, 3))
        on.append(np.repeat(which, len(i)))
    return np.concatenate(out), np.concatenate(on)


def _exact(v, f, pieces):
    """How far the pieces are from the scan, in mm: the furthest the scan sticks out of them, the furthest they stand
    out from the scan (a hollow they fill), and their volume over the scan's. Read at points about 1.5 mm apart."""
    from scipy.spatial import ConvexHull, cKDTree
    hulls = [ConvexHull(p) for p in pieces]
    depth = lambda x, some: np.min([(x @ h.equations[:, :3].T + h.equations[:, 3]).max(1) for h in some], axis=0)       # below 0: inside one of them
    surface, at = _sprinkle(v, f)
    facing = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])[at]
    out = max(0.0, float(depth(surface, hulls).max()))
    skin = []
    for i, h in enumerate(hulls):
        mine, on = _sprinkle(h.points, h.simplices)
        others = hulls[:i] + hulls[i + 1:]
        if others:      # where two pieces meet, half a millimetre further out is inside the other one: that spot is not on the outline
            mine = mine[depth(mine + 0.0005 * h.equations[on, :3], others) > 0]
        skin.append(mine)
    skin = np.concatenate(skin)
    far, near = cKDTree(surface).query(skin) if len(skin) else (np.zeros(0), np.zeros(0, int))
    outside = np.einsum("ij,ij->i", skin - surface[near], facing[near]) > 0        # on the outer side of the nearest bit of scan; a cut between two pieces lies inside it
    bulge = float(far[outside].max()) if outside.any() else 0.0
    return dict(scan_sticks_out_mm=round(out * 1000, 1), pieces_stand_out_mm=round(bulge * 1000, 1), pieces_volume=float(sum(h.volume for h in hulls)))


def _thin(v, f, colours, most=SHOWN):
    """Fewer triangles for the eye: corners that fall into the same small cube become one."""
    if len(f) <= most:
        return v, f, colours
    cell = float(np.ptp(v, axis=0).max()) / 60
    for _ in range(12):
        keys, back = np.unique(np.floor(v / cell).astype(np.int64), axis=0, return_inverse=True)
        back = back.reshape(-1)
        g = back[f]
        keep = (g[:, 0] != g[:, 1]) & (g[:, 1] != g[:, 2]) & (g[:, 0] != g[:, 2])
        if keep.sum() <= most:
            centre = np.zeros((len(keys), 3))
            np.add.at(centre, back, v)
            return centre / np.bincount(back)[:, None], g[keep], None if colours is None else colours[keep]
        cell *= 1.3
    return v, f, colours


def _normals(v, f):
    n = np.zeros_like(v)
    face = np.cross(v[f[:, 1]] - v[f[:, 0]], v[f[:, 2]] - v[f[:, 0]])
    for i in range(3):
        np.add.at(n, f[:, i], face)
    return n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None]


def _colours(uv, picture):
    """Each triangle corner's colour: (m, 3, 3) bytes. From the picture that came with the scan, or as the file itself
    gave them. None without either."""
    if uv is not None and uv.dtype == np.uint8:
        return uv
    if uv is None or not picture:
        return None
    px = _pixels(picture)
    if px is None:
        return None
    h, w = px.shape[:2]
    x = np.clip(((uv[..., 0] % 1.0) * w).astype(int), 0, w - 1)
    y = np.clip(((1 - uv[..., 1] % 1.0) * h).astype(int), 0, h - 1)
    return px[y, x].astype(np.uint8)


def _whole(v, f, closed, pieces):
    """Volume, centre and inertia for a weight of 1, and what they were worked out from."""
    solid = _weight(v, f) if closed else None
    if solid is not None:
        return *solid, "the scan's own volume"
    parts = [_weight(p, _outward(p)) for p in pieces]       # holes, or inside out: take the weight from the pieces instead
    volume = sum(p[0] for p in parts)
    centre = sum(p[0] * p[1] for p in parts) / volume
    away = lambda c: np.dot(c - centre, c - centre) * np.eye(3) - np.outer(c - centre, c - centre)
    return volume, centre, sum(p[0] * (p[2] + away(p[1])) for p in parts) / volume, "its convex pieces, because the scan's surface has holes"


TIPS = 20       # degrees: put down, a thing that turns further than this did not stay standing
LEVEL = 0.002       # metres: on a thing that rests on a flat, what is within this of the bottom is put on one flat underside, scan and pieces alike
STRAIGHT, CUT, FLAT = 0.5, 0.005, 0.5      # degrees it may lean and still be called straight; how much of the underside may be cut flat to get it there, in metres; the share of its footprint a thing rests on from which that counts as its own flat underside


def _cut(p, z):
    """The corners of a convex piece with everything below the height z cut off."""
    from scipy.spatial import ConvexHull
    if p[:, 2].min() >= z:
        return p
    edges = np.unique(np.sort(np.concatenate([ConvexHull(p).simplices[:, [i, j]] for i, j in ((0, 1), (1, 2), (0, 2))]), axis=1), axis=0)
    a, b = p[edges[:, 0]], p[edges[:, 1]]
    across = (a[:, 2] - z) * (b[:, 2] - z) < 0
    t = ((z - a[across, 2]) / (b[across, 2] - a[across, 2]))[:, None]
    kept = np.concatenate([p[p[:, 2] >= z], a[across] + t * (b[across] - a[across])])
    return _hull(kept) if len(kept) >= 4 and np.ptp(kept[:, 2]) > 1e-6 else p


def _put_down(pieces, centre, inertia):
    """Put it on a table in the simulator and wait: how it comes to rest, as a turn (3 × 3), by how many degrees that
    is off the way it came, and how much of its footprint it rests on (0 to 1). A scan seldom stands exactly flat in
    its file; one given the wrong way up falls over."""
    import mujoco
    s = mujoco.MjSpec()
    s.option.timestep = 0.001
    s.worldbody.add_geom(type=mujoco.mjtGeom.mjGEOM_PLANE, size=(1, 1, 0.1), friction=(1, SOME_TWIST, 0.001))
    body = s.worldbody.add_body(name="it", pos=(0, 0, 0.001 - min(float(p[:, 2].min()) for p in pieces)))
    body.add_joint(type=mujoco.mjtJoint.mjJNT_FREE)
    for i, p in enumerate(pieces):
        s.add_mesh(name=f"p{i}", uservert=p.reshape(-1).astype(float))
        body.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"p{i}", friction=(1, SOME_TWIST, 0.001))
    moments, axes = np.linalg.eigh(inertia)
    if np.linalg.det(axes) < 0:
        axes[:, 2] *= -1
    quat = np.empty(4)
    mujoco.mju_mat2Quat(quat, axes.reshape(-1))
    body.explicitinertial = True
    body.mass, body.ipos, body.iquat, body.inertia = 1.0, centre, quat, moments
    m = s.compile()
    d = mujoco.MjData(m)
    for _ in range(3000):
        mujoco.mj_step(m, d)
        if d.time > 0.5 and np.abs(d.qvel).max() < 1e-3:
            break
    down = d.xmat[1].reshape(3, 3).T @ [0, 0, -1]       # which way of its own is down, now that it lies still
    # The simulator's contacts give a little, so a brick comes to rest a fifth of a degree off. The flat it rests on says it exactly:
    # the faces of the hull around it that look that way, within 3 degrees.
    from scipy.spatial import ConvexHull
    hull = ConvexHull(np.concatenate(pieces))
    corners = hull.points[hull.simplices]
    area = np.linalg.norm(np.cross(corners[:, 1] - corners[:, 0], corners[:, 2] - corners[:, 0]), axis=1)
    flat = hull.equations[:, :3] @ down > np.cos(np.radians(3))
    if flat.any():
        down = (hull.equations[flat, :3] * area[flat, None]).sum(0)
        down /= np.linalg.norm(down)
    # How much of its footprint is that flat: a brick stands on all of it, a thing with a bulge underneath on a spot.
    side = np.cross(down, [1.0, 0, 0] if abs(down[0]) < 0.9 else [0, 1.0, 0])
    side /= np.linalg.norm(side)
    foot = ConvexHull(np.column_stack([hull.points @ side, hull.points @ np.cross(down, side)])).volume
    share = float(area[flat].sum() / 2 / foot) if flat.any() else 0.0
    leaned = float(np.degrees(np.arccos(np.clip(-down[2], -1, 1))))
    axis = np.cross(down, [0, 0, -1])
    if np.linalg.norm(axis) < 1e-9:
        return np.eye(3) if down[2] < 0 else np.diag([1.0, -1.0, -1.0]), leaned, share
    axis /= np.linalg.norm(axis)
    k = np.array([[0, -axis[2], axis[1]], [axis[2], 0, -axis[0]], [-axis[1], axis[0], 0]])
    angle = np.radians(leaned)
    return np.eye(3) + np.sin(angle) * k + (1 - np.cos(angle)) * k @ k, leaned, share       # the smallest turn that brings its down to the table's


def prepare(data, name, unit="m", up=None, picture=None, threshold=0.05, longest=None):
    """From a file's bytes to everything a run needs: (facts, arrays). facts is what scan.json keeps, arrays what
    shape.npz keeps. Raises Unreadable with a sentence.
    longest: the real length in mm of the thing's longest side as it rests on the table, for a scan whose file has no
    unit at all (photos turned into a shape come out at any size). It then decides the size, and unit is not looked at."""
    if longest is not None:
        if isinstance(longest, bool) or not isinstance(longest, (int, float)) or not 2 <= longest <= 1000:
            raise Unreadable("Its longest side is a number of millimetres between 2 and 1000.")
    elif unit not in UNITS:
        raise Unreadable("The unit is one of: " + ", ".join(UNITS) + ".")
    up = up or ("y" if Path(str(name)).suffix.lower() in Y_UP else "z")
    if up not in UPS:
        raise Unreadable("Up is one of: " + ", ".join(UPS) + ".")
    v, f, uv = read(data, name)
    if longest is not None:
        if not np.ptp(v, axis=0).max() > 0:
            raise Unreadable("No solid thing can be made of this file: all its corners are in one spot.")
        scale, unit = longest / 1000 / float(np.ptp(v, axis=0).max()), f"its longest side, {longest:g} mm"
    else:
        scale = UNITS[unit]
    if np.abs(v).max() * scale > 1000:
        raise Unreadable(f"In {unit} this would be more than a kilometre across. Check the unit.")
    try:
        with np.errstate(all="ignore"):     # numpy on a Mac warns about multiplications that went well
            return _prepare(data, name, unit, up, picture, threshold, longest, *_one(*_joined(v * scale, f, uv)))
    except Unreadable:
        raise
    except Exception as e:      # what is left after the checks above is a surface no solid can be made of: a line, a sheet, corners all in one spot
        if type(e).__name__ not in ("QhullError", "ValueError", "LinAlgError", "FloatingPointError", "ZeroDivisionError", "IndexError", "FatalError"):
            raise
        raise Unreadable("No solid thing can be made of this file: its surface is flat, a line, or folded onto itself.") from None


def _prepare(data, name, unit, up, picture, threshold, longest, v, f, uv):
    if len(f) < 4:
        raise Unreadable("The file has no closed shape in it.")
    v = _upright(v, up)[0]
    size = np.ptp(v, axis=0)
    if size.min() < 0.002 or size.max() > 1.0:
        mm = " × ".join(f"{s * 1000:.0f}" if s >= 0.01 else f"{s * 1000:.2g}" for s in size)
        raise Unreadable(f"In {unit} this would be {mm} mm. Check the unit: a thing for the table is between 2 mm and 1 m. If no unit fits, say how long its longest side really is.")
    closed = _closed(f)
    pieces, how = _pieces(v, f, threshold)
    volume, centre, inertia, weight_from = _whole(v, f, closed, pieces)
    # Put it down as it is. A brick that leans in its file comes to rest on its own flat underside, and is kept like that.
    # But a scanner doesn't see the underside, and what it fills in there is often a bulge the thing rocks on (the YCB
    # cracker box: 3 mm, and it leans 3 degrees). So if it leans and rests on less than FLAT of its footprint, the underside
    # is cut flat a little higher, up to CUT, and the lowest cut on which it stands straight is kept. If none does, it is
    # kept the way it comes to rest.
    low = float(v[:, 2].min())
    turn, leaned, share = _put_down(pieces, centre, inertia)
    cut, came = 0.0, leaned
    if STRAIGHT <= leaned < TIPS and share < FLAT:
        for higher in np.arange(0.0005, CUT + 1e-9, 0.0005):
            flat = [_cut(p, low + higher) for p in pieces]
            again = _put_down(flat, centre, inertia)
            if again[1] < STRAIGHT:
                cut, pieces, (turn, leaned, share) = float(higher), flat, again
                v = np.column_stack([v[:, :2], np.maximum(v[:, 2], low + higher)])
                break
    stands = leaned < TIPS      # False: it rolled onto another side. It is kept the way it came to rest all the same, and says so
    level = 0.0
    # It is kept the way it came to rest, so it starts a run standing still.
    v, pieces = v @ turn.T, [p @ turn.T for p in pieces]
    if cut or share >= FLAT:
        # It rests on a flat. The pieces each end a little differently down there, and a tall box then rocks on two of
        # them where the real one stands. So the scan and its pieces get one underside, at the scan's lowest point:
        # whatever of them is within LEVEL of the bottom is put on it. Nothing gets shorter by that.
        floor, lowest = float(v[:, 2].min()), min(float(p[:, 2].min()) for p in pieces)
        level = LEVEL + max(0.0, lowest - floor)
        pieces = [_hull(np.column_stack([p[:, :2], np.where(p[:, 2] < lowest + LEVEL, floor, np.maximum(p[:, 2], floor))])) for p in pieces]
        v = np.column_stack([v[:, :2], np.where(v[:, 2] < floor + LEVEL, floor, v[:, 2])])
    v, spin, middle = _upright(v, "z")
    pieces = [p @ spin.T - middle for p in pieces]
    size = np.ptp(v, axis=0)
    volume, centre, inertia, weight_from = _whole(v, f, closed, pieces)
    if longest is not None:     # the number somebody gave is the longest side of the box around it as it now rests: what they read on the page is what they typed
        grow = longest / 1000 / float(np.ptp(v, axis=0).max())
        v, pieces = v * grow, [p * grow for p in pieces]
        size = np.ptp(v, axis=0)
        volume, centre, inertia, weight_from = _whole(v, f, closed, pieces)
    moments, axes = np.linalg.eigh(inertia)
    if np.linalg.det(axes) < 0:
        axes[:, 2] *= -1
    exact = _exact(v, f, pieces)
    colours = _colours(uv, picture)
    seen_v, seen_f, seen_c = _thin(v, f, colours)
    facts = dict(file=Path(str(name)).name, sha256=hashlib.sha256(data).hexdigest(), unit=unit, up=up,
                 size_mm=[round(float(s) * 1000, 1) for s in size], triangles=int(len(f)), shown_triangles=int(len(seen_f)), closed=bool(closed),
                 volume_cm3=round(float(volume) * 1e6, 1), centre_mm=[round(float(c) * 1000, 1) for c in centre],
                 inertia=dict(moments=[float(x) for x in moments], axes=[[float(x) for x in row] for row in axes]),
                 weight_from=weight_from, weight_basis="guessed", stands=bool(stands), leaned_deg=round(leaned, 1), came_leaning_deg=round(came, 1), underside_cut_mm=round(cut * 1000, 1), underside_levelled_mm=round(level * 1000, 1), rests_on=round(share, 2),
                 pieces=dict(count=len(pieces), corners=[len(p) for p in pieces], how=how, volume_over_scan=round(exact.pop("pieces_volume") / float(volume), 3), **exact),
                 coloured=colours is not None, colour=[round(float(c) / 255, 3) for c in colours.reshape(-1, 3).mean(0)] if colours is not None else None)
    arrays = dict(v=seen_v.astype(np.float32), f=seen_f.astype(np.int32), n=_normals(seen_v, seen_f).astype(np.float32),
                  **({} if seen_c is None else dict(c=seen_c)), **{f"p{i}": p.astype(np.float32) for i, p in enumerate(pieces)})
    return facts, arrays


# Keeping it.

def names():
    """The kept shapes a run can name. What somebody is still looking at on the page (draft_...) is not among them."""
    return sorted(p.parent.name for p in FOLDER.glob("*/scan.json") if re.fullmatch(KEY, p.parent.name) and not p.parent.name.startswith("draft_")) if FOLDER.is_dir() else []


def facts(key):
    """What is written down about a shape. Unknown keys raise KeyError."""
    if not isinstance(key, str) or not re.fullmatch(KEY, key) or not (FOLDER / key / "scan.json").is_file():
        raise KeyError(key)
    return json.loads((FOLDER / key / "scan.json").read_text())


def _stamp(key):
    return (FOLDER / key / "shape.npz").stat().st_mtime_ns


def arrays(key):
    facts(key)
    return _arrays(str(FOLDER), key, _stamp(key))


@lru_cache(64)
def _arrays(folder, key, stamp):
    with np.load(Path(folder) / key / "shape.npz", allow_pickle=False) as z:
        return {k: z[k] for k in z.files}


def keep(key, name, facts_, arrays_, **said):
    """Write a prepared shape to its folder. said: licence, source, attribution and whatever else belongs beside the file.
    A key that is there already is refused: runs that name it must go on meaning the same shape."""
    if not re.fullmatch(KEY, key):
        raise Unreadable("A shape's key has 1 to 40 small letters, digits or underscores.")
    if key in names():
        raise Unreadable(f"There is a shape called {key} already. A kept shape is not changed: pick another name.")
    folder = FOLDER / key
    folder.mkdir(parents=True, exist_ok=True)
    whole = dict(key=key, name=name, kept=f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d}", **{k: v for k, v in said.items() if v}, **facts_)
    np.savez_compressed(folder / "shape.npz", **arrays_)
    (folder / "scan.json").write_text(json.dumps(whole, indent=1))
    return whole


# Into the scene, and onto the page.

@lru_cache(4096)
def _grip(folder, key, stamp, opening, least, reach, friction):
    """The search takes a tenth of a second for a hand and a shape, and a page asks it of every hand for every kept
    shape. A kept shape never changes, so each answer is written beside it (grips.json) and read from there after."""
    from . import scan_grip
    kept, asked = Path(folder) / key / "grips.json", f"{scan_grip.RULE} {opening:g} {least:g} {reach} {friction:g}"
    try:
        known_grips = json.loads(kept.read_text())
    except (OSError, ValueError):
        known_grips = {}
    if asked in known_grips:
        return known_grips[asked]
    a, known = _arrays(folder, key, stamp), facts(key)
    lift = np.array([0, 0, known["size_mm"][2] / 2000])        # the finder wants the table at 0; a shape's own frame has the middle of its box there
    found = scan_grip.find(a["v"].astype(float) + lift, a["f"], np.array(known["centre_mm"]) / 1000 + lift, opening, least, reach=reach, friction=friction)
    if found["ok"]:     # back in the shape's own frame: where between the pads, measured from the middle of its box
        found = dict(found, at=list(found["at"]), spot=[float(found["at"][0]), float(found["at"][1]), float(found["z"] - lift[2])])
    try:        # beside the shape, for the next time; a folder that can't be written to only costs the time again
        again = json.loads(kept.read_text()) if kept.is_file() else {}
        spare = kept.with_name(f"grips.{os.getpid()}.tmp")
        spare.write_text(json.dumps(dict(again, **{asked: found})))
        os.replace(spare, kept)
    except (OSError, ValueError):
        pass
    return found


def grip(key, opening, least=0.0, reach=None, friction=0.8):
    """Where a two-finger hand takes this shape, coming straight down (engine/scan_grip.py), or why it can't:
    dict(ok=True, yaw, spot, width, why) with yaw the turn about the vertical of the line the fingers close along (0 is
    along the shape's width) and spot the point between the pads, from the middle of the box around the shape, in metres;
    or dict(ok=False, why). opening, least, reach in metres: how far the fingers open, how far they close, how far they
    reach down past a thing's top."""
    facts(key)
    return _grip(str(FOLDER), key, _stamp(key), round(opening, 4), round(least, 4), None if reach is None else round(reach, 4), round(friction, 2))


FINGERED = ("allegro", "leap", "g1", "dg5f")        # hands with fingers: the search knows two flat pads only, so they take a scan like the box around it


def who(key, task, friction=0.8, but=None):
    """The robots whose two-finger hand can take this shape coming from above, for this job, in the page's order."""
    from .run import BODIES, TASKS, lacks
    able = []
    for body, row in BODIES.items():
        opening = row.get("hand", row).get("opening")
        if body == but or body in FINGERED or not opening or task in lacks(body) or row.get("hands", 1) < TASKS[task].HANDS:
            continue
        if grip(key, opening[0], opening[2] if len(opening) > 2 else 0.0, opening[1] / 2, friction)["ok"]:
            able.append(body)
    return able


def can(key, task, friction=0.8, but=None):
    """Who else can take it, as a sentence to put behind a refusal: "The UR5e and the xArm 7 can." Two names at most."""
    from .run import BODIES
    names = [BODIES[b]["name"] for b in who(key, task, friction, but)]
    names = list(dict.fromkeys(n.split(" with ")[0] for n in names))[:2]       # one arm with two grippers is named once
    return ("The " + " and the ".join(names) + " can.") if names else "No two-finger hand here can take it from above."


JOBS = ("tray", "stack")        # the jobs that can take a scanned shape in place of their block so far
SIMS = ("mujoco", "drake", "bullet")        # the simulators that can take one. Genesis is not in it: nobody has tried a scan there
# What came out of a scan in another simulator against MuJoCo, where somebody has counted: (scan, job, robot, simulator).
# Counted again on 31 December 2026, since a run waits until a part has come to rest. A reason
# stands here only where it was looked at.
ELSEWHERE = {
    ("sugar_box", "tray", "panda", "drake"): "Drake and MuJoCo agree on this scan: 20 of 20 starts passed in both.",
    ("sugar_box", "tray", "panda", "bullet"): "PyBullet and MuJoCo agree on this scan: 20 of 20 starts passed in both.",
    ("mustard_bottle", "tray", "ur5e", "drake"): "Drake and MuJoCo agree on this scan: 20 of 20 starts passed in both.",
    ("mustard_bottle", "tray", "ur5e", "bullet"): "PyBullet and MuJoCo agree on this scan: 20 of 20 starts passed in both.",
    ("tomato_soup_can", "tray", "panda", "drake"): "Drake and MuJoCo agree on this scan: 20 of 20 starts passed in both.",
    ("tomato_soup_can", "tray", "panda", "bullet"): "PyBullet and MuJoCo agree on this scan: 20 of 20 starts passed in both.",
}
SIDES = dict(size="wide", depth="deep", height="tall")


def called(text, name):
    """A step, a check or a reason with the thing's own name where the job says block: "Reach over the block" becomes
    "Reach over the mustard bottle", "Block is over the tray" becomes "Mustard bottle is over the tray"."""
    small = name[0].lower() + name[1:] if name[:2] != name[:2].upper() else name
    text = re.sub(r"\b[Tt]he (?:orange )?block\b", lambda m: ("The " if m[0][0] == "T" else "the ") + small, text)
    text = re.sub(r"\b(?:Orange b|B)lock\b(?! weight| friction)", name, text)
    return re.sub(r"(?<!\d )(?<!blue )\b(?:orange )?block\b(?! weight| friction)", small, text)      # "block is over the tray" in a reason; "1 block" is a count and stays


def elsewhere(key, task, body, sim):
    """The sentence a run with a scan in another simulator than MuJoCo carries: what a count said, or that there is none."""
    from .sims import EVERY
    return ELSEWHERE.get((key, task, body, sim)) or f"Nobody has compared this scan on this robot and task in {EVERY[sim]['name']} with MuJoCo yet."


def fitted(key, task, given, sim="mujoco", limits=None):
    """A run's settings with the scan's own width, depth and height in them. Raises ValueError in a sentence where the
    scan can't go: an unknown key, a job or a simulator that has no scans yet, a setting that says something else, a
    side longer or shorter than the job takes (limits: {size: (low, high), ...})."""
    if not isinstance(key, str):
        raise ValueError("A scanned shape is named by its key, a word like mustard_bottle.")
    if key not in names():
        raise ValueError(f"There is no scanned shape called {key}." + (" There are: " + ", ".join(names()) + "." if names() else " None has been kept here yet."))
    if task not in JOBS:
        raise ValueError("A scanned shape can go into these jobs so far: " + ", ".join(JOBS) + ".")
    if sim not in SIMS:
        raise ValueError("A scanned shape runs in MuJoCo, Drake and PyBullet so far. Nobody has tried one in this simulator yet.")
    if given.get("shape"):
        raise ValueError("A scanned shape has an outline of its own. Leave the shape setting out.")
    if given.get("offset"):
        raise ValueError("A scanned shape's weight sits where the scan says. Leave the weight off centre at 0.")
    out = dict(given)
    for side, mm in zip(SIDES, facts(key)["size_mm"]):
        if side in given and (isinstance(given[side], bool) or not isinstance(given[side], (int, float)) or abs(given[side] - mm) > 0.5):
            raise ValueError(f"The scan is {mm:g} mm {SIDES[side]}, the setting says {given[side]}. Leave it out, or give the scan's own number.")
        low, high = (limits or {}).get(side, (0, mm))
        if not low <= mm <= high:
            raise ValueError(f"The scan is {mm:g} mm {SIDES[side]}. This job takes a part " + (f"up to {high:g} mm {SIDES[side]}." if mm > high else f"from {low:g} mm {SIDES[side]}."))
        out[side] = mm
    return out

def add(spec, body, key, mass, friction, colour=None, rank=2):
    """Put the shape on a loose body: its surface to look at, its pieces to touch, its weight where the scan says.
    mass in kg. The contact settings are a block's (tasks/base.py box)."""
    import mujoco
    known, a = facts(key), arrays(key)
    name = f"scan_{key}"
    if not any(m.name == name for m in spec.meshes):
        seen = spec.add_mesh(name=name, uservert=a["v"].reshape(-1).astype(float), userface=a["f"].reshape(-1))
        seen.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL        # only looked at: a surface with holes must not stop the scene
        for i in range(known["pieces"]["count"]):
            spec.add_mesh(name=f"{name}_{i}", uservert=a[f"p{i}"].reshape(-1).astype(float))
    rgba = (*known["colour"], 1) if known.get("colour") else colour or (0.8, 0.8, 0.8, 1)
    shown = body.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=name, rgba=rgba, contype=0, conaffinity=0, group=0)
    for i in range(known["pieces"]["count"]):
        body.add_geom(type=mujoco.mjtGeom.mjGEOM_MESH, meshname=f"{name}_{i}", group=3, rgba=(0, 0, 0, 0), friction=(friction, SOME_TWIST, 0.001), condim=4,
                      priority=rank, solref=(0.004, 1), solimp=(0.95, 0.99, 0.001, 0.5, 2))
    axes = np.array(known["inertia"]["axes"])
    quat = np.empty(4)
    mujoco.mju_mat2Quat(quat, axes.reshape(-1))
    body.explicitinertial = True
    body.mass, body.ipos, body.iquat = mass, np.array(known["centre_mm"]) / 1000, quat
    body.inertia = mass * np.array(known["inertia"]["moments"])
    return shown


def view(key, own=False):
    """The shape for the page's 3D view, in the form of run.meshes: a list of names, and for each the triangle corners,
    their normals and, where the scan has colours, a colour for every corner.
    For a run: one entry, scan_<key>, in the frame the simulator moved the mesh to (a run's geoms say where that is).
    own=True, for the form that shows a shape before it is used: in the shape's own frame, the middle of its box at 0,
    and a second entry, pieces, with the convex pieces it is touched by."""
    import mujoco
    a = arrays(key)
    index, blobs, at = [], [], 0
    pad = lambda raw: raw + b"\0" * (-len(raw) % 4)

    def entry(name, v, n, c=None):
        nonlocal at
        scale = float(abs(v).max())
        raw = [pad(np.round(v / scale * 32767).astype("<i2").tobytes()), pad(np.round(n * 127).astype("i1").tobytes())] + ([pad(c.tobytes())] if c is not None else [])
        index.append(dict(name=name, count=len(v), scale=scale, pos=at, normal=at + len(raw[0]), **(dict(colour=at + len(raw[0]) + len(raw[1])) if c is not None else {})))
        blobs.extend(raw)
        at += sum(map(len, raw))

    move, turn = np.zeros(3), np.eye(3)
    if not own:
        spec = mujoco.MjSpec()
        add(spec, spec.worldbody.add_body(name="it"), key, 1.0, 1.0)
        m = spec.compile()
        g = next(g for g in range(m.ngeom) if m.geom_group[g] == 0)       # the simulator moves a mesh to a frame of its own; follow it there
        turn = np.empty(9)
        mujoco.mju_quat2Mat(turn, m.geom_quat[g])
        move, turn = m.geom_pos[g], turn.reshape(3, 3)
    entry(f"scan_{key}", ((a["v"] - move) @ turn)[a["f"]].reshape(-1, 3), (a["n"] @ turn)[a["f"]].reshape(-1, 3), a["c"].reshape(-1, 3) if "c" in a else None)
    if own:
        corners, facing = [], []
        for i in range(facts(key)["pieces"]["count"]):
            p = a[f"p{i}"].astype(float)
            tri = p[_outward(p)]
            n = np.cross(tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0])
            corners.append(tri.reshape(-1, 3))
            facing.append(np.repeat(n / np.maximum(np.linalg.norm(n, axis=1), 1e-12)[:, None], 3, axis=0))
        entry("pieces", np.concatenate(corners), np.concatenate(facing))
    return index, b"".join(blobs)


STILL = dict(moved_mm=1.0, tilted_deg=0.5)       # put on the table by itself, a shape that moves or tilts more than this in the first second does not stand still


@lru_cache(256)
def _rests(folder, key, stamp):
    import mujoco
    from .tasks.base import loose
    known = facts(key)
    s = mujoco.MjSpec()
    s.option.timestep, s.option.integrator = 0.0005, mujoco.mjtIntegrator.mjINT_IMPLICITFAST       # as in a run
    s.option.cone, s.option.impratio = mujoco.mjtCone.mjCONE_ELLIPTIC, 10
    s.worldbody.add_geom(name="table", type=mujoco.mjtGeom.mjGEOM_BOX, size=(0.55, 0.6, 0.02), pos=(0.4, 0, -0.02), friction=(0.8, NO_TWIST, 0.001))
    body = loose(s.worldbody, "it", (0.4, 0, known["size_mm"][2] / 2000))
    add(s, body, key, 0.3, 0.8)
    m = s.compile()
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    start, moved, tilted = d.xpos[1].copy(), 0.0, 0.0
    for _ in range(2000):
        mujoco.mj_step(m, d)
        moved = max(moved, float(np.linalg.norm(d.xpos[1] - start)))
        tilted = max(tilted, float(np.degrees(np.arccos(np.clip(d.xmat[1][8], -1, 1)))))
    return dict(moved_mm=round(moved * 1000, 2), tilted_deg=round(tilted, 2), still=moved * 1000 <= STILL["moved_mm"] and tilted <= STILL["tilted_deg"])


def rests(key):
    """Put on the table by itself, as a run would start: how far the shape moves and tilts in the first second, and
    whether that counts as standing still. A shape that rocks before a hand has touched it says nothing about the hand."""
    facts(key)
    return _rests(str(FOLDER), key, _stamp(key))


# From the page: a file comes in, is looked at, and is kept under a name.

SHOWN_FACTS = ("size_mm", "volume_cm3", "closed", "stands", "leaned_deg", "came_leaning_deg", "underside_cut_mm", "underside_levelled_mm", "rests_on", "centre_mm", "weight_from", "pieces", "coloured", "triangles", "unit", "up", "file")
DRAFTS = 24 * 3600      # seconds a shape somebody only looked at stays


def told(whole):
    """What the page shows of a shape: its key and name, and the facts a person can check."""
    return dict(key=whole["key"], name=whole.get("name"), **{k: whole[k] for k in SHOWN_FACTS if k in whole}, rests=rests(whole["key"]),
                **{k: whole[k] for k in ("source", "licence", "attribution", "kept") if k in whole})       # the credit a licence asks for is shown where the thing is shown


def upload(query, body):
    """POST /api/scans?file=NAME.obj&unit=m&up=z&picture=N (or longest=MM in place of unit) with the file's bytes as the body, and after them, if the
    .obj has a picture, the picture's N bytes. (status, answer): the shape made ready and kept as a draft to look at,
    draft_<its fingerprint>; or 400 and a sentence. The same file with the same unit and way up is the same draft."""
    import shutil
    import time
    try:
        name, unit, up = str(query.get("file", "")), query.get("unit", "m"), query.get("up") or None
        longest = float(query["longest"]) if query.get("longest") else None
        cut = int(query.get("picture") or 0)
        if not 0 <= cut < len(body):
            raise Unreadable("The picture is said to be longer than what was sent.")
        data, picture = (body[:-cut], body[-cut:]) if cut else (body, None)
        key = "draft_" + hashlib.sha256(body + f"|{unit}|{up}|{cut}|{longest}".encode()).hexdigest()[:24]
        if FOLDER.is_dir():
            for old in FOLDER.glob("draft_*"):      # what nobody kept goes after a day
                if old.name != key and time.time() - old.stat().st_mtime > DRAFTS:
                    shutil.rmtree(old, ignore_errors=True)
        if not (FOLDER / key / "scan.json").is_file():
            f, a = prepare(data, name, unit, up, picture, longest=longest)
            keep(key, Path(name).stem[:40], f, a)
        return 200, told(facts(key))
    except Unreadable as e:
        return 400, dict(error=str(e))
    except (TypeError, ValueError):
        return 400, dict(error="That upload can't be read: give file, unit and up, and the file's bytes.")


def settle(ask):
    """POST /api/scans/keep {draft, name, source}: the draft kept under a name of its own, for runs to use. source says whose
    scan it is or where the file is from; it has to be there, as with every number somebody gives. (status, answer)."""
    draft, name, source = ask.get("draft"), ask.get("name"), " ".join(str(ask.get("source") or "").split())[:200]
    errors = {}
    name = " ".join(name.split()) if isinstance(name, str) else ""
    if not 0 < len(name) <= 40 or not name.isprintable():
        errors["name"] = "Give it a name of 1 to 40 letters, on one line."
    key = re.sub(r"[^a-z0-9]+", "_", name.lower()).strip("_")[:40]
    if not errors and (not key or key.startswith("draft")):
        errors["name"] = "Give it a name with letters or digits in it."
    elif not errors and key in names():
        errors["name"] = f"There is a shape called {facts(key).get('name', key)} already. A kept shape is not changed: pick another name."
    if not source:
        errors["source"] = "Say whose scan it is or where the file is from."
    if not isinstance(draft, str) or not re.fullmatch(r"draft_[0-9a-f]{24}", draft) or not (FOLDER / draft / "scan.json").is_file():
        errors["draft"] = "That shape is not here any more. Give the file again."
    if errors:
        return 400, dict(error=next(iter(errors.values())), fields=errors)
    whole = dict(facts(draft), key=key, name=name, source=source, kept=f"{datetime.datetime.now(datetime.timezone.utc):%Y-%m-%d}")
    os.replace(FOLDER / draft, FOLDER / key)
    (FOLDER / key / "scan.json").write_text(json.dumps(whole, indent=1))
    return 200, told(whole)


def listed():
    """GET /api/scans: the kept shapes, as the page shows them."""
    return [told(facts(key)) for key in names()]


def main():
    parser = argparse.ArgumentParser(description="Make a mesh file ready for a run and keep it.")
    parser.add_argument("file")
    parser.add_argument("--name", required=True, help="what people call it")
    parser.add_argument("--key", help="small letters, digits and underscores; made from the name if left out")
    parser.add_argument("--unit", default="m", choices=list(UNITS))
    parser.add_argument("--longest", type=float, help="for a file without a unit: the real length of its longest side in mm")
    parser.add_argument("--up", choices=list(UPS), help="which way is up in the file; z if left out, y for a .glb")
    parser.add_argument("--texture", help="the picture that goes with an .obj, if it has one")
    parser.add_argument("--licence", required=True, help="whose it is and what may be done with it; for a thing of your own: own scan")
    parser.add_argument("--source", default="", help="where the file is from")
    parser.add_argument("--attribution", default="")
    args = parser.parse_args()
    key = args.key or re.sub(r"[^a-z0-9]+", "_", args.name.lower()).strip("_")[:40]
    try:
        f, a = prepare(Path(args.file).read_bytes(), args.file, args.unit, args.up, Path(args.texture).read_bytes() if args.texture else None, longest=args.longest)
        whole = keep(key, args.name, f, a, licence=args.licence, source=args.source, attribution=args.attribution)
    except Unreadable as e:
        parser.error(str(e))
    p = whole["pieces"]
    print(f"{whole['name']} ({key}), kept in {FOLDER / key}")
    print("  " + " × ".join(f"{s:g}" for s in whole["size_mm"]) + f" mm, {whole['volume_cm3']:g} cm³, " + ("closed surface" if whole["closed"] else "surface with holes"))
    print(f"  touched by {p['count']} convex piece{'s' if p['count'] > 1 else ''}, {p['how']}")
    print(f"  the scan sticks out of them by about {p['scan_sticks_out_mm']:g} mm at most, they stand out from the scan by about {p['pieces_stand_out_mm']:g} mm at most (read at points 1.5 mm apart), their volume is {p['volume_over_scan']:g} of the scan's")
    print(f"  weight from {whole['weight_from']} (a guess: one material all through); centre {whole['centre_mm']} mm from the middle of its box")
    if not whole["stands"]:
        print(f"  Put down the way it was given it rolled over, by {whole['leaned_deg']:g} degrees. It is kept the way it came to rest. If it should stand another way, give the file again with --up and another name.")
    if whole["underside_cut_mm"]:
        print(f"  Put down as scanned it leaned by {whole['came_leaning_deg']:g} degrees: its underside is uneven, as a scanner leaves it. The lowest {whole['underside_cut_mm']:g} mm were cut flat, and it stands straight.")
    elif whole["stands"] and whole["leaned_deg"] >= STRAIGHT:
        print(f"  In the file it leaned by {whole['leaned_deg']:g} degrees. It is kept the way it comes to rest on a table.")
    if whole["underside_levelled_mm"]:
        print(f"  It rests on a flat: what was within {whole['underside_levelled_mm']:g} mm of the bottom, of the scan and of its pieces, was put on one flat underside.")
    still = rests(key)
    print("  Put on the table by itself it stands still." if still["still"] else f"  Put on the table by itself it does NOT stand still: it moves {still['moved_mm']:g} mm and tilts {still['tilted_deg']:g} degrees in the first second. A run with it then says little about the hand.")
    w, d, h = whole["size_mm"]
    print(f"  Check the size: {w:g} mm wide, {d:g} mm deep, {h:g} mm tall as it stands. If that is not your object, the unit or the way up is wrong: give the file again under another name.")
    print("  To run it (tray or stack). Give its real weight in g and its friction; 100 g and 0.8 stand here as placeholders:")
    print(f"    ENGINE_SCANS={FOLDER} python -c \"from engine.run import run; r = run(dict(body='panda', brain='watch', task='tray', seed=1, object='{whole['name']}', scan='{key}', settings=dict(mass=100, grip=0.8)), False); print(r['passed'], r['why'])\"")
    print("  A hand that doesn't open far enough is said before the run, in a sentence. That is not a failed grip.")

if __name__ == "__main__":
    main()
