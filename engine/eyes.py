"""The cameras. A picture is drawn only when a brain or a recorder asks for one."""
import base64
import struct
import zlib

import mujoco
import numpy as np

from .appearance import Appearance

# name: (where it is, how wide it sees top to bottom in degrees). Each looks at the middle of the work.
CAMERAS = {"top": ((0.45, 0.0, 1.25), 34), "front": ((1.25, 0.0, 0.55), 40)}
LOOKS_AT = (0.45, 0.0, 0.05)
CLOSE_TARGET = (0.464, 0.014, 0.05)
WRIST_SIDE, WRIST_HEIGHT, WRIST_BEYOND = 0.055, 0.070, 0.042
SIZE = (240, 320)       # rows, columns
REACH = {"top": 100, "front": 100, "top_close": 100, "wrist": 20, "carried": 20}       # how far a camera may be out of place, mm


def add_cameras(world):
    for name, (pos, fovy) in CAMERAS.items():
        world.add_camera(name=name, pos=pos, fovy=fovy, mode=mujoco.mjtCamLight.mjCAMLIGHT_TARGETBODY, targetbody="looks_at")

    # Use the diagonal of the image for the long path from block to tray.
    # Leave space around the tray when the hand rises above its far rim.
    pos = np.array(CAMERAS["top"][0])
    angle = np.radians(57.5)
    world.add_camera(name="top_close", pos=pos, fovy=27.5,
                     quat=orientation(pos - CLOSE_TARGET, [np.cos(angle), np.sin(angle), 0]))


def orientation(back, right):
    """MuJoCo looks down local -z, with +x to the right."""
    z = back / np.linalg.norm(back)
    y = np.cross(z, right)
    y /= np.linalg.norm(y)
    quat = np.empty(4)
    mujoco.mju_mat2Quat(quat, np.column_stack((np.cross(y, z), y, z)).ravel())
    return quat


CARRIED = "carried"     # the name of a camera from the sensor catalogue, mounted where the wrist camera is


def add_wrist(site, arm, name="wrist", fovy=68):
    """A fixed camera on the palm, relative to the site's grip frame."""
    rotation = np.empty(9)
    mujoco.mju_quat2Mat(rotation, site.quat / np.linalg.norm(site.quat))
    rotation = rotation.reshape(3, 3)
    # +z follows the fingers. Mount beside the palm, across the pinch axis.
    side = rotation[:, 1 if arm == "allegro" else 0]
    offset = WRIST_SIDE * side - WRIST_HEIGHT * rotation[:, 2]
    back = offset - WRIST_BEYOND * rotation[:, 2]
    site.parent.add_camera(name=name, pos=site.pos + offset, fovy=fovy,
                           quat=orientation(back, np.cross(rotation[:, 2], side)))


def moved(given):
    """Cameras that sit somewhere else than everybody thinks: {name: [right, up, back] in mm, along the camera's own picture, so
    on the wrist it travels with the hand}. It still points the same way. Zeros are left out."""
    out = {}
    for name, off in (given or {}).items():
        if name not in REACH:
            raise ValueError(f"There is no camera called {name}. There are: {', '.join(REACH)}.")
        if not isinstance(off, (list, tuple)) or len(off) != 3 or any(isinstance(v, bool) or not isinstance(v, (int, float)) or not abs(v) <= REACH[name] for v in off):
            raise ValueError(f"How far the {name} camera is out of place takes three numbers in mm: right, up and back in its picture, each at most {REACH[name]} either way.")
        if any(off):
            out[name] = [round(float(v), 2) for v in off]
    return out


class Eye:
    def __init__(self, m, d, look_seed=None, misplaced=None, carried=None, seed=0):
        """carried: a camera from the sensor catalogue on the hand. It has its own picture size, gives a new picture only as
        often as the product does, and, if it measures depth, answers depth()."""
        self.m, self.d, self.renderer = m, d, None
        self.clock, self.carried, self.kept, self.own = 0.0, carried, {}, None
        if carried:
            from . import sensors
            jig = carried["jig"]
            self.columns, self.rows, self.fps = jig["columns"], jig["rows"], jig["fps"]
            self.shown = 2 if self.columns > 640 else 1     # the page gets a large picture at half its size
            self.fovy = dict(colour=jig["fov_v_colour"], depth=jig["fov_v_depth"])      # the two can differ on one product
            self.noisy = sensors.Depth(carried, seed) if "depth" in carried else None
        self.off, self.used = {k: np.array(v) / 1000 for k, v in (misplaced or {}).items()}, set()
        self.look = None
        if look_seed is not None:
            distances = {k: np.linalg.norm(np.subtract(pos, LOOKS_AT)) for k, (pos, _) in CAMERAS.items()}
            distances["top_close"] = np.linalg.norm(np.subtract(CAMERAS["top"][0], CLOSE_TARGET))
            distances["wrist"] = np.hypot(WRIST_SIDE, WRIST_HEIGHT + WRIST_BEYOND)
            if carried:
                distances[CARRIED] = distances["wrist"]
            self.look = Appearance(m, look_seed, distances)

    def __call__(self, camera="top"):
        if camera == CARRIED:
            return self._carried("colour")
        if self.renderer is None:
            self.renderer = mujoco.Renderer(self.m, *SIZE)
        return self._draw(self.renderer, camera)

    def depth(self):
        """The carried depth camera's distances in metres, rows x columns, 0 where it has no answer."""
        if not self.carried or self.noisy is None:
            raise ValueError("This robot carries no depth camera. Choose one from the sensor catalogue.")
        return self._carried("depth")

    def where(self):
        """Where the carried camera is now and how it sees, as a robot knows it from its joints and the camera's mount:
        pos (metres), rot (columns: the picture's right, its up, and back along the view), and for colour and depth the
        focal length in pixels; rows, columns, fps."""
        if not self.carried:
            raise ValueError("This robot carries no camera from the sensor catalogue.")
        cam = self.d.cam(CARRIED)
        focal = {k: self.rows / (2 * np.tan(np.radians(v) / 2)) for k, v in self.fovy.items()}
        return dict(pos=cam.xpos.copy(), rot=cam.xmat.reshape(3, 3).copy(), focal=focal, rows=self.rows, columns=self.columns, fps=self.fps)

    def _carried(self, kind):
        if not self.carried:
            raise ValueError("This robot carries no camera from the sensor catalogue.")
        frame = int(self.clock * self.fps + 1e-6)       # a new picture only as often as the product gives one
        if self.kept.get(kind, (None,))[0] != frame:
            if self.own is None:
                self.own = mujoco.Renderer(self.m, self.rows, self.columns)
            self.m.cam_fovy[self.m.camera(CARRIED).id] = self.fovy[kind]
            if kind == "depth":
                self.own.enable_depth_rendering()
                picture = self.noisy(self._draw(self.own, CARRIED, plain=True))
                self.own.disable_depth_rendering()
            else:
                picture = self._draw(self.own, CARRIED)
            self.kept[kind] = frame, picture
        return self.kept[kind][1].copy()

    def _draw(self, renderer, camera, plain=False):
        if camera in ("wrist", CARRIED):
            # Hide the simulator's marker for the grip point in this view.
            option = mujoco.MjvOption()
            option.sitegroup[:] = 0
            renderer.update_scene(self.d, camera=camera, scene_option=option)
        else:
            renderer.update_scene(self.d, camera=camera)
        self.used.add(camera)
        if camera in self.off:
            for eye in renderer.scene.camera:
                eye.pos[:] += self.d.cam(camera).xmat.reshape(3, 3) @ self.off[camera]
        if self.look and not plain:
            self.look.apply(renderer.scene, camera, self.d.cam(camera).xmat.reshape(3, 3))
        return renderer.render().copy()


def png(picture):
    """A picture (rows x columns x 3, 0 to 255) as a PNG the page can show directly."""
    a = np.ascontiguousarray(picture, np.uint8)
    rows, columns = a.shape[:2]
    part = lambda kind, data: struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))
    raw = b"".join(b"\0" + a[r].tobytes() for r in range(rows))
    data = b"\x89PNG\r\n\x1a\n" + part(b"IHDR", struct.pack(">IIBBBBB", columns, rows, 8, 2, 0, 0, 0)) + part(b"IDAT", zlib.compress(raw, 6)) + part(b"IEND", b"")
    return "data:image/png;base64," + base64.b64encode(data).decode()


def calibration(camera="top"):
    """Solve the look-at rotation in a copy of the fixed rig, with no robot or task."""
    rig = mujoco.MjSpec()
    rig.worldbody.add_body(name="looks_at", pos=LOOKS_AT)
    add_cameras(rig.worldbody)
    model = rig.compile()
    data = mujoco.MjData(model)
    mujoco.mj_forward(model, data)
    cam = data.cam(camera)
    focal = SIZE[0] / (2 * np.tan(np.deg2rad(model.cam(camera).fovy[0]) / 2))
    return cam.xpos.copy(), cam.xmat.reshape(3, 3).copy(), focal
