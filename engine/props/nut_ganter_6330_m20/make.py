"""python -m engine.props.nut_ganter_6330_m20.make. DIN 6330-M20-B from the sizes in Ganter's drawing. The round end, which goes on first, is down."""
from pathlib import Path

import numpy as np

from .._thread import grid, note, ridge, ring, weigh
from .._ycb import save

HERE = Path(__file__).parent
FLATS, HIGH, MOUTH, BALL = 30, 30, 22, 27       # across the flats, height m, opening d2, radius r: the drawing
MAJOR, MINOR, PITCH = 20, 17.294, 2.5           # ISO coarse thread M20, internal
half, low = FLATS / 2, -HIGH / 2
corner = lambda a: half / np.cos(a % (np.pi / 3) - np.pi / 6)       # corners at 0, 60 ... degrees, flats between them
over = np.sqrt(BALL ** 2 - (MOUTH / 2) ** 2)
ball = lambda r: low + over - np.sqrt(BALL ** 2 - r ** 2)           # the round end's height at this radius
deep = (MOUTH - MINOR) / 2                                          # the opening's cone, at 45 degrees


def nut():
    rows = [ring(MOUTH / 2, low), ring(13, ball(13)), ring(corner, lambda a: ball(corner(a)))]
    rows += [ring(corner, lambda a: -low - (corner(a) - 14.25) * np.tan(np.pi / 6)), ring(14.25, -low), ring(MAJOR / 2 + 0.6, -low)]
    z = np.arange(-low - 2, low + deep, -PITCH / 4)
    rows += [ring(ridge(MINOR / 2, MAJOR / 2, PITCH, h), h) for h in z]
    rows.append(ring(MINOR / 2, low + deep))
    return grid(rows)


def touch():
    """Twelve sectors, each in two convex pieces: round the bore and round its wide opening. Their flat inner sides touch the circle from outside."""
    out, wide = [], np.pi / 12
    for k in range(12):
        a = np.array([k, k + 0.5, k + 1]) * np.pi / 6
        at = lambda r, z: np.column_stack((r * np.cos(a), r * np.sin(a), np.broadcast_to(z, 3)))
        bore, mouth = np.full(3, MINOR / 2) / np.cos(a - a[1]), np.full(3, MOUTH / 2) / np.cos(a - a[1])
        step = low + deep
        out.append(("bore", np.vstack((at(bore, step), at(bore, -low), at(corner(a), step), at(corner(a), -low - (corner(a) - 14.25) * np.tan(np.pi / 6)), at(np.full(3, 14.25), -low)))))
        out.append(("mouth", np.vstack((at(mouth, low), at(bore, step), at(corner(a), np.minimum(ball(corner(a)), step)), at(np.full(3, 13.0), ball(13.0)), at(corner(a), step)))))
    return out


if __name__ == "__main__":
    v, f = nut()
    mass, com, inertia = weigh([(v, f)])
    save(HERE, dict(nut_v=(v / 1000).astype("f4"), nut_f=f.astype("i4")), [(k, p / 1000) for k, p in touch()])
    note(HERE, "nut", mass, com, inertia)
    print("faces", len(f), "across the corners", round(2 * corner(np.array([0.0]))[0], 2))
