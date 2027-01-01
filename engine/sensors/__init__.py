"""Sensors from a catalogue of real products: a wrist force sensor between flange and hand, a camera on the hand.

A product's numbers are its maker's, each with the page it was read on and the maker's words (force.json, cameras.json,
collected from the makers' data sheets). `jig` in an entry holds the few numbers the simulation
uses, copied from the entry. Where a maker publishes no figure the simulation adds nothing of its own and the run says so. MuJoCo only: the other simulators hand out positions, not the load in a joint.
"""
import json
from pathlib import Path

import mujoco
import numpy as np

HERE = Path(__file__).parent


def _load():
    out = {}
    for name in ("force", "cameras"):
        path = HERE / f"{name}.json"
        if path.exists():
            for row in json.loads(path.read_text()):
                out[row["key"]] = row
    return out


CATALOGUE = _load()


def problem(body, sim, keys, bodies):
    """Why this body cannot carry these sensors, in a plain sentence, or None."""
    if not isinstance(keys, list) or not all(isinstance(k, str) for k in keys):
        return "sensors takes a list of product names, like [\"robotiq_ft300s\"]."
    for k in keys:
        if k not in CATALOGUE:
            return f"There is no sensor called {k}. There are: {', '.join(sorted(CATALOGUE))}."
    kinds = [CATALOGUE[k]["sort"] for k in keys]
    if len(set(kinds)) < len(kinds):
        return "One force sensor and one camera at most."
    if sim != "mujoco":
        return "Sensors from the catalogue are available in MuJoCo only."
    row = bodies[body]
    for k in keys:
        own = CATALOGUE[k]["jig"].get("built_in")
        if own and row.get("arm") != own:
            return f"The {CATALOGUE[k]['maker']} {CATALOGUE[k]['model']} flange sensor is part of that arm. The {row['name']} does not have it."
    if "force" in kinds and ("mount" not in row or "setup" in row or "pair" in row):
        return (f"A wrist force sensor goes between the flange and a separate gripper. On the {row['name']} Jig cannot put one there yet.")


def puck(arm, site, product):
    """The force sensor's body, bolted to the flange at `site`; returns the site the hand is bolted to instead.
    Its height makes the tool that much longer and its mass turns with the wrist. Like every part of the arm its weight is
    carried by the arm's own controller."""
    jig = product["jig"]
    body = site.parent.add_body(name="ft_sensor", pos=site.pos, quat=site.quat)
    h = 0
    if jig["height_mm"]:        # a sensor built into the arm's own flange adds nothing
        h, r, kg = jig["height_mm"] / 1000, jig["diameter_mm"] / 2000, jig["weight_g"] / 1000
        # Half a millimetre of air at either face, so the flange and the hand's base do not press on it.
        body.add_geom(type=mujoco.mjtGeom.mjGEOM_CYLINDER, size=(r, h / 2 - 0.0005, 0), pos=(0, 0, h / 2), mass=kg, rgba=(0.16, 0.17, 0.19, 1))
    tool = body.add_body(name="ft_tool", pos=(0, 0, h))     # everything bolted to the sensor's tool side
    tool.add_site(name="ft", size=(0.001, 0, 0), rgba=(0, 0, 0, 0))
    for name, kind in (("ft_force", mujoco.mjtSensor.mjSENS_FORCE), ("ft_torque", mujoco.mjtSensor.mjSENS_TORQUE)):
        arm.add_sensor(name=name, type=kind, objtype=mujoco.mjtObj.mjOBJ_SITE, objname="ft")
    return tool.add_site(name="ft_mount", size=(0.001, 0, 0), rgba=(0, 0, 0, 0))


class Wrench:
    """What the wrist force sensor reports during a run: six numbers at the product's own rate, zeroed at the start as one
    zeroes the real sensor with the tool on, with the maker's noise where the maker states one, and held at the measuring
    range where the load goes beyond it. x, y, z are the sensor's own axes, z pointing out of the flange: a weight hanging
    from the tool reads +z, pressing the tool on the table reads -z."""
    COLUMNS = ("fx", "fy", "fz", "tx", "ty", "tz")

    def __init__(self, m, d, product, seed, dt):
        self.m, self.d, self.product = m, d, product
        jig = product["jig"]
        self.hz = min(jig["rate_hz"], round(1 / dt))        # no oftener than the simulation itself steps
        self.every, self.n = max(1, round(1 / (self.hz * dt))), 0
        self.adr = [m.sensor(n).adr[0] for n in ("r_ft_force", "r_ft_torque")]
        self.rng = np.random.default_rng(seed + 3_000_000)       # its own dice: a sensor changes nothing else in the run
        # noise: the maker's signal noise per axis, taken as one standard deviation. resolution: the step readings come in.
        self.noise, self.fine, self.top = (None if jig[k] is None else np.array(jig[k]) for k in ("noise", "resolution", "range"))
        self.zero = self.raw()
        self.now, self.rows, self.beyond = np.zeros(6), [], False

    def raw(self):
        # The load on the tool side: pulling the tool away from the flange is +z, pressing on it is -z.
        return -np.concatenate([self.d.sensordata[a:a + 3] for a in self.adr])

    def step(self, t):
        """After every step of the simulation."""
        self.n += 1
        if self.n % self.every:
            return
        w = self.raw() - self.zero
        if self.noise is not None:
            w = w + self.rng.normal(0, self.noise)
        if self.fine is not None:
            w = np.round(w / self.fine) * self.fine
        if self.top is not None and (abs(w) > self.top).any():
            self.beyond, w = True, np.clip(w, -self.top, self.top)
        self.now = w
        self.rows.append([round(t, 4), *(round(float(v), 4) for v in w)])

    def report(self, series):
        # Keep the earlier envelope (each axis may peak at a different time).
        samples = np.array(self.rows)[:, 1:] if self.rows else np.zeros((1, 6))
        most = np.abs(samples).max(0)
        force, torque = (np.linalg.norm(group, axis=1).max() for group in (samples[:, :3], samples[:, 3:]))
        out = dict(sensor=self.product["key"], hz=self.hz, zeroed=True, noise=self.noise is not None, steps=self.fine is not None, beyond_range=self.beyond,
                   peak=dict(force=round(float(force), 2), torque=round(float(torque), 3)),
                   most=dict(force=round(float(np.linalg.norm(most[:3])), 2), torque=round(float(np.linalg.norm(most[3:])), 3)))
        if series:
            out.update(columns=["t", *self.COLUMNS], rows=self.rows, units=dict(fx="N", fy="N", fz="N", tx="N m", ty="N m", tz="N m"))
        return out


class Depth:
    """What a depth camera from the catalogue makes of the true distances in its picture, in metres along its view; 0 where
    it has no answer. Nearer than the product's nearest distance in this mode: no answer, as on the real camera. No answer
    either where the picture shows nothing within 10 m.
    Noise: the maker gives one figure, the RMS error as a share of the distance at one tested distance (D405: at most 1 %
    at 0.5 m). A stereo pair's error grows with the square of the distance, so Jig takes the maker's figure at the maker's
    distance and scales it that way, nearer and further: 1 % at 0.5 m is 5 mm there and 0.8 mm at 0.2 m. That scaling is
    our rule, not the maker's figure. Each point of the picture gets its own error."""

    def __init__(self, product, seed):
        jig = product["jig"]
        self.nearest = None if jig["nearest_mm"] is None else jig["nearest_mm"] / 1000
        self.rms, self.tested = jig["rms_pct"], jig["tested_m"]
        self.rng = np.random.default_rng(seed + 4_000_000)

    def __call__(self, true):
        z = np.array(true, dtype=np.float32)
        gone = z > 10
        if self.nearest is not None:
            gone |= z < self.nearest
        if self.rms is not None:
            share = self.rms / 100 * (z / self.tested if self.tested else 1)
            z = z + self.rng.normal(0, 1, z.shape).astype(np.float32) * share * z
        z[gone] = 0
        return z


def shade(depth, far=0.6):
    """A depth picture for the page: near is light, `far` metres and beyond is dark, no answer is red."""
    grey = (235 - 200 * np.clip(depth / far, 0, 1)).astype(np.uint8)
    out = np.repeat(grey[:, :, None], 3, 2)
    out[depth == 0] = (190, 40, 40)
    return out


def about(row):
    """One line a person chooses a product by, made from the numbers the simulation uses."""
    jig, g = row["jig"], lambda v: f"{v:g}"
    if row["sort"] == "force":
        f, t = jig["range"][:3], jig["range"][3:]
        reach = (f"{g(f[0])} N" if len(set(f)) == 1 else f"{g(f[0])} N sideways and {g(f[2])} N along the axis") + f", {g(t[0])} N m" + (f" ({g(t[2])} N m around the axis)" if t[2] != t[0] else "")
        fine = (f"Noise {max(jig['noise'][:3]):.3g} N" + (" (our reading of the maker's figure)" if jig.get("noise_rule") else "") if jig["noise"]
                else f"Readings in steps of {g(round(jig['resolution'][2], 4))} N" if jig["resolution"] else "The maker states no noise, so none is added")
        body = "Built into the arm's flange, adds no length or weight" if not jig["height_mm"] else f"{g(jig['height_mm'])} mm long, {g(jig['weight_g'])} g"
        rate = f"{g(jig['rate_hz'])} readings a second" + (", of which the simulation takes 2000" if jig["rate_hz"] > 2000 else "")
        return f"Measures up to {reach}. {rate}. {fine}. {body}."
    near = "" if jig["nearest_mm"] is None else f"Depth from {g(jig['nearest_mm'])} mm. "
    return (f"{near}Sees {g(jig['fov_v_depth'])}° top to bottom in depth, {g(jig['fov_v_colour'])}° in colour. {jig['columns']} by {jig['rows']}, up to {g(jig['fps'])} pictures a second. "
            f"Depth is off by about {g(jig['rms_pct'])} % at {g(jig['tested_m'])} m. Its {g(jig['weight_g'])} g aren't added to the hand.")


def describe():
    """The catalogue for the page: per product its name, what sort it is, the numbers the simulation uses and where each was read."""
    out = {}
    for key, row in CATALOGUE.items():
        jig = {k: v for k, v in row["jig"].items() if k != "from"}
        sources = {}
        for name, path in row["jig"]["from"].items():
            got = row
            for part in path:
                got = got[part]
            first = got if "value" in got else next(iter(got.values()))
            sources[name] = dict(source=first.get("source"), where=first.get("where"), quote=first.get("quote"))
        twice = sum(r["model"] == row["model"] for r in CATALOGUE.values()) > 1       # one product in two picture sizes
        out[key] = dict(name=f"{row['maker']} {row['model']}" + (f", {jig['columns']} by {jig['rows']}" if twice else ""), sort=row["sort"], about=about(row), jig=jig, sources=sources)
    return out
