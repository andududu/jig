"""Turn a run into a clip: an mp4, a small looping version and a still, with the job,
the brain and whether it passed alongside the action.

    python -m engine.clip tray panda watch                    one run
    python -m engine.clip tray panda watch --gif              also a README loop
    python -m engine.clip tray panda routine --vs watch       two brains, same start, side by side
    python -m engine.clip tray panda watch --vs ur5e xarm7 gen3 iiwa
    python -m engine.clip tray ur5e watch shift=-40 knock=30  settings as name=value
    python -m engine.clip runs/20261228-101500-ab12.json.gz   a run saved by the page

    from engine.clip import film
    from engine.run import run
    mp4, loop, still = film([run(dict(task="tray", body="panda", brain="watch"))], "tray.mp4")

Command-line files go to ./clips unless --out says otherwise. Needs `pillow` and `imageio-ffmpeg`.
The picture is drawn by MuJoCo from the positions the run recorded; nothing is re-simulated.
"""
import argparse
import base64
import gzip
import json
import re
import subprocess
import textwrap
from contextlib import ExitStack
from functools import lru_cache
from pathlib import Path

import mujoco
import numpy as np
from PIL import Image, ImageDraw, ImageFont

from .bodies import BODIES
from .brains import BRAINS
from .run import TASKS, build, fields, run

HOLD = 2.0                      # seconds the last frame stays up, with the verdict
INK, GREY, GOOD, BAD = (28, 30, 34), (77, 86, 98), (26, 127, 55), (207, 34, 46)
VIEW = dict(lookat=(0.40, 0.0, 0.38), distance=1.23, azimuth=155, elevation=-24, right=0.22, down=0)
WIDE = dict(lookat=(0.46, 0, 0.30), distance=1.45)          # jobs that fill the table; a job class can also carry its own VIEW
VIEWS = dict(sort=WIDE, table=WIDE, carry=dict(lookat=(0.42, 0.02, 0.32), distance=1.5, azimuth=130, elevation=-30))     # two big arms: seen from the side the tray is on
FONTS = ("/System/Library/Fonts/Helvetica.ttc", "/System/Library/Fonts/Supplemental/Arial.ttf",
         "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf")


def said(result):
    """The one sentence to print under a run that failed. When the engine leads with its list of failed checks, a
    sentence after it says it in fewer words; a grip that was lost and taken again ("Before that") is not the reason."""
    first, *rest = re.split(r"(?<=[.!?])\s+(?=[A-Z])", result["why"])
    if re.match(r"(One|\d+) checks? failed: ", first):
        rest = [x for x in rest if not x.startswith("Before that")]
        missed = next((c["label"] for c in result.get("checks", []) if not c["passed"]), "")
        first = rest[0] if rest else f"Failed check: “{missed}”" if missed else first
    return first.rstrip(".")


@lru_cache
def font(size, bold=False):
    for path in FONTS:
        try:
            return ImageFont.truetype(path, size, index=1 if bold and path.endswith(".ttc") else 0)
        except OSError:
            pass
    return ImageFont.load_default()


def dress(width, height):
    """Lights, a pale backdrop and a floor, so the film looks the same for every job."""
    def add(s):
        s.visual.global_.offwidth, s.visual.global_.offheight = width, height
        s.visual.quality.shadowsize = 4096
        s.visual.headlight.ambient, s.visual.headlight.diffuse, s.visual.headlight.specular = (0.45,) * 3, (0.35,) * 3, (0,) * 3
        s.visual.map.znear = 0.02
        s.add_texture(name="backdrop", type=mujoco.mjtTexture.mjTEXTURE_SKYBOX, builtin=mujoco.mjtBuiltin.mjBUILTIN_FLAT,
                      rgb1=(1, 1, 1), rgb2=(1, 1, 1), width=64, height=384)
        s.add_material(name="white", emission=1)
        s.worldbody.add_geom(name="floor", material="white", type=mujoco.mjtGeom.mjGEOM_PLANE, size=(0, 0, 1), pos=(0, 0, -0.04),
                             rgba=(1, 1, 1, 1), contype=0, conaffinity=0)
        s.worldbody.add_light(pos=(1.2, -0.9, 2.2), dir=(-0.45, 0.35, -0.82), diffuse=(0.45,) * 3, specular=(0.15,) * 3,
                              castshadow=True, type=mujoco.mjtLightType.mjLIGHT_DIRECTIONAL)
    return add


class Scene:
    """Replay recorded body positions with the meshes of this arm and job."""

    def __init__(self, config, panel, stack):
        _, self.m, _ = build(config, dress(*panel))
        self.d = mujoco.MjData(self.m)
        mujoco.mj_forward(self.m, self.d)
        self.renderer = stack.enter_context(mujoco.Renderer(self.m, panel[1], panel[0]))
        self.local = np.empty((self.m.ngeom, 3, 3))
        for g in range(self.m.ngeom):
            mujoco.mju_quat2Mat(self.local[g].reshape(9), self.m.geom_quat[g])

    def picture(self, pose, camera, look):
        m, d = self.m, self.d
        d.xpos[:], d.xquat[:] = pose[:, :3], pose[:, 3:]
        for b in range(m.nbody):
            mujoco.mju_quat2Mat(d.xmat[b], d.xquat[b])
        turn = d.xmat.reshape(-1, 3, 3)[m.geom_bodyid]
        d.geom_xpos[:] = d.xpos[m.geom_bodyid] + np.einsum("gij,gj->gi", turn, m.geom_pos)
        d.geom_xmat[:] = (turn @ self.local).reshape(-1, 9)
        self.renderer.update_scene(d, camera, look)
        return Image.fromarray(self.renderer.render())


def names(results):
    """Put the differences on the panels and the shared name below them."""
    configs = [r["config"] for r in results]
    bodies = [BODIES[c["body"]]["name"] for c in configs]
    brains = [BRAINS.get(c["brain"], {}).get("name", c["brain"]) for c in configs]
    if len(set(bodies)) == 1:
        labels, shared = brains, bodies[0] + " in MuJoCo."
    elif len(set(brains)) == 1:
        labels, shared = bodies, brains[0] + "."
    else:
        labels, shared = [f"{b} · {a}" for b, a in zip(bodies, brains)], ""
    return [r.get("label") or name for r, name in zip(results, labels)], shared


class Film:
    """Draw recordings of the same job side by side."""

    def __init__(self, results, width=1280, height=720, view=None):
        self.results = results
        self.panel = (width if len(results) == 1 else height, height)
        self.labels, shared = names(results)
        self.titles = [textwrap.wrap(name, 18) for name in self.labels]
        self.title_rows = max(map(len, self.titles))
        config = results[0]["config"]
        self.poses = [np.frombuffer(base64.b64decode(r["poses"]), np.float32).reshape(r["frames"], -1, 7) for r in results]
        self.camera = mujoco.MjvCamera()
        task = TASKS[config["task"]]
        view = {**VIEW, **VIEWS.get(config["task"], {}), **getattr(task, "VIEW", {}), **BODIES[config["body"]].get("film", {}), **(view or {})}
        # Leave room on the left for one run, below the arms for a comparison.
        if len(results) > 1:
            view.update(distance=view["distance"] + 0.34, right=0, down=-0.11)
        # Allow for a high elbow anywhere in any recording.
        extra = max(0, max(p[:, :, 2].max() for p in self.poses) - 0.68)
        view["distance"] += 2 * extra
        view["down"] += extra / 2
        az = np.radians(view["azimuth"])
        right = np.array([np.sin(az), -np.cos(az), 0])
        self.camera.lookat[:] = view["lookat"] - view["right"] * right + [0, 0, view["down"]]
        self.look = mujoco.MjvOption()
        self.look.sitegroup[:] = 0
        self.camera.distance, self.camera.azimuth, self.camera.elevation = view["distance"], view["azimuth"], view["elevation"]
        self.fps = results[0]["fps"]
        self.count = max(len(p) for p in self.poses) + round(HOLD * self.fps)
        self.title, self.shared = task.name, shared
        # Only describe settings that apply to every panel.
        s = {k: v for k, v in config["settings"].items() if all(r["config"]["settings"].get(k) == v for r in results)}
        thing = task.THING
        notes = []
        if s.get("shift"):
            notes.append(f"The {thing} starts {abs(s['shift']):g} mm from its usual spot.")
        if s.get("knock"):
            notes.append(f"The {thing} shifts {abs(s['knock']):g} mm as the arm reaches.")
        if s.get("blur"):
            notes.append(f"The camera is off by {s['blur']:g} mm.")
        if s.get("shake"):
            notes.append(f"Camera noise varies with each look ({s['shake']:g} mm).")
        self.notes = notes

    def label(self, image, n, t, over):
        result, name = self.results[n], self.labels[n]
        alone = len(self.results) == 1
        w, h = image.size
        u = self.panel[1] / 720
        draw = ImageDraw.Draw(image)
        good = result["passed"]
        verdict, colour = ("Passed", GOOD) if good else ("Failed", BAD)
        step = next((step for at, step in reversed(result["steps"]) if at <= t), "")

        def line(y, text, size, colour=INK, bold=False, x=32, limit=None, anchor=None):
            if limit and text:
                size = min(size, limit * size / font(size, bold).getlength(text))
            draw.text((round(x * u), round(y * u)), text, colour, font(max(1, round(size * u)), bold), anchor=anchor)

        if not alone:
            draw.rectangle((0, round(574 * u), w, h), fill="white")
        if len(self.results) > 2:
            title = self.titles[n]
            y = 598 + (self.title_rows - len(title)) * 27
            for i, part in enumerate(title):
                line(y + i * 54, part, 48, INK, True, 360, 662, "mt")
            line(606 + self.title_rows * 54, verdict if over else step, 44, colour if over else GREY, True, 360, 662, "mt")
            return image

        if alone:
            line(40, self.title, 36, bold=True)
            line(358, self.shared, 25, GREY)
            for i, note in enumerate(textwrap.wrap(" ".join(self.notes), 32)):
                line(394 + 32 * i, note, 24, GREY)
        y = 118 if alone else 584
        line(y, name, 32, bold=True, limit=460)
        if over:
            line(y + 46 if alone else y, verdict, 32, colour, True, 32 if alone else 530)
            reason = said(result)
            missed = next((c for c in result.get("checks", []) if not c["passed"]), None)
            if missed and missed["key"] == "open":
                reason = f"Opened {abs(missed['got']):g} mm of {missed['limit']:g} mm"
            if missed and missed["key"] == "off":
                reason = {"stack": "The blocks didn’t line up", "peg": "The peg missed the hole"}.get(result["config"]["task"], reason)
            if reason:
                lines = textwrap.wrap(reason + ".", 32) if alone else [textwrap.shorten(reason, 76, placeholder=" …") + "."]
                for i, part in enumerate(lines):
                    line(y + (90 if alone else 40) + 31 * i, part, 24, GREY, limit=410 if alone else 640)
        else:
            line(y + 40, step, 26, GREY, limit=420 if alone else 640)
        return image

    def frames(self):
        with ExitStack() as stack:
            scenes = {}
            panels = []
            for result, poses in zip(self.results, self.poses):
                config = result["config"]
                key = config["body"], tuple(sorted(config["settings"].items())), tuple(config.get("sensors", ()))     # a force sensor is one more part on the arm
                if key not in scenes:
                    scenes[key] = Scene(config, self.panel, stack)
                if poses.shape[1] != scenes[key].m.nbody:
                    raise ValueError("This run was recorded with a different version of the body or job; run it again.")
                panels.append(scenes[key])
            yield from self.draw(panels)

    def layout(self):
        """Centre a short last row. Keep names and verdicts legible on a phone."""
        gap, (pw, ph) = 4, self.panel
        count, u = len(self.results), ph / 720
        columns = 2 if count == 4 else min(3, count)
        rows = (count + columns - 1) // columns
        width = (pw + gap) * columns - gap
        caption = "   ·   ".join(filter(None, [self.title, self.shared]))
        if count <= 2:
            lines = textwrap.wrap(" ".join([caption, *self.notes]), 106)
            size = 24 if len(lines) == 1 else 19
            panel, footer, spacing = 660, 60, 24
        else:
            # Words come out the same size on the page as in a two-panel clip, which is two thirds as wide.
            lines = [caption] + textwrap.wrap(" ".join(self.notes), 36 * columns)
            panel, size, spacing = 676 + 54 * self.title_rows, 36, 46
            footer = spacing * len(lines) + 40
        size = min(size, (720 * columns - 60) * 24 / max(map(font(24).getlength, lines)))
        step = round(panel * u) + gap
        top = rows * step - gap
        sheet = Image.new("RGB", (width, round((top + footer * u) / 2) * 2), "white")
        draw = ImageDraw.Draw(sheet)
        positions = []
        for n in range(count):
            row, col = divmod(n, columns)
            across = min(columns, count - row * columns)
            x, y = (columns - across) * (pw + gap) // 2 + col * (pw + gap), row * step
            positions.append((x, y))
            if col:
                draw.rectangle((x - gap, y, x - 1, y + step - gap - 1), fill=(216, 222, 228))
            elif row:
                draw.rectangle((0, y - gap, width, y - 1), fill=(216, 222, 228))
        for n, line in enumerate(lines):
            draw.text((round(32 * u), top + round((5 + spacing * n) * u)), line, GREY, font(max(1, int(size * u))))
        return sheet, positions, step - gap

    def draw(self, panels):
        many = len(panels) > 1
        if many:
            background, positions, height = self.layout()
        held = {}
        for i in range(self.count):
            if many:
                sheet = background.copy()
            for n, (scene, poses) in enumerate(zip(panels, self.poses)):
                if n in held:
                    image = held[n]
                else:
                    over = i >= len(poses)
                    image = scene.picture(poses[-1] if over else poses[i], self.camera, self.look)
                    if many:
                        image = image.crop((0, 0, image.width, height))
                    self.label(image, n, i / self.fps, over)
                    if over:
                        held[n] = image
                if many:
                    sheet.paste(image, positions[n])
            yield sheet if many else image


def encode(frames, fps, path, small, gif=False):
    """Write the full clip, a small one that loops cleanly, and a still of the last frame."""
    import imageio_ffmpeg
    ffmpeg, path = imageio_ffmpeg.get_ffmpeg_exe(), Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    first = next(frames)
    w, h = first.size
    quiet = [ffmpeg, "-y", "-loglevel", "error"]
    raw = ["-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{w}x{h}", "-r", str(fps), "-i", "-"]
    h264 = ["-an", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-movflags", "+faststart"]
    full = subprocess.Popen(quiet + raw + h264 + ["-crf", "19", "-preset", "slow", str(path)], stdin=subprocess.PIPE)
    last = first
    full.stdin.write(first.tobytes())
    for frame in frames:
        full.stdin.write(frame.tobytes())
        last = frame
    full.stdin.close()
    if full.wait():
        raise RuntimeError("ffmpeg could not write the clip")
    loop, still = path.with_suffix(".loop.mp4"), path.with_suffix(".jpg")
    subprocess.run(quiet + ["-i", str(path), "-vf", f"scale={small}:-2:flags=lanczos"] + h264 + ["-crf", "27", "-preset", "slow", str(loop)],
                   check=True)
    last.save(still, quality=88)
    if gif:
        animated = path.with_suffix(".gif")
        filters = (f"fps=10,scale={small * 3 // 4}:-2:flags=lanczos,split[a][b];"
                   "[a]palettegen=max_colors=128[p];[b][p]paletteuse=dither=bayer")
        subprocess.run(quiet + ["-i", str(loop), "-filter_complex", filters, "-loop", "0", str(animated)], check=True)
        return path, loop, still, animated
    return path, loop, still


def film(results, path, *, height=720, gif=False):
    """Write recorded runs of one job and return the MP4, loop and still paths.
    Set a result's "label" to name its panel. With gif=True a GIF path comes last.
    """
    if not results or any("poses" not in r for r in results):
        raise ValueError("Give at least one run with recorded positions for every panel.")
    if len({r["config"]["task"] for r in results}) != 1:
        raise ValueError("Compare runs of the same job.")
    movie = Film(results, width=round(height * 16 / 9 / 2) * 2, height=height)
    return encode(movie.frames(), movie.fps, path, 640 if len(results) == 1 else 800, gif)


def recordings(a):
    if a.what[0].endswith((".json", ".json.gz")):
        with (gzip.open if a.what[0].endswith(".gz") else open)(a.what[0], "rt") as f:
            first = json.load(f)
    else:
        words = [w for w in a.what if "=" not in w]
        if len(words) != 3:
            raise ValueError(f"give a job, a body and a brain. Jobs: {', '.join(TASKS)}. Bodies: {', '.join(BODIES)}. Brains: {', '.join(BRAINS)}.")
        task, body, brain = words
        settings = {k: float(v) for k, v in (w.split("=", 1) for w in a.what if "=" in w)}
        known = {f[0] for f in fields(task)} if task in TASKS else set()
        if set(settings) - known and known:
            raise ValueError(f"unknown setting {', '.join(sorted(set(settings) - known))}. This job has: {', '.join(sorted(known))}")
        first = run(dict(task=task, body=body, brain=brain, settings=settings, seed=a.seed))
    results = [first]
    for other in a.vs:
        if other not in BODIES and other not in BRAINS:
            raise ValueError(f"unknown arm or brain: {other}")
        key = "body" if other in BODIES else "brain"
        results.append(run({**first["config"], key: other}))
    return results


def main():
    p = argparse.ArgumentParser(description="Turn a run into a clip.", usage="python -m engine.clip JOB BODY BRAIN [name=value ...] [--vs NAME ...] [--gif]")
    p.add_argument("what", nargs="+", help="a job, a body and a brain, then settings as name=value; or a saved run .json")
    p.add_argument("--vs", metavar="NAME", nargs="+", default=[], help="compare arms or brains from the same start")
    p.add_argument("--gif", action="store_true", help="also write a small looping GIF for a README")
    p.add_argument("--seed", type=int, default=0)
    p.add_argument("--out", default="clips", help="folder for the files (default: clips)")
    p.add_argument("--name", help="file name without ending (default: job-body-brain)")
    p.add_argument("--height", type=int, default=720)
    a = p.parse_args()

    try:
        results = recordings(a)
        c = results[0]["config"]
        parts = [c["task"], c["body"], c["brain"]] + (["vs", *a.vs] if a.vs else [])
        name = a.name or "-".join(parts).replace("/", "-")
        made = film(results, Path(a.out) / f"{name}.mp4", height=a.height, gif=a.gif)
    except ValueError as e:
        p.error(str(e))
    labels, _ = names(results)
    for r, label in zip(results, labels):
        print(f"{label}: {'passed' if r['passed'] else 'failed'}. {r['why']}".strip())
    for path in made:
        print(f"{path}  {path.stat().st_size / 1000:.0f} kB")


if __name__ == "__main__":
    main()
