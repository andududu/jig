"""Survey the table from above, then remember the targets while the arm blocks the view."""
from collections import defaultdict
from typing import NamedTuple

import mujoco
import numpy as np

from ..eyes import SIZE, calibration
from .base import Move, Scripted


class Face(NamedTuple):
    """Measurements in metres, relative to the part and the table."""
    colour: str
    width: float
    height: float
    top: float
    centre: float
    dx: float = 0
    dy: float = 0
    fill: float = 0.6


def face(model, name):
    """Find a distinctive painted region. Only use dimensions within this one part."""
    from ..tasks.base import BLUE, ORANGE, WOOD

    paints = {"orange": ORANGE, "blue": BLUE, "wood": WOOD, "yellow": (1, 0.81, 0.17, 1)}
    bounds = defaultdict(list)
    bottom = 0
    for g in np.flatnonzero(model.geom_bodyid == model.body(name).id):
        # Shape offsets in the part's own frame. No body poses or simulation state.
        offset = model.geom_pos[g]
        rotation = np.empty(9)
        mujoco.mju_quat2Mat(rotation, model.geom_quat[g])
        half = abs(rotation.reshape(3, 3)) @ model.geom_aabb[g, 3:]
        bottom = min(bottom, offset[2] - half[2])
        for colour, paint in paints.items():
            if np.allclose(model.geom_rgba[g], paint):
                bounds[colour].append((offset - half, offset + half))

    if not bounds:
        return None
    # Use the handle of a tool, for instance, rather than its dark head.
    def area(boxes):
        return sum(np.prod((hi - lo)[:2]) for lo, hi in boxes)

    colour = max(bounds, key=lambda c: area(bounds[c]))
    boxes = bounds[colour]
    lo = np.min([a for a, b in boxes], axis=0)
    hi = np.max([b for a, b in boxes], axis=0)
    w, h = (hi - lo)[:2]
    dx, dy = (lo + hi)[:2] / 2
    # Thin rims surround a paler tray floor.
    fill = min(0.6, 0.5 * area(boxes) / (w * h))
    if name == "cup" and colour == "orange":
        # We see its full silhouette, including the shaded walls. Project
        # its centre at mid-height rather than treating it as a flat lid.
        return Face("shaded orange", w, h, -bottom, -bottom)
    return Face(colour, w, h, hi[2] - bottom, -bottom, dx, dy, fill)


def faces(task):
    # These two landmarks are mounted on moving subassemblies above the table.
    if task.MOVES == "button":
        from ..tasks.button import USE      # the product's own file: how wide its cap is and how far it stands above the plate
        plate = float(task.usual()["button"][2])
        return {"button": Face("light blue", 2 * USE["radius"], 2 * USE["radius"], plate + USE["top"], plate)}
    if task.MOVES == "drawer":
        from ..tasks.drawer import HEIGHT, USE      # the product's own file: the bar's size and how far it stands off the front
        half, along, up = USE["grip_half_size"]
        return {"handle": Face("black bar", 2 * half, 2 * along, HEIGHT + up, HEIGHT)}

    # Rebuild just the parts with their design settings, without the run's
    # shift, knock, sensor errors, arm or physics state.
    design = getattr(task, "KIND", type(task))({key: task.s[key] for key, *_ in task.FIELDS})
    spec = mujoco.MjSpec()
    spec.compiler.degree = False
    design.spec = spec
    design.build(spec.worldbody)
    model = spec.compile()
    objects = {name: face(model, name) for name in design.usual()}
    if {"fork", "knife"} <= objects.keys():
        # Both blue handles look alike from above. Match them together, as
        # before, using their mean silhouette from the unshifted product files.
        from .. import props
        from ..tasks.table import PRODUCT, USE, surface
        handles = [props.shape(PRODUCT[key])["handle_v"] for key in ("fork", "knife")]
        lo = np.mean([v.min(0) for v in handles], axis=0)
        hi = np.mean([v.max(0) for v in handles], axis=0)
        z = np.mean([USE[key]["grip_height"] for key in ("fork", "knife")])
        objects["fork"] = objects["knife"] = Face("blue", *(hi - lo)[:2], hi[2] + z, z, *((hi + lo)[:2] / 2))
        # The mug with its handle, as its outline from above. Seen at half its height, like the cup.
        lo, hi = (f(surface("mug"), axis=0) for f in (np.min, np.max))
        objects["mug"] = Face("shaded orange", *(hi - lo)[:2], (hi - lo)[2] / 2, USE["mug"]["base"], *((hi + lo)[:2] / 2))
    return objects if all(objects.values()) else {}


def patches(rgb):
    """Keep the lit faces, except on a hollow cup where we need the shaded sides."""
    import cv2
    r, g, b = rgb.astype(np.int16).transpose(2, 0, 1)
    masks = {"yellow": (r-g > 12) & (g-b > 55) & (b > 49),
             "shaded orange": (r > g) & (g > b) & (r-b > 2),
             "wood": (r-g > 13) & (r-g < 28) & (g-b > 16) & (g-b < 35) & (b > 75),
             "orange": (r-g > 40) & (g-b > 22) & (b > 49),
             "blue": (b-g > 30) & (g-r > 20),
             "light blue": (g-r > 22) & (b-r > 30) & (b-g < 40) & (2 * (g-r) > b-r)}      # the arcade button's cap, green nearly as strong as blue, in dim light too
    return {k: cv2.connectedComponentsWithStats(mask.astype('uint8'))[2][1:]
            for k, mask in masks.items()}


def centre_of_face(rgb, x, y, w, h, colour):
    """Partially coloured edge pixels matter for the tight fit of the peg."""
    u, v = x + w/2, y + h/2
    if x < 1 or y < 1 or x+w >= SIZE[1] or y+h >= SIZE[0]:
        return u, v
    crop = rgb[y-1:y+h+1, x-1:x+w+1].astype(float)
    contrast = crop[:, :, 0] - crop[:, :, 2]
    if colour in ("blue", "light blue"):
        contrast *= -1
    # Only the outside edges count. Interior holes and shadows would skew a centroid.
    def correction(lines):
        profile = lines[2:-2].mean(axis=0)
        coverage = np.clip(profile / max(profile.max(), 1), 0, 1)
        return (coverage[-2:].sum() - coverage[:2].sum()) / 2
    return u + correction(contrast), v + correction(contrast.T)


def black_bar(rgb, w, h):
    """The drawer's black handle from above: a bracket on the left of the dark strip that the front's shadow side makes. The bar is what stands out
    furthest. w and h: how large it should look, in pixels. Returns its middle and size, or None."""
    import cv2
    grey = rgb.astype(float).mean(axis=2)
    dark = grey < 0.5 * np.median(grey)         # the table fills most of the picture, so this goes with the light
    best = None
    for x, y, width, height, area in cv2.connectedComponentsWithStats(dark.astype("uint8"), connectivity=8)[2][1:]:
        if x < 3 or not 0.4 * h < width < h or not 2.4 * h < height < 4.4 * h:
            continue        # the arm's dark parts are other shapes, or touch the edge of the picture
        rows = np.flatnonzero(dark[y:y+height, x:x+max(2, round(w))].any(axis=1)) + y
        long = rows[-1] - rows[0] + 1
        error = abs(long / h - 1)
        if error < 0.35 and len(rows) > 0.8 * long and (best is None or error < best[0]):
            # Where the edge lies within a pixel: how dark the last light pixel already is, along the bar.
            line = grey[rows[0]+2:rows[-1]-1, x-3:x+3].mean(axis=0)
            light, black = line[0], line.min()
            edge = x - (light - line[2]) / max(light - black, 1)
            best = error, edge + w / 2, (rows[0] + rows[-1] + 1) / 2, w, long
    return best and best[1:]


def locate(rgb, objects, lens):
    origin, rotation, focal = lens
    regions = patches(rgb)
    places, points = {}, {}
    groups = defaultdict(list)
    for name, shape in objects.items():
        groups[shape].append(name)
    for shape, names in groups.items():
        colour, w, h, top, centre, dx, dy, fill = shape
        scale = focal / (origin[2] - top)
        if colour == "black bar":
            found = black_bar(rgb, scale * w, scale * h)
            if found:
                u, v = found[:2]
                points[names[0]] = (u - 0.5, v - 0.5)
                ray = rotation @ [u - SIZE[1]/2, SIZE[0]/2 - v, -focal]
                p = origin + ray * ((top - origin[2]) / ray[2])
                places[names[0]] = np.array([p[0], p[1], centre])
            continue
        matches = []
        for x, y, width, height, area in regions[colour]:
            expected_w, expected_h = scale*w, scale*h
            if colour == "shaded orange":
                # The visible side adds the projected distance from base to rim.
                fraction = 2 * top / (origin[2] - top)
                expected_w += fraction * abs(x + width/2 - SIZE[1]/2)
                expected_h += fraction * abs(y + height/2 - SIZE[0]/2)
            error = abs(width / expected_w - 1) + abs(height / expected_h - 1)
            if error < 0.45 and area >= fill * width * height:
                matches.append((error, x, y, width, height))
        if len(matches) < len(names):
            continue
        # Equal-coloured blocks keep their left-to-right order as one slides sideways.
        order = ("block3", "block2", "block1", "block5", "block4")
        if len(names) > 1 and all(n in order for n in names):
            names.sort(key=order.index)
        chosen = sorted(matches)[:len(names)]
        if set(names) == {"fork", "knife"}:
            # The two blue handles look alike. The fork starts above the knife.
            names = ["fork", "knife"]
            chosen.sort(key=lambda m: m[2])
        else:
            chosen.sort(key=lambda m: m[1])
        for name, (_, x, y, width, height) in zip(names, chosen):
            u, v = x + width/2, y + height/2
            if name in ("peg", "hole", "button"):       # the cap is 8 pixels wide: half a pixel is 1.5 mm
                u, v = centre_of_face(rgb, x, y, width, height, colour)
            points[name] = (u - 0.5, v - 0.5)
            ray = rotation @ [u - SIZE[1]/2, SIZE[0]/2 - v, -focal]
            p = origin + ray * ((top - origin[2]) / ray[2])
            places[name] = np.array([p[0] - dx, p[1] - dy, centre])
    if "handle" in places:
        # The bar stands in front of the closed drawer, as far as its maker says.
        from ..tasks.drawer import FRONT, HEIGHT, USE
        places["drawer"] = places["handle"] - [FRONT - 0.008 + USE["grip"][0], 0, HEIGHT]
    return places, points


def marked(rgb, points):
    import cv2
    image = rgb.copy()
    for x, y in points.values():
        for width, ink in [(3, 0), (1, 255)]:
            cv2.drawMarker(image, (round(x), round(y)), (ink,)*3, cv2.MARKER_CROSS, 13, width)
    return image


class Camera(Scripted):
    JOBS = ("tray", "stack", "peg", "button", "drawer", "sort", "push", "table", "wipe")
    ORDER = 40
    name = "Script with camera"
    ONCE = True
    about = "Finds the parts by colour in pictures from above, waits until they look steady, then reaches without looking again. No trained model. It knows each part's colour and size, and isn't told where anything is."

    def __init__(self, task, usual, **told):
        super().__init__(task, {}, **told)
        self.objects = faces(task)
        self.lens = calibration()
        self.next_photo, self.still_since = 0.0, None
        self.log.append((0.0, "Move aside for the camera"))

    def places(self, now):
        return self.first

    def act(self, now):
        if self.first is not None:
            return super().act(now)
        park = np.array([0.33, 0, 0.30])
        if now.t >= self.next_photo and not self.done:
            self.next_photo = now.t + 0.2
            rgb = now.photo("top")
            places, points = locate(rgb, self.objects, self.lens)
            labels = [f"{n} tray" if n in ("orange", "blue") else n for n in points]
            self.notes = [("Overhead view · crosses mark " + (", ".join(labels) or "no parts"), marked(rgb, points))]
            complete = self.objects and points.keys() == self.objects.keys()
            if not complete or now.t < 0.4:
                self.still_since = None
            elif self.still_since is None or any(np.linalg.norm(p - self.belief[k]) > 0.003 for k, p in places.items()):
                self.still_since = now.t
            elif now.t - self.still_since >= 0.4:
                # Seed Scripted with the survey so it never takes a sensor reading.
                self.first, self.hold, self.since = places, now.hand.copy(), now.t
                self.log.append((now.t, self.steps[0].name))
                return super().act(now)
            self.belief = places
            if now.t > 2:
                self.failure = "The camera could not find a steady view of all the parts."
                self.done = True
                self.log.append((now.t, "Could not find all the parts"))
        return Move(park)
