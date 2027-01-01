"""Vary the drawn scene once per run. Nothing here writes to the physics model or its state."""
import colorsys
import os

import mujoco
import numpy as np


def offset(rng, radius):
    """Uniform in a ball, so even a diagonal move stays within the limit."""
    direction = rng.normal(size=3)
    return direction * (radius * rng.random() ** (1/3) / np.linalg.norm(direction))


# For tests only: ENGINE_LOOK_ONLY=top varies just the top camera's place, ENGINE_LOOK_ONLY=light,colours just
# those, and so on (light, colours, top, front, wrist, top_close). Unset, a varied look varies everything.
ONLY = set(filter(None, os.environ.get("ENGINE_LOOK_ONLY", "").split(",")))


GREY = np.float32([0.5, 0.5, 0.5, 1])       # what MuJoCo gives a shape whose colour nobody set


class Appearance:
    def __init__(self, model, seed, distances):
        rng = np.random.default_rng(seed + 2_000_000)  # separate from both position sensor errors
        self.brightness = rng.uniform(0.75, 1.25)
        angle, azimuth = rng.uniform(0, np.pi / 12), rng.uniform(0, 2 * np.pi)
        self.light = np.array([np.sin(angle) * np.cos(azimuth), np.sin(angle) * np.sin(azimuth), -np.cos(angle)])

        # Work in the original camera's frame. On the wrist both offsets travel with the hand.
        self.mounts = {}
        for name, distance in distances.items():
            # A camera from the catalogue draws from its own numbers: with or without one, a seed gives the same colours and light.
            own = np.random.default_rng(seed + 5_000_000) if name == "carried" else rng
            # On the hand it aims only 125 mm away. Keep the angular change small there too.
            near = name in ("wrist", "carried")
            pos = offset(own, 0.005 if near else 0.015)
            target = offset(own, 0.003 if near else 0.010) - [0, 0, distance]
            forward = target - pos
            forward /= np.linalg.norm(forward)
            # Project the original up axis onto the new image plane, even looking straight down.
            up = [0, 1, 0] - forward[1] * forward
            self.mounts[name] = pos, forward, up / np.linalg.norm(up)

        # Keep all faces of one part together, including the walls and floor of the tray.
        self.colours = {}
        paint = {}
        for i, body in enumerate(model.geom_bodyid):
            if model.body(body).name.startswith("r_"):
                continue
            rgb, material = model.geom_rgba[i, :3], model.geom_matid[i]
            if material >= 0 and np.all(model.geom_rgba[i] == GREY):       # a real product's colour sits in its material, and MuJoCo draws that one
                rgb = model.mat_rgba[material, :3]
            if model.geom(i).name == "table":
                self.colours[i] = np.minimum(1, rgb * rng.uniform(0.9, 1.1))
            else:
                if body not in paint:
                    paint[body] = rng.uniform(-8, 8) / 360, rng.uniform(0.85, 1.15)
                turn, scale = paint[body]
                h, s, v = colorsys.rgb_to_hsv(*rgb)
                self.colours[i] = colorsys.hsv_to_rgb((h + turn) % 1, s, min(1, v * scale))

    def apply(self, scene, camera, axes):
        pos, forward, up = self.mounts[camera]
        for eye in scene.camera if not ONLY or camera in ONLY else ():
            eye.pos[:] += axes @ pos
            eye.forward[:] = axes @ forward
            eye.up[:] = axes @ up
        for light in scene.lights[:scene.nlight] if not ONLY or "light" in ONLY else ():
            light.ambient[:] *= self.brightness
            light.diffuse[:] *= self.brightness
            light.specular[:] *= self.brightness
            if light.headlight:
                light.dir[:] = axes @ self.light
        for geom in scene.geoms[:scene.ngeom] if not ONLY or "colours" in ONLY else ():
            if geom.objtype == mujoco.mjtObj.mjOBJ_GEOM and geom.objid in self.colours:
                geom.rgba[:3] = self.colours[geom.objid]
