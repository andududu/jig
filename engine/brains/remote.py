"""A controller outside this process. See the wire format in engine/OWN-BRAIN.md."""
import json
import os
import re
import threading
import time
from concurrent.futures import Future
from http.client import HTTPConnection, HTTPException

from .base import Brain, Move
from ..eyes import png

EVERY = 5
TIMEOUT = 2
BUDGET = 15


def endpoint(address):
    # Parse once, then connect directly. Never use proxies, redirects or DNS for localhost.
    example = "Use an address like http://127.0.0.1:4975/act."
    if not address:
        raise ValueError(f"Brain address is empty. {example}")
    if not address.startswith("http://"):
        scheme = re.match(r"[a-zA-Z]+://", address)
        fault = f"starts with {scheme[0]}" if scheme else "is missing its protocol"
        raise ValueError(f"Brain address {fault}. Start it with http://. {example}")
    if any(c in address for c in "@?#"):
        raise ValueError("Remove credentials, query strings and fragments from the brain address.")
    match = re.fullmatch(r"http://([a-zA-Z0-9.-]+)(?::([^/]*))?(/.*)?", address)
    if not match:
        raise ValueError(f"Brain address needs a host name or IPv4 address. {example}")
    host, port, path = match.groups()
    if port is None:
        raise ValueError(f"Brain address has no port after {host}. {example}")
    if not re.fullmatch(r"[0-9]{1,5}", port) or not 1 <= int(port) <= 65535:
        raise ValueError(f"Brain address port was {port!r}. Use a number from 1 to 65535.")
    if path and not re.fullmatch(r"/[a-zA-Z0-9._/-]*", path):
        raise ValueError(f"Brain address path was {path!r}. Use only letters, digits, dots, underscores, slashes and hyphens.")
    if host in ("localhost", "127.0.0.1"):
        host = "127.0.0.1"
    elif f"{host}:{port}" not in os.getenv("ENGINE_BRAIN_HOSTS", "").split(","):
        raise ValueError(f"Brain address {host}:{port} is not allowed. Use an address on this computer, or start Jig with ENGINE_BRAIN_HOSTS={host}:{port}.")
    return host, int(port), path or "/"


class BadReply(ValueError):
    """A fault we can show on the page."""


def wrong(field, value, expected):
    got = json.dumps(value)
    if len(got) > 80:
        got = got[:77] + "..."
    raise BadReply(f"{field} was {got}. It must be {expected}.")


def command(data):
    if not isinstance(data, dict):
        wrong("The reply", data, 'a JSON object with a "pos" field')
    data = data.copy()
    done = data.pop("done", False)
    notes = data.pop("notes", [])
    for key in data:
        if key not in Move._fields:
            wrong(f"Unknown field {key[:60]!r}", data[key], "removed. Use pos, yaw, grip, speed, tilt, hand, done or notes")
    if "pos" not in data:
        raise BadReply("pos is missing. Send [x, y, z] in metres, for example [0.48, -0.12, 0.2].")
    move = Move(**data)
    if not isinstance(move.pos, list) or len(move.pos) != 3:
        wrong("pos", move.pos, "a list of three numbers [x, y, z] in metres")
    for i, value in enumerate(move.pos):
        number(f"pos[{i}]", value, -100, 100, "metres")
    number("yaw", move.yaw, -100, 100, "radians")
    number("grip", move.grip, 0, 1)
    number("speed", move.speed, 0, 100, "m/s")
    if type(move.tilt) not in (float, int) or move.tilt != 0:
        wrong("tilt", move.tilt, "0 radians for HTTP")
    if type(move.hand) is not int or move.hand not in (0, 1):
        wrong("hand", move.hand, "the integer 0 for the first hand or 1 for the second")
    if type(done) is not bool:
        wrong("done", done, "true or false")
    if not isinstance(notes, list) or len(notes) > 12:
        wrong("notes", notes, "a list of up to 12 [title, text] pairs")
    for i, note in enumerate(notes):
        if not isinstance(note, list) or len(note) != 2 or not all(isinstance(v, str) for v in note):
            wrong(f"notes[{i}]", note, "a pair of strings [title, text]")
        if note[1].startswith("data:image/"):
            wrong(f"notes[{i}][1]", note[1], "plain text without a data:image/ prefix")
    return move, done, notes


def number(field, value, low, high, unit=""):
    if type(value) not in (int, float) or not low <= value <= high:
        wrong(field, value, f"a number between {low} and {high} {unit}".rstrip())


def post(target, payload, limit, *, attempt=None, decode=None):
    # A socket timeout alone can be defeated by a peer dripping bytes.
    answer = Future()
    host, port, path = target

    def send():
        conn = HTTPConnection(host, port, timeout=limit)
        try:
            headers = {"Content-Type": "application/json"}
            if attempt is not None:
                headers["X-Attempt"] = attempt
            conn.request("POST", path, payload, headers)
            with conn.getresponse() as response:
                if response.status != 200:
                    raise HTTPException(response.status)
                body = response.read(4097)
                if len(body) > 4096:
                    raise BadReply("The reply exceeded 4096 bytes. Send at most 4096 bytes of JSON.")
                if not body.strip():
                    raise BadReply("Your brain sent an empty reply. Send a JSON object with a pos field.")
                try:
                    data = json.loads(body)
                except json.JSONDecodeError as exc:
                    found = repr(exc.doc[exc.pos]) if exc.pos < len(exc.doc) else "the end of the reply"
                    raise BadReply(f"The reply was not valid JSON at line {exc.lineno}, column {exc.colno}. "
                                   f"Found {found}. Send a JSON object with a pos field.") from exc
                answer.set_result((decode or command)(data))
        except Exception as exc:
            answer.set_exception(exc)
        finally:
            conn.close()

    threading.Thread(target=send, daemon=True).start()
    return answer.result(timeout=limit)


class Remote(Brain):
    name = "Your own brain"
    about = "Your program gets the arm and object readings ten times a simulated second. It sends back a hand command."
    ORDER = 999

    SWEEP = False
    GROUP = "Your own"
    CARD = dict(sees="Hand, joints, gripper, touch, object positions and optional photos.")
    HELP = "own-brain.html"
    ASK = [("address", "Brain address", ""),
           ("cameras", "Optional photos (top, front or both)", "")]

    def __init__(self, task, usual, **told):
        super().__init__(task, usual, **told)
        self.target = endpoint(self.told.get("address", ""))
        cameras = self.told.get("cameras", "").lower()
        self.cameras = ("top", "front") if cameras == "both" else cameras.replace(",", " ").split()
        if len(self.cameras) > 2 or any(c not in ("front", "top") for c in self.cameras):
            raise ValueError("Choose the top camera, the front camera or both.")
        self.tick, self.remaining = 0, BUDGET

    def act(self, now):
        ask = self.tick % EVERY == 0 and not self.done
        self.tick += 1
        if not ask:
            return self.move
        data = dict(t=round(now.t, 3), hand=now.hand.tolist(), seen={k: v.tolist() for k, v in now.seen.items()},
                    grip=now.grip, yaw=now.yaw, joints=list(now.joints), joint_names=now.joint_names,
                    fingers=now.fingers, touch=now.touch, body=self.task.body, task=self.task.__module__.rsplit(".", 1)[-1],
                    job=dict(name=self.task.name, about=self.task.about))
        if now.wrench is not None:      # only when the robot carries a wrist force sensor from the catalogue
            data["wrench"] = [round(float(v), 4) for v in now.wrench]
        if self.cameras:
            data["png"] = {c: png(now.photo(c)) for c in self.cameras}
        start = time.monotonic()
        try:
            if self.remaining <= 0:
                raise TimeoutError
            self.move, self.done, notes = post(self.target, json.dumps(data).encode(), min(TIMEOUT, self.remaining))
            if notes:
                self.notes = notes
            self.remaining -= time.monotonic() - start
            return self.move
        except TimeoutError:
            self.failure = "Your brain took too long to reply, so the run stopped."
        except HTTPException as exc:
            if exc.args and isinstance(exc.args[0], int):
                self.failure = f"Your brain returned HTTP {exc.args[0]}. Check the path and return HTTP 200 with JSON."
            else:
                self.failure = "Your brain did not send a complete HTTP reply. Return HTTP 200 with JSON."
        except OSError:
            self.failure = "Your brain did not answer. Check the address and start the server."
        except BadReply as exc:
            self.failure = str(exc)
        except (ValueError, RecursionError):
            self.failure = "Your brain sent unreadable JSON. Send one JSON object with a pos field."
        self.done, self.move = True, Move(now.hand, speed=0)
        return self.move
