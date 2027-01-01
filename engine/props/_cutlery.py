"""Clip the fork and knife along the channels of each scan, in millimetres.

cuts.json records the section planes as [axis, offset, lower, upper]. A null
child ends at a convex piece. The first cut separates the handle and head.
The other planes were picked by splitting deep concavities and testing the
gap to each surface, including the underside of the blade and each tine.
"""
import json
import numpy as np

from ._sections import corners, slice_plane
from ._ycb import read, save, thin


def split(tri, axis, offset):
    normal = np.eye(3)[axis]
    return slice_plane(tri, -normal, -offset), slice_plane(tri, normal, offset)


def pieces(tri, cuts):
    if cuts is None:
        yield corners(tri) / 1000
        return
    axis, offset, low, high = cuts
    a, b = split(tri, axis, offset)
    yield from pieces(a, low)
    yield from pieces(b, high)


def volume(tri, end):
    # The missing cap is on the cut plane. Tetrahedra with an apex on
    # this same plane give it zero volume.
    a, b, c = (tri - [end, 0, 0]).transpose(1, 0, 2)
    return abs(np.einsum("ij,ij->", a, np.cross(b, c))) / 6000  # cm³


def build(folder, obj, rotation, offset):
    v, f = read(obj)
    # Keep the initial scan pose: the flat supporting triangle faces down,
    # and the origin is in the grip. No scale or change of the outline.
    assert np.allclose(np.transpose(rotation) @ rotation, np.eye(3), atol=1e-9)
    scan = (v * 1000) @ rotation + offset
    vertices, faces = thin(scan / 1000, f)
    tree = json.loads((folder / "cuts.json").read_text())
    axis, joint, handle, head = tree
    assert axis == 0
    blue = vertices[faces, 0].mean(1) < joint / 1000
    data = dict(scan_v=(scan / 1000).astype("f"), scan_f=f.astype("i"))
    for name, mask in (("handle", blue), ("head", ~blue)):
        used, idx = np.unique(faces[mask].ravel(), return_inverse=True)
        data[name + "_v"] = vertices[used]
        data[name + "_f"] = idx.reshape(-1, 3).astype(np.int32)
    a, b = split(vertices[faces].astype(float) * 1000, axis, joint)
    touch = [("handle", p) for p in pieces(a, handle)] + [("head", p) for p in pieces(b, head)]
    save(folder, data, touch)
    a, b = split(scan[f], axis, joint)
    print(folder.name, "volume in cm³, handle and head", volume(a, joint), volume(b, joint))
