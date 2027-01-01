"""Codex chooses the moves. The arm controller takes care of each individual move."""
import json
import time

import numpy as np

from .. import props
from .base import Brain, Move
from ..chat_cli import ask, MODEL, EFFORT

# The button's measured size and travel, from the product's own file. Not from its job: the jobs load the brains first.
USE = props.product("button_adafruit_471")["use"]

# Arguments after the move name: named target if needed, then optional mm.
# Defaults and safe ranges, all in mm.
MOVES = {
    "above": (150, 40, 260), "down": (2, 0, 40), "carry": (200, 90, 300),
    "lower": (6, -40, 80), "lift": (200, 80, 300), "back": (240, 100, 320),
    "press": (1.5, 0.4, 1000 * USE["max_travel"]), "pull": (120, 10, 180), "open": None, "close": None,
}
TARGETED = {"above", "down", "carry", "lower", "press", "pull"}


def parse(answer, seen):
    moves = json.loads(answer)
    if type(moves) is not list or not 1 <= len(moves) <= 16:
        raise ValueError
    plan = []
    for row in moves:
        if type(row) is not list or not row or type(row[0]) is not str or row[0] not in MOVES:
            raise ValueError
        op, *args = row
        target = args.pop(0) if op in TARGETED and args else None
        if op in TARGETED and (type(target) is not str or target not in seen):
            raise ValueError
        mm = 0
        if MOVES[op]:
            default, lo, hi = MOVES[op]
            mm = args.pop(0) if args else default
            if type(mm) not in (int, float) or not lo <= mm <= hi:
                raise ValueError
        if args:
            raise ValueError
        plan.append((op, target, mm / 1000))
    return plan


class Chat(Brain):
    key, name = "chat", "Chatbot"
    about = f"A chatbot ({MODEL}) picks the moves. The simulator tells it where things are."
    SWEEP = False
    GROUP = "Language model"
    CARD = dict(sees="positions from the simulator, as text", trained_on="not trained on our jobs", recordings=0)
    picture = False

    def __init__(self, task, usual, **told):
        super().__init__(task, usual, **told)
        self.turns = []
        self.grip, self.yaw, self.held = 0, 0, None
        self.plan, self.move, self.goal = [], None, None
        self.problem = ""
        self.check_at = None
        self.near, self.rest = False, False         # the hand has just been taken to right above the cap; what begins now is the rest of a move already in the log
        self.free_at = None         # while pressing: how high the hand was when it last felt nothing

    def prompt(self, now):
        def mm(p):
            return str(np.round(p * 1000, 1).tolist())
        lines = [f"{self.task.name}. {self.task.about}",
                 "Positions in mm [x,y,z], table at z=0. Block is orange, base is blue if present.",
                 f"Hand {mm(now.hand)}, fingers {'closed' if self.grip else 'open'}.",
                 *(f"{k} {mm(v)}" for k, v in now.seen.items()),
                 *(f"{label} {self.task.s[k]} {unit}".strip() for k, label, *_, unit in self.task.FIELDS if k in self.task.s)]
        if self.picture:
            lines.append("An overhead camera picture is attached.")
        if self.problem:
            lines += ["Previous answer " + self.turns[-1]["answer"][:700],
                      "What went wrong: " + self.problem + " Plan again from here."]
        lines.append("""Return only a JSON array of moves for the whole job, at most 16. No tools.
Each move is an array like ["above","object",150]. Replace object with an exact name above.
Numbers are optional mm. Use defaults unless needed. Available moves:
["open"] releases. ["close"] grasps at the current position.
["lift",200] raises vertically to absolute z. ["back",240] retreats vertically.
["above","object",150] moves above its centre by that much.
["carry","object",200] moves over it at absolute z, keeping grip.
["down","object",2] goes to its centre plus this small offset for grasping.
["lower","object",6] places the held part this far above the support surface, still gripping.
["pull","object",120] pulls a held handle towards the robot by this distance.
["press","object",""" + f"{self.task.s.get('travel', 1.5):g}" + """] closes fingers, presses from above by this depth and holds until the next move.
Allowed mm: """ + ", ".join(f"{op} {spec[1]} to {spec[2]}" for op, spec in MOVES.items() if spec) + """.
Approach from above. Leave released parts clear of fingers. End a sustained press while holding.""")
        return "\n".join(lines)

    def replan(self, now):
        turns = self.turns
        while len(turns) < 3:
            turn = dict(prompt=self.prompt(now), answer="", at=round(now.t, 2))
            turns.append(turn)
            self.tries = len(turns)
            photo = now.photo("top") if self.picture else None
            start = time.monotonic()
            try:
                turn["answer"] = ask(turn["prompt"], photo)
                self.plan = parse(turn["answer"], now.seen)
                return
            except (ValueError, RecursionError):
                self.problem = turn["failure"] = "The answer did not match the list of allowed moves."
            except RuntimeError as exc:
                self.failure = turn["failure"] = str(exc)
                break
            finally:
                turn["seconds"] = round(time.monotonic() - start, 2)
                title = f'Chatbot answer · {MODEL} · {EFFORT} effort · {turn["seconds"]} s thinking'
                self.notes.append((title, turn["answer"] or self.failure))
                self.notes.append((f'What the chatbot was told at {turn["at"]} s', turn["prompt"]))
                if photo is not None:
                    self.notes.append(("Overhead view sent with the question", photo))
                if "failure" in turn:
                    self.notes.append(("What went wrong", turn["failure"]))
        self.done = True
        self.failure = self.failure or self.problem
        self.log.append((now.t, self.failure))

    def failed(self, problem):
        self.problem = problem
        self.notes.append(("What went wrong", problem))
        self.plan, self.move, self.check_at, self.near, self.rest = [], None, None, False, False

    def cap(self):
        """How high the closed hand is over the button's place when its fingertips meet the cap, in m."""
        return USE["top"] + self.task.spots.get("closed_tip", self.task.tip)

    def check_position(self, now):
        """Estimate the outcome from measured positions and contact only."""
        seen, s = now.seen, self.task.s
        if "button" in seen:
            depth = seen["button"][2] + self.cap() - now.hand[2]
            if self.free_at is not None:        # a finger that bends leaves the hand higher than its tip says: count how far it sank since it last felt nothing
                depth = max(depth, self.free_at - now.hand[2])
            if not now.touch or depth * 1000 < s["travel"]:
                return "The fingers are not holding the button down far enough."
        elif now.touch:
            return "The hand is still touching something."
        elif "tray" in seen:
            gap = (seen["block"] - seen["tray"]) * 1000
            if max(abs(gap[:2])) > 81 - s["size"] / 2 or abs(gap[2] - 4 - s["size"] / 2) > 6:
                return "The block does not appear to be inside the tray."
        elif "base" in seen:
            gap = (seen["block"] - seen["base"]) * 1000
            if np.linalg.norm(gap[:2]) > s["tol"] or abs(gap[2] - s["size"]) > 3:
                return "The orange block does not appear centred on top of the blue one."
        elif "hole" in seen:
            gap = (seen["peg"] - seen["hole"]) * 1000
            if np.linalg.norm(gap[:2]) > 6 or 50 - gap[2] < s["depth"]:
                return "The peg does not appear far enough inside the hole."
        elif "handle" in seen:
            if (seen["drawer"][0] - seen["handle"][0]) * 1000 - 65 < s["open"]:
                return "The drawer does not appear open far enough."

    def begin(self, now):
        op, target, distance = self.plan.pop(0)
        self.move, self.started, self.arrived = op, now.t, None
        self.speed, self.wait, self.tol = 0.35, 0.06, 0.005
        near, rest, self.near, self.rest = self.near, self.rest, False, False
        if not rest:
            self.log.append((now.t, (op + " " + (target or "")).strip().capitalize()))
        p = now.seen.get(target)
        if target == "button":      # as the job's own steps do: the hand at its comfortable angle, and one finger on the cap where the fingers don't meet
            x, y = self.task.spots.get("one_finger", (0, 0))
            p = p - [x, y, 0]
        if op in ("open", "close"):
            self.grip = int(op == "close")
            self.held = min(now.seen, key=lambda k: np.linalg.norm(now.seen[k] - now.hand)) if self.grip else None
            self.wait = 0.6
        elif op in ("back", "lift"):
            self.goal = np.array([*now.hand[:2], distance])
            self.tol = 0.015
        elif op in ("above", "down"):
            self.yaw = np.pi / 2 if target == "handle" else self.task.spots.get("neutral", 0) if target == "button" else 0
            self.goal = p + [0, 0, distance]
            if op == "down":
                self.speed, self.tol = 0.2, 0.004
                if target == "button":      # nothing to go down around: it stands on its plate. The fingertips stop above the cap, pressing is its own move
                    self.goal[2] += self.cap() + (0 if self.grip else 0.03)       # open fingers can reach further down than the shut hand (G1, 53 N)
        elif op in ("carry", "lower"):
            offset = now.seen[self.held] - now.hand if self.held else np.zeros(3)
            self.goal = np.array([*p[:2], distance])
            self.goal[:2] -= offset[:2]
            if op == "lower":
                half = self.task.s.get("size", 0) / 2000
                top = p[2] + {"base": half, "tray": 0.004}.get(target, 0)
                self.goal[2] += top + (0.05 if self.held == "peg" else half) - offset[2]
                self.speed, self.wait, self.tol = 0.12, 0.2, 0.003
        elif op == "press" and not self.grip:
            # The job's own steps come from 120 mm above with the hand shut. Open fingers meet the plate beside the cap, and fingers
            # that close right over the cap hit it (both 31 December 2026). So up first, shut there, then press.
            self.plan.insert(0, (op, target, distance))
            self.rest = True
            if now.hand[2] < p[2] + 0.1:
                self.move, self.goal = "rise", p + [0, 0, 0.12]
            else:
                self.grip, self.held, self.move = 1, None, "shut"
                self.goal, self.wait = now.hand.copy(), 0.6
        elif op == "press" and not near:       # quickly to just above the cap, as the job's own steps do
            self.plan.insert(0, (op, target, distance))
            self.near = self.rest = True
            self.move, self.goal = "touch", p + [0, 0, self.cap() + 0.004]
            self.speed, self.free_at = 0.15, None
        elif op == "press":
            from ..tasks.button import aim
            self.grip, self.held = 1, None
            # As far as the job's own steps go for the same depth: a small reserve, because an arm gives a little, and never far past the stop.
            self.goal = p + [0, 0, self.cap() - aim(1000 * distance)]
            self.speed, self.wait, self.tol = 0.01, 0.6, 0.001        # slowly: a heavy arm that meets the stop at 5 cm/s hits it with 40 N and more
        elif op == "pull":
            self.goal = p - [distance, 0, 0]
            self.speed, self.wait = 0.15, 0.3

    def act(self, now):
        self.belief = now.seen
        if self.move in ("touch", "press") and not now.touch:
            self.free_at = now.hand[2]
        if not self.done and self.move is None:
            # Start a retry at the hand, even if the last target was unreachable.
            self.goal, self.speed = now.hand.copy(), 0.35
            if "button" in now.seen:        # the arm starts with its hand at this angle; TALOS can't reach its start with another one
                self.yaw = self.task.spots.get("neutral", 0)
            self.replan(now)
            if self.plan:
                self.begin(now)
        if not self.done and self.check_at is None:
            near = np.linalg.norm(now.hand - self.goal) < self.tol
            if self.arrived is None and (near or now.t - self.started >= 6):
                self.arrived = now.t
            if self.arrived is not None and now.t - self.arrived >= self.wait:
                if self.held and self.task.GRIPS and not now.touch:
                    self.held = None
                    # only what this brain reads: a shut hand and no touch. Whether the part slid out or fell is the engine's to say.
                    self.failed("The gripper closed on nothing." if self.move == "close" else "The hand is closed and feels nothing.")
                elif not near and self.move not in ("press", "pull"):
                    self.failed(f"The hand could not reach the target for {self.move}.")
                elif self.plan:
                    self.begin(now)
                else:
                    self.check_at = now.t + self.task.HOLD + 0.1
        if not self.done and self.check_at is not None and now.t >= self.check_at:
            problem = self.check_position(now)
            if problem:
                self.failed(problem)
            else:
                self.done = True
        return Move(self.goal, self.yaw, self.grip, self.speed)


class ChatPhoto(Chat):
    key, name = "chat_photo", "Chatbot with camera"
    about = f"A chatbot ({MODEL}) picks the moves. The simulator tells it where things are, and it also gets a picture."
    CARD = dict(sees="positions from the simulator, and one picture from above", trained_on="not trained on our jobs", recordings=0)
    picture = True
