"""Build from the MIT-licensed Adafruit STEP. Run with the engine Python.

Set FREECAD_PYTHON and FREECAD_LIB for the CAD reader if FreeCAD is installed
elsewhere. Only that subprocess needs FreeCAD's Part and MeshPart modules.
"""
import json
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent
NAMES = ("button", "stem", "surround", "case", "plunger", "pin_a", "pin_b")
# Relative densities in g/cm³, not factory specifications. The switch case
# is a filled envelope in the STEP, so this is an effective density.
DENSITY = [1.18, 1.18, 1.18, 1.20, 1.18, 8.5, 8.5]
GROUPS = {"cap": [0, 1, 4], "shell": [2, 3, 5, 6]}
PANEL = 3.0  # from the CAD rim to its flat bearing surface, mm


def read_step():
    import FreeCAD
    import MeshPart
    import Part

    solids = Part.read(str(HERE / "471.step")).Solids
    assert len(solids) == len(NAMES)
    rows = []
    for solid in solids:
        assert solid.isValid()
        m = MeshPart.meshFromShape(Shape=solid, LinearDeflection=0.06,
                                    AngularDeflection=0.45, Relative=False)
        points, faces = m.Topology
        rows.append(dict(points=[list(p) for p in points], faces=faces, volume=solid.Volume,
                         centre=list(solid.CenterOfMass), tensor=solid.MatrixOfInertia.A))
    # The stem already meets the microswitch plunger. The outer shell stops
    # the two retaining tabs before the stem would meet the switch case.
    for down in (2.24, 2.25, 2.26):
        cap = solids[0].copy()
        cap.translate(FreeCAD.Vector(0, 0, -down))
        gap = cap.distToShape(solids[2])[0]
        assert abs(gap - max(2.25 - down, 0)) < 1e-5
        assert (cap.common(solids[2]).Volume > 1e-6) == (down > 2.25)
    print(json.dumps(rows))


def cad():
    python = Path(os.getenv("FREECAD_PYTHON", "/Applications/FreeCAD.app/Contents/Resources/bin/python"))
    env = {**os.environ, "PYTHONPATH": os.getenv("FREECAD_LIB", str(python.parent.parent / "lib"))}
    output = subprocess.check_output([str(python), str(Path(__file__).resolve()), "--cad"], env=env)
    return json.loads(output.splitlines()[-1])


def combine(m, c, I):
    centre = np.average(c, weights=m, axis=0)
    offsets = c - centre
    shift = sum(w * ((d @ d) * np.eye(3) - np.outer(d, d)) for w, d in zip(m, offsets))
    return float(m.sum()), centre, I.sum(axis=0) + shift


def properties(rows):
    volume = np.array([p["volume"] for p in rows])
    m = volume * DENSITY
    m *= 0.012 / m.sum()
    c = (np.array([p["centre"] for p in rows]) + [0, 0, PANEL]) * 1e-3
    # Open Cascade gives the centroidal tensor at unit density, in mm^5.
    I = np.array([p["tensor"] for p in rows]).reshape(-1, 4, 4)[:, :3, :3]
    I *= (m / volume * 1e-6)[:, None, None]
    groups = {key: combine(m[idx], c[idx], I[idx]) for key, idx in GROUPS.items()}
    groups["whole"] = combine(m, c, I)
    for name, mass, v in zip(NAMES, m, volume):
        print(f"{name:10s} {v:10.3f} mm^3  {mass * 1000:.6f} g")
    for key, (mass, centre, inertia) in groups.items():
        assert np.linalg.eigvalsh(inertia).min() > 0
        print(key, "mass =", mass, "com =", centre.tolist())
        print("inertia =", inertia[np.triu_indices(3)][[0,3,5,1,2,4]].tolist())
    return groups


def visible(rows, indices):
    vertices, faces = [], []
    start = 0
    for i in indices:
        v = np.asarray(rows[i]["points"])
        vertices.append(v + [0, 0, PANEL])
        faces.append(np.asarray(rows[i]["faces"]) + start)
        start += len(v)
    return np.vstack(vertices), np.vstack(faces)


def rim():
    # The flange fillet has a 3 mm radius. The 12 flat inner walls are
    # tangent to the clearance bore. A single hull would cover the button.
    sectors = 12
    half = np.pi / sectors
    for j in range(sectors):
        middle = j * 2 * half
        points = []
        for side in (-1, 1):
            r = 12.65 / np.cos(half)
            a = middle + side * half
            for z in (0, PANEL):
                points.append([r * np.cos(a), r * np.sin(a), z])
        for a in np.linspace(middle - half, middle + half, 5):
            for b in np.linspace(0, np.pi / 2, 7):
                r = 13.95 + 3 * np.cos(b)
                points.append([r * np.cos(a), r * np.sin(a), 3 * np.sin(b)])
        yield np.array(points)


def build():
    rows = cad()
    props = properties(rows)
    import tomllib
    spec = tomllib.loads((HERE / "product.toml").read_text())
    for record in [*spec["part"], dict(spec["whole"], name="whole", mass=spec["mass_g"] / 1000)]:
        mass, centre, tensor = props[record["name"]]
        np.testing.assert_allclose(mass, record["mass"], atol=1e-10)
        np.testing.assert_allclose(centre, record["com"], atol=1e-10)
        np.testing.assert_allclose(tensor[np.triu_indices(3)][[0, 3, 5, 1, 2, 4]],
                                   record["inertia"], atol=1e-13, rtol=1e-6)
    out = {}
    for key, indices in GROUPS.items():
        v, f = visible(rows, indices)
        out[key + "_v"] = (v * 1e-3).astype("f4")
        out[key + "_f"] = f.astype("i4")
    assert sum(len(out[name + "_f"]) for name in GROUPS) < 10000
    # Cut at the bottom of the unbroken skirt. Deeper features inside the
    # panel are inaccessible to a finger and guided by the prismatic joint.
    v, _ = visible(rows, [0])
    # Complete the ring where the two hidden tabs carry the skirt lower.
    angles = np.arange(48) * (2 * np.pi / 48)
    bottom = np.column_stack((12.5 * np.cos(angles), 12.5 * np.sin(angles),
                              np.full(len(angles), PANEL - 2.45)))
    cap = np.vstack((v[v[:, 2] >= PANEL - 2.45001], bottom))
    assert abs(cap[:, 2].max() - 5.45) < 0.01
    assert np.linalg.norm(cap[:, :2], axis=1).max() <= 12.5001
    pieces = [("cap", cap)] + [("shell", p) for p in rim()]
    volumes = []
    for i, (_, p) in enumerate(pieces):
        h = ConvexHull(p * 1e-3)
        out[f"touch_{i}"] = h.points[h.vertices]
        volumes.append(h.volume)
    out["touch_names"] = np.array([k for k, _ in pieces])
    out["touch_volumes"] = np.array(volumes)
    np.savez_compressed(HERE / "shape.npz", **out)
    print("triangles:", {k: len(out[k + "_f"]) for k in GROUPS})
    return props


if __name__ == "__main__":
    if sys.argv[1:] == ["--cad"]:
        read_step()
    else:
        import numpy as np
        from scipy.spatial import ConvexHull
        build()
