"""python -m engine.props.plate_ycb_029.make /path/to/029_plate/google_16k/textured.obj"""
from pathlib import Path
import sys
import tomllib

import numpy as np

from .._sections import corners, slice_plane, wedge
from .._sheet import lathe, report
from .._ycb import read, save, thin

HERE = Path(__file__).parent
# Radius, axial height in mm, through the middle of the rolled sheet.
SHEET = [(0, -1.1), (79, -1.1), (84, 0), (88, 2.6), (91, 6.6), (94, 10.6),
         (98, 12.6), (115, 18), (125, 20.5), (129, 19.6)]


def upright(v):
    """Dish facing -y, standing on its circular edge."""
    return v[..., [0, 2, 1]] * [1, -1, 1]


def build(path):
    v, f = read(path)
    v *= 1000
    shift = (v.min(0) + v.max(0)) / 2
    v -= shift
    vertices, faces = thin(upright(v) / 1000, f, target=6200)
    pieces, middle = [], []
    # Each cut follows the foot, shoulder, lip or rolled edge. The foot
    # needs its own pieces to leave the underside clear between the prongs.
    step = 2 * np.pi / 48
    for i in range(48):
        angle = i * step
        part = wedge(v[f], angle - step / 2, angle + step / 2)
        direction = np.array([np.cos(angle), np.sin(angle), 0])
        for r in (48, 72, 81, 88, 95, 122, 126, 128):
            patch = corners(slice_plane(part, -direction, -r))
            if r == 48:
                middle.append(patch)
            else:
                pieces.append(("plate", upright(patch) / 1000))
            part = slice_plane(part, direction, r)
        pieces.append(("plate", upright(corners(part)) / 1000))
    pieces.append(("plate", upright(np.vstack(middle)) / 1000))
    save(HERE, dict(plate_v=vertices, plate_f=faces, scan_v=(upright(v) / 1000).astype("f"),
                    scan_f=f.astype("i")), pieces)
    mass = tomllib.loads((HERE / "product.toml").read_text())["part"][0]["mass"]
    report(mass, [(upright(lathe(SHEET) - [0, 0, shift[2]]), 1)], upright(v[f]))


if __name__ == "__main__":
    build(sys.argv[1])
