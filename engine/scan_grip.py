"""Look for a top-down pinch on a standing triangle mesh, in metres.

Try level lines around the centre of mass and across the main faces.
Both outer surfaces must cover a pad, face into the friction cone and
let the open fingers descend. Only the contact patches close to grip width.
Prefer the line nearest the mass, then the height nearest mid-height,
then squarer contacts and finally the narrower span. Yaw is in radians.
"""

import numpy as np


RULE = "1"      # raise it when the rule changes what it answers: answers kept beside a shape are asked again then
_EPS = 1e-10


def _angles(tri):
    """Add the strongest face directions to a half turn in 15 degree steps."""
    a, b, c = tri.transpose(1, 0, 2)
    nx, ny = np.cross(b - a, c - a)[:, :2].T
    angle = np.arctan2(ny, nx) % np.pi
    bins = np.rint(np.degrees(angle)).astype(int) % 180
    area = np.bincount(bins, weights=np.hypot(nx, ny))
    # Keep the exact normal of a flat side, even on a turned box.
    extra = []
    for i in area.argsort()[-4:]:
        if area[i] > 0:
            ids = np.flatnonzero(bins == i)
            extra.append(angle[ids[np.argmax(nx[ids]**2 + ny[ids]**2)]])
    return np.unique(np.round(np.r_[np.arange(12) * np.pi / 12, extra], 12))


def _samples(lo, hi, half, target):
    """Pad centres half a pad apart, plus both limits and the preferred spot."""
    mid = np.clip(target, lo, hi)
    centres = np.unique(np.round(np.r_[np.arange(mid, lo, -half),
                                        np.arange(mid, hi, half), lo, mid, hi], 12))
    points = np.round(centres[:, None] + [-half, 0, half], 12)
    grid = np.unique(points)
    return grid, np.searchsorted(grid, points)


def _spans(start, stop):
    """Expand half-open index intervals into pairs (interval, grid point)."""
    size = stop - start
    rows = np.repeat(np.arange(len(size)), size)
    cols = np.arange(rows.size) + (start - (np.cumsum(size) - size))[rows]
    return rows, cols


def _sections(tri, heights):
    """Cut the mesh once. Each triangle crossed by a plane gives a segment."""
    a, b, c = np.take_along_axis(tri, tri[:, :, 2].argsort()[:, :, None],
                                 axis=1).transpose(1, 0, 2)
    ids, row = _spans(heights.searchsorted(a[:, 2]), heights.searchsorted(c[:, 2]))
    z = heights[row, None]

    def cut(p, q):
        return p[:, :2] + (q[:, :2] - p[:, :2]) * ((z - p[:, 2:]) / (q[:, 2:] - p[:, 2:]))

    # One end lies on the longest vertical span, the other on a shorter one.
    return row, cut(a[ids], c[ids]), cut(b[ids], np.where(z < b[ids, 2:], a[ids], c[ids]))


def _project(points, direction):
    """Signed distance along a horizontal direction."""
    return points[..., 0] * direction[0] + points[..., 1] * direction[1]


def _depths(sections, axis, side, grid, nz):
    """Shoot horizontal rays. Keep the first surface seen from each side."""
    row, a, b = sections
    u, v = _project(a, side), _project(b, side)
    start = grid.searchsorted(np.minimum(u, v) - _EPS)
    stop = grid.searchsorted(np.maximum(u, v) + _EPS)
    parallel = np.abs(v - u) < _EPS
    stop[parallel] = start[parallel]
    i, j = _spans(start, stop)
    t = (grid[j] - u[i]) / (v[i] - u[i])
    x = _project(a, axis)
    hits = x[i] + t * (_project(b, axis) - x)[i]
    depth = np.full((2, nz, grid.size), -np.inf)
    np.maximum.at(depth[0], (row[i], j), -hits)
    np.maximum.at(depth[1], (row[i], j), hits)
    return depth


def _clearance(points, faces, u, half, z, mid, radius):
    """Farthest surface from the grip midpoint as the open pads descend.

    Start with the distance seen on the sampled rays. Include vertices and
    edges crossing the swept strip to catch thin lips between samples.
    """
    x, lateral, height = points
    x = x - mid
    t = lateral - u
    high = height - z
    inside = (np.abs(t) <= half) & (high >= 0)
    radius = np.abs(x[inside]).max(initial=radius)
    outside = np.abs(x) > radius
    if not outside.any():
        return radius

    # Skip triangles that cannot increase the opening needed.
    a, b, c = faces.T
    possible = outside[a] | outside[b] | outside[c]
    for mask in (high >= 0, t <= half, t >= -half):
        possible &= mask[a] | mask[b] | mask[c]
    if not possible.any():
        return radius
    ids = faces[possible]
    x, t, high = x[ids], t[ids], high[ids]
    # Extrema are vertices, edge crossings or the two bottom corners
    # of the strip. The pad samples already checked those corners.
    dx, dt, dz = [np.roll(a, -1, axis=1) - a for a in (x, t, high)]
    for d, step, other, delta, bound in (
            (t - half, dt, high, dz, None), (t + half, dt, high, dz, None),
            (high, dz, t, dt, half)):
        i, j = np.where((d * (d + step) <= 0) & (step != 0))
        f = -d[i, j] / step[i, j]
        y = other[i, j] + f * delta[i, j]
        keep = y >= 0 if bound is None else np.abs(y) <= bound
        p = (x[i, j] + f * dx[i, j])[keep]
        radius = np.abs(p).max(initial=radius)
    return radius


def find(vertices, faces, centre, opening, least=0.0, pad=(0.018, 0.018),
         reach=None, friction=0.8, room=0.002):
    """Return a suggested pinch or a sentence explaining what ruled it out.

    The origin for the search is the horizontal centre of mass. Depths on
    the two sides are signed outwards, so their sum is the jaw spacing.
    Room is the total spare opening and the allowed local pad unevenness.
    No shape is assumed for the finger backs or palm beyond the reach limit.
    """
    result = _search(vertices, faces, centre, opening, least, pad, reach, friction, room)
    return result if result["ok"] else dict(ok=False, why=result["why"])


def _search(vertices, faces, centre, opening, least, pad, reach, friction, room):
    """Keep the closest failed approach for drawing, separate from a usable grip."""
    v = np.asarray(vertices, dtype=float)
    faces = np.asarray(faces)
    centre = np.asarray(centre, dtype=float)
    if centre.shape != (3,) or not np.isfinite(centre).all():
        raise ValueError("Give the three coordinates of the centre of mass.")
    xy = centre[:2]
    w, h = pad
    if (v.ndim != 2 or v.shape[1] != 3 or not len(v) or not np.isfinite(v).all()
            or faces.ndim != 2 or faces.shape[1] != 3 or not len(faces)
            or faces.dtype.kind not in "iu" or faces.min() < 0 or faces.max() >= len(v)):
        raise ValueError("Give finite vertices and triangles with valid vertex indices.")
    if min(w, h, opening) <= 0 or min(room, least, friction) < 0:
        raise ValueError("Give positive pad sizes and opening, and nonnegative hand limits.")
    v = v - np.r_[xy, 0.]
    tri = v[faces]
    top = v[:, 2].max()
    low = max(h / 2, top - reach if reach is not None else 0)
    high = top - h / 2
    short = reach is not None and top - reach > h / 2      # a hand from above gets only so far down a tall thing
    no_pad = dict(ok=False, why=(f"Coming from above, the fingers reach {reach*1000:g} mm down this {top*1000:.0f} mm tall thing, and up there "
                                 f"it has no two opposite faces with room for the {w*1000:g} by {h*1000:g} mm pads. A hand that reaches further down can take it." if short
                                 else f"No pair of faces has room for both {w*1000:g} by {h*1000:g} mm pads on this {top*1000:.1f} mm tall object."))
    if top < h - _EPS:
        return no_pad
    if low > high + _EPS:
        return dict(ok=False, why=f"The fingers reach only {reach*1000:g} mm below the top, "
                    f"less than half the {h*1000:g} mm pad height.")
    heights, iz = _samples(low, high, h / 2, top / 2)
    # Just inside the ends, so a horizontal cap never hides a side.
    sections = _sections(tri, np.clip(heights, _EPS, top - _EPS))
    wide, slope = 0., np.inf
    candidates = []
    for yaw in _angles(tri):
        axis = np.array([np.cos(yaw), np.sin(yaw)])
        side = np.array([-axis[1], axis[0]])
        extent = _project(v, side)
        left, right = extent.min() + w / 2, extent.max() - w / 2
        if left > right + _EPS:
            continue
        grid, iu = _samples(left, right, w / 2, 0.)
        depth = _depths(sections, axis, side, grid, len(heights))

        # Check the centre, edge midpoints and corners of each pad. Estimate
        # tilt over the pad, rather than trusting a single scanned triangle.
        patch = depth[:, iz[:, None, :, None], iu[None, :, None, :]]
        i, j = np.where(np.isfinite(patch).all(axis=(0, 3, 4)))
        if not i.size:
            continue
        p = patch[:, i, j]
        d = p[:, :, 1, 1]
        span = d.sum(0)
        du = (p[:, :, 1, 2] - p[:, :, 1, 0]) / w
        dz = (p[:, :, 2, 1] - p[:, :, 0, 1]) / h
        tilt = np.hypot(du, dz)
        worst = tilt.max(0)
        # A rounded side may recede at the corners, but a step or a
        # disconnected surface there cannot count as part of the same face.
        plane = (d[:, :, None, None] + du[:, :, None, None] * np.array([-w/2, 0, w/2])
                 + dz[:, :, None, None] * np.array([-h/2, 0, h/2])[:, None])
        covered = (np.abs(p - plane).max(axis=(0, 2, 3)) <= min(w, h) / 4 + _EPS) & (span > _EPS)
        if not covered.any():
            continue
        slope = min(slope, worst[covered].min())
        flat = covered & (worst <= friction + _EPS)
        protrusion = (p.max(axis=(2, 3)) - d).max(0)
        fits = flat & (protrusion <= room + _EPS)
        if not fits.any():
            continue
        z, u = heights[iz[i, 1]], grid[iu[j, 1]]
        wide = max(wide, span[fits].max())
        usable = fits & (span >= least - _EPS)
        if not usable.any():
            continue

        # A bulge above the grip only needs to pass between the open pads.
        # With a fixed midpoint the larger side sets the required half-gap.
        above = np.maximum.accumulate(depth[:, ::-1], axis=1)[:, ::-1]
        over = above[:, iz[i, 0, None], iu[j]].max(2) - d
        radius = span / 2 + over.max(0)
        shortfall = np.maximum(0, 2*radius + room - opening - _EPS)
        for k in np.flatnonzero(usable):
            rank = (shortfall[k], abs(u[k]), abs(z[k] - top/2), round(float(worst[k]), 8), span[k])
            candidates.append((rank, yaw, axis, side, u[k], z[k], d[:, k].copy(),
                               radius[k], du[:, k], dz[:, k]))

    projections = {}
    best_needed = np.inf
    for rank, yaw, axis, side, u, z, d, radius, du, dz in sorted(candidates, key=lambda c: c[0]):
        # The sampled opening is a lower bound. Stop once even that is
        # worse than the best failed approach checked against the mesh.
        if 2*radius + room >= best_needed:
            break
        if yaw not in projections:
            projections[yaw] = _project(v, axis), _project(v, side), v[:, 2]
        mid = (d[1] - d[0]) / 2
        radius = _clearance(projections[yaw], faces, u, w/2, z - h/2, mid, radius)
        at = tuple(map(float, xy + side * u + axis * mid))
        width = d.sum()
        needed = 2*radius + room
        if needed > opening + _EPS:
            if needed < best_needed:
                best_needed = needed
                missed = dict(ok=False, yaw=float(yaw), at=at, z=float(z), width=float(width))
            continue
        # Angle between one outward normal and the reverse of the other.
        normals = np.array([[-1., 1.], -du, -dz])
        normals /= np.linalg.norm(normals, axis=0)
        lean = np.degrees(np.arccos(np.clip(-normals[:, 0] @ normals[:, 1], -1, 1)))
        return dict(ok=True, yaw=float(yaw), at=at, z=float(z),
                    width=float(width), off=float(abs(u)), lean=float(lean),
                    why=f"Taken across {width*1000:.1f} mm, {z*1000:.1f} mm above the table, "
                        f"{abs(u)*1000:.1f} mm from the centre of mass.")

    if np.isfinite(best_needed):
        wider = " and wider above the grip" if missed["width"] + room <= opening + _EPS else ""
        missed["why"] = (f"The object is {missed['width']*1000:.1f} mm across at {missed['z']*1000:.1f} mm "
                         f"up{wider}, so it needs {best_needed*1000:.1f} mm with {room*1000:g} mm "
                         f"to spare but the fingers open only {opening*1000:g} mm.")
        return missed
    if wide > 0 and wide < least - _EPS:
        why = (f"The widest usable faces are {wide*1000:.1f} mm apart, "
               f"but the fingers close only to {least*1000:g} mm.")
    elif np.isfinite(slope) and slope > friction:
        why = (f"The faces are too slanted to hold at friction {friction:g}, "
               f"needing at least {slope:.2f}.")
    else:
        return no_pad
    return dict(ok=False, why=why)
