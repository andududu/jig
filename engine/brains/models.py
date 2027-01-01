"""Picture policies by task and arm. Start engine.model_server separately.

Ten requests per simulated second for eight seconds, then allow settling.
The per-reply and total wait limits (seconds) are ACT 12/30, Diffusion 25/70,
SmolVLA and X-VLA 30/70, below the page's 90 second deadline. A model that answers
too late or not at all gives no result: a busy computer is not a missed block.
"""
import json
import os
import time
from pathlib import Path
from http.client import HTTPConnection, HTTPException

from .base import Brain, Move, NoAnswer
from .remote import EVERY, post
from ..bodies import BODIES
from ..eyes import png
from .. import picture_plan
from ..picture_ranges import training_notes
from ..picture_told import names as told_names, numbers
from ..views import DEFAULT, camera_names


LIVE = Path(__file__).resolve().parents[1] / "pictures" / "live.json"


def model_port():
    return int(os.getenv("ENGINE_MODEL_PORT", "4977"))


def get(path, port=None):
    conn = HTTPConnection("127.0.0.1", port or model_port(), timeout=5)
    try:
        conn.request("GET", path)
        with conn.getresponse() as response:
            if response.status != 200:
                raise HTTPException(response.status)
            return json.loads(response.read(65536))
    finally:
        conn.close()


def model_cameras(key, port=None, task="tray", body="panda", training=None):
    """Ask once per attempt. None identifies the original tray-only server with no GET."""
    try:
        return camera_names(get(f"/{key}/{task}-{body}{f'@{training}' if training else ''}/cameras", port))
    except HTTPException as error:
        if error.args != (501,):
            raise
        if (task, body) != ("tray", "panda"):
            raise HTTPException(404) from error
        return None


def missing(name, task, body, training=None):
    return f"No {name} weights {f'called {training} ' if training else ''}are loaded for the {task} job on the {BODIES[body]['name']}."


def which(key, pair, port=None):
    """Which training answers: its fingerprint, the heights it can ask for, how often it looks. {} from a server that doesn't say."""
    try:
        return next(({k: v for k, v in m.items() if k not in ("kind", "pair")} for m in get("/models", port) if (m["kind"], m["pair"]) == (key, pair)), {})
    except (OSError, HTTPException, ValueError, KeyError, TypeError, AttributeError):
        return {}


def facts(pair, size, record):
    task, body = pair.split("-")
    card = dict(size=f"{record.get('size', size)} million parameters",
                sees=record.get("sees", "Camera pictures and the arm's own readings. It isn't told where anything is."),
                trained_on=f"{BODIES[body]['name']}, the {task} job, {record['steps']:,} training steps",
                recordings=record["recordings"])
    for field in ("score", "use", "baselines", "without_pictures", "speed", "misses"):
        if record.get(field):
            card[field] = record[field]
    about = f"Works from camera pictures and the arm's own readings. Passed {card['score']}."
    return dict(card=card, about=about, ranges=record.get("ranges", {}))


def menu(key, size):
    """Intersect the loaded checkpoints with published records, once when the page starts."""
    if not LIVE.exists():
        return {}
    records = json.loads(LIVE.read_text()).get(key, {})
    if "steps" in records:  # original live.json
        records = {"tray-panda": records}
    if not records:
        return {}
    try:
        loaded = {m["pair"] for m in get("/models") if m["kind"] == key}
    except (OSError, HTTPException, ValueError, KeyError, TypeError):
        return {}
    return {pair: facts(pair, size, m) for pair, m in records.items() if pair in loaded and m.get("score")}


class PictureModel(Brain):
    GROUP = "Robot model"
    SWEEP = False
    TRAININGS = True    # a job may name one of several trainings for the same task and robot (`training: wide44`)
    named = None        # that name; run() sets it
    ALONE = True        # two runs at once is how an answer gets slow enough to count as none

    @classmethod
    def ready(cls):
        if cls.key not in os.getenv("ENGINE_PICTURE_MODELS", "").split(","):
            return False
        cls.PAIRS = menu(cls.key, cls.size)
        cls.RANGES = {pair: data["ranges"] for pair, data in cls.PAIRS.items()}
        cls.JOBS = tuple(dict.fromkeys(pair.split("-")[0] for pair in cls.PAIRS))
        # Older pages have one card. Never put a score from another job on it.
        if len(cls.PAIRS) == 1:
            only = next(iter(cls.PAIRS.values()))
            cls.CARD, cls.about = only["card"], only["about"]
        else:
            cls.CARD, cls.about = {}, "Uses camera pictures and the arm's own readings."
        return True

    def __init__(self, task, usual, **told):
        super().__init__(task, usual, **told)
        self.target = ("127.0.0.1", model_port(), "/" + self.key)
        self.job = task.__module__.rsplit(".", 1)[-1]
        self.body = getattr(task, "body", "panda")
        training = getattr(self, "RANGES", {}).get(f"{self.job}-{self.body}", {})
        self.training = training_notes(task, training, ignore=("blur", "shake"))     # it never reads the position sensor
        self.notes = self.training
        self.cameras = None
        self.attempt = os.urandom(12).hex()
        self.tick, self.remaining = 0, self.budget
        self.pending = []

    def pictures(self, now):
        return {c: now.photo(c) for c in self.cameras}

    def asked(self):
        return numbers(self.job, self.task.s) if told_names(self.job) else []

    def stop(self, now, reason):
        self.failure, self.done = reason, True
        self.move = Move(now.hand, speed=0)
        return self.move

    def act(self, now):
        if self.done:
            return self.move
        self.tick += 1
        if (self.tick - 1) % EVERY:
            return self.move
        if self.pending:
            self.move, self.done, _ = self.pending.pop(0)
            return self.move
        if self.cameras is None:
            try:
                cameras = model_cameras(self.key, self.target[1], self.job, self.body, self.named)
                self.cameras = cameras or DEFAULT
                self.route = dict(task=self.job, body=self.body, **({"training": self.named} if self.named else {})) if cameras else {}
                self.model = dict(training=self.named or "", **which(self.key, f"{self.job}-{self.body}" + (f"@{self.named}" if self.named else ""), self.target[1]))
            except (OSError, HTTPException, TypeError, ValueError) as error:
                if isinstance(error, HTTPException) and error.args == (404,):
                    return self.stop(now, missing(self.name, self.job, self.body, self.named))
                raise NoAnswer("The picture model server could not provide its camera list, so nothing was saved.") from error
        # Build this request explicitly. Never read the simulator's object sensor.
        # What the operator asked for and no picture shows (how far to open the drawer) goes along for the jobs that
        # have such a number. It comes from the job's settings, never from a sensor.
        asked = self.asked()
        payload = dict(**self.route, t=round(now.t, 3), job=self.task.name, seed=getattr(self, "seed", 0),
                       state=[*now.hand, now.yaw, now.grip, *now.joints], **({"told": asked} if asked else {}),
                       png={k: png(v) for k, v in self.pictures(now).items()})
        start = time.monotonic()
        try:
            if self.remaining <= 0:
                raise TimeoutError
            plan = picture_plan.enabled(self.key)
            if plan:
                payload["plan"] = True
            reply = post(self.target, json.dumps(payload, allow_nan=False).encode(),
                         min(self.timeout, self.remaining), attempt=self.attempt, **({"decode": picture_plan.decode} if plan else {}))
            if plan:
                reply, *self.pending = reply
            self.move, self.done, notes = reply
            self.remaining -= time.monotonic() - start
            if notes:
                self.notes = self.training + notes
        except TimeoutError:
            raise NoAnswer(f"{self.name} took too long to answer. The computer is busy, so nothing was saved. Try again in a minute.")
        except OSError:
            raise NoAnswer("The model server is not responding, so nothing was saved.")
        except HTTPException as error:
            if error.args == (404,):
                return self.stop(now, missing(self.name, self.job, self.body, self.named))
            return self.stop(now, f"The server could not run {self.name}.")
        except (TypeError, ValueError, OverflowError):
            return self.stop(now, f"{self.name} returned an invalid hand command.")
        return self.move


class ACT(PictureModel):
    key, name = "act", "ACT"
    size = 52
    timeout, budget, PACE = 12, 30, 15


class Diffusion(PictureModel):
    key, name = "diffusion", "Diffusion Policy"
    size = 278
    timeout, budget, PACE = 25, 70, 8        # 3 to 6 s on a quiet computer since it draws in 10 steps instead of 100


class SmolVLA(PictureModel):
    key, name = "smolvla", "SmolVLA"
    size = 450
    timeout, budget, PACE = 30, 70, 60


class XVLA(PictureModel):
    key, name = "xvla", "X-VLA"
    size = 879
    timeout, budget, PACE = 30, 70, 30
