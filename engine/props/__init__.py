"""Real products for the jobs. A folder each: product.toml says what it is, where every number comes from and how it is used;
shape.npz holds what is seen and the simple pieces that are touched. A job names the product, and nothing about it stands in the job."""
import tomllib
from functools import cache
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).parent
MESH, CYL = mujoco.mjtGeom.mjGEOM_MESH, mujoco.mjtGeom.mjGEOM_CYLINDER
TOUCH = dict(condim=4, priority=2, solref=(0.004, 1), solimp=(0.95, 0.99, 0.001, 0.5, 2))      # a block's contact settings (tasks/base.py box)
NOTHING = dict(rgba=(0, 0, 0, 0), group=3)
NO_TWIST = 0.00001      # m. How far a touch resists turning on the spot: as good as not at all. It was 10 mm for everything, and nobody had measured it. Things lie in
                        # the fingers and on the table at points far apart, and hold by them
SOME_TWIST = 0.0006     # m. For what touches in too few points to be held: the clamp's handles, the table's knife, a shape somebody uploads. An estimate


@cache
def product(name):
    return tomllib.loads((HERE / name / "product.toml").read_text())


@cache
def shape(name):
    with np.load(HERE / name / "shape.npz") as f:
        return {k: f[k] for k in f.files}


def show(spec, body, name, pos=(0, 0, 0), only=None):
    """What people see. It touches nothing and weighs nothing."""
    a = shape(name)
    for part in product(name)["part"]:
        if only and part["name"] not in only:
            continue
        key = f"prop_{name}_{part['name']}"
        if not any(m.name == key for m in spec.meshes):
            seen = spec.add_mesh(name=key, uservert=a[part["name"] + "_v"].reshape(-1).astype(float), userface=a[part["name"] + "_f"].reshape(-1))
            seen.inertia = mujoco.mjtMeshInertia.mjMESH_INERTIA_SHELL
            spec.add_material(name=key, rgba=(*part["colour"], 1), specular=part["shine"], shininess=part["shine"])
        body.add_geom(type=MESH, meshname=key, material=key, contype=0, conaffinity=0, group=0, mass=0, pos=pos)


def put(spec, body, name, mass=None, friction=1.0, twist=NO_TWIST):
    """The whole thing on a loose body. mass: {part: kg} where a setting of the job says something else than the product.
    Each part keeps its own weight, so the balance and the swing are the product's. A piece is called <name>_<kind>_<number>."""
    a, given = shape(name), mass or {}
    show(spec, body, name)
    kinds, volumes = a["touch_names"].tolist(), a["touch_volumes"]
    for part in product(name)["part"]:
        kg = given.get(part["name"], part["mass"])
        mine = [i for i, k in enumerate(kinds) if k in part.get("touch", ())]
        for i in mine:
            spec.add_mesh(name=f"touch_{name}_{i}", uservert=a[f"touch_{i}"].reshape(-1))
            body.add_geom(name=f"{name}_{kinds[i]}_{i}", type=MESH, meshname=f"touch_{name}_{i}", mass=kg * volumes[i] / volumes[mine].sum(), friction=(friction, twist, 0.001), **NOTHING, **TOUCH)
        if "cylinder" in part:
            along = lambda low, high, r: dict(type=CYL, size=(r, (high - low) / 2, 0), pos=((low + high) / 2, 0, 0), quat=(0.7071068, 0, 0.7071068, 0))
            body.add_geom(name=f"{name}_{part['name']}", **along(*part["cylinder"]), mass=0 if "weight" in part else kg, friction=(friction, twist, 0.001), **NOTHING, **TOUCH)
            if "weight" in part:        # it is heavier in more places than it can be touched in
                body.add_geom(**along(*part["weight"]), mass=kg, contype=0, conaffinity=0, **NOTHING)


def fit(spec, body, name, part=None, friction=1.0, twist=NO_TWIST):
    """One part of a product on a body of its own, for things that move against each other; without a part, the whole product as one
    piece. What is seen, what is touched, and weight, middle and inertia from its file."""
    a, rows = shape(name), [p for p in product(name)["part"] if part in (None, p["name"])]
    show(spec, body, name, only=[p["name"] for p in rows])
    row = rows[0] if part else dict(product(name)["whole"], mass=product(name)["mass_g"] / 1000)
    for i, kind in enumerate(a["touch_names"].tolist()):
        if any(kind in p.get("touch", ()) for p in rows):
            spec.add_mesh(name=f"touch_{name}_{i}", uservert=a[f"touch_{i}"].reshape(-1))
            body.add_geom(name=f"{name}_{kind}_{i}", type=MESH, meshname=f"touch_{name}_{i}", mass=0, friction=(friction, twist, 0.001), **NOTHING, **TOUCH)
    body.mass, body.ipos, body.fullinertia, body.explicitinertial = row["mass"], row["com"], row["inertia"], True


def card(name):
    """What the page says about a real product: what it is, who makes it, its number and where it can be looked up."""
    p = product(name)
    return dict(name=name, thing=p["thing"], maker=p["maker"], product=p["product"], part_number=p["part_number"], page=p["page"], built=p["built"], credit=p["credit"], licence=p["licence"],
                guess=p.get("basis", {}).get("guess", []), here=p.get("basis", {}).get("here", []))      # here: how it differs in Jig, "The nail can't bend."


def view(key):
    """One part as people see it, for the page: "button_adafruit_471_cap". A KeyError if there is none."""
    from ..run import packed
    for folder in HERE.iterdir():
        if key.startswith(folder.name + "_") and (folder / "product.toml").exists():
            part = key[len(folder.name) + 1:]
            if any(p["name"] == part for p in product(folder.name)["part"]):
                spec = mujoco.MjSpec()
                show(spec, spec.worldbody, folder.name, only=(part,))
                return packed(spec.compile())
    raise KeyError(key)
