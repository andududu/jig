"""python -m engine.props.bolt_ganter_787_m20.make. DIN 787-22-M20-80 from the sizes in Ganter's drawing, standing on its head. Its free end is the origin."""
from pathlib import Path

import numpy as np

from .._thread import block, grid, join, note, ridge, ring, weigh

HERE = Path(__file__).parent
LONG, THREAD, HEAD, THICK, SLOT = 80, 55, 35, 14, 22        # l, b, e, k, a: the drawing
MAJOR, MINOR, PITCH = 20, 16.933, 2.5                       # ISO coarse thread M20, external
NECK = 12           # how high the square part under the thread is: read off the drawing, in the slot and out of sight


def bolt():
    step = PITCH / 4
    rows = [ring(MAJOR / 2, -LONG + NECK, 36), ring(MAJOR / 2, -THREAD - 0.5, 36)]
    for z in np.arange(-THREAD, -1e-9, step):
        end = MINOR / 2 - z        # the end is turned off at 45 degrees
        rows.append(ring(lambda a, z=z, end=end: np.minimum(ridge(MINOR / 2, MAJOR / 2, PITCH, z)(a), end), z, 36))
    rows.append(ring(MINOR / 2 - 0.2, 0, 36))
    return [grid(rows, around=False), block(SLOT / 2, SLOT / 2, -LONG, -LONG + NECK), block(HEAD / 2, HEAD / 2, -LONG - THICK, -LONG)]


if __name__ == "__main__":
    bodies = bolt()
    v, f = join(bodies)
    mass, com, inertia = weigh(bodies)
    np.savez_compressed(HERE / "shape.npz", bolt_v=(v / 1000).astype("f4"), bolt_f=f.astype("i4"))
    note(HERE, "bolt", mass, com, inertia)
    print("faces", len(f), "size", np.ptp(v, axis=0).round(2).tolist())
