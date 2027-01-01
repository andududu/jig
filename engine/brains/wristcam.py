from collections import deque

import numpy as np

from .base import Move, Scripted


class WristCamera(Scripted):
    """The script, finding the part it is about to take in the depth picture of a camera on its hand."""
    ORDER = 25
    SWEEP = False       # it needs a camera chosen from the catalogue, so it is not scored when every brain is tried at once
    TOLD, CAMERAS = False, ("carried",)     # it reads no positions it is told; it looks through the camera it carries
    JOBS = ["tray", "sort"]     # it finds the loose block it is about to take. Stack fails where the block to stack on has moved, which it never looks for; peg, table, mug and push failed on the UR5e (30 December 2026)
    name = "Script, depth camera on the hand"
    about = ("The same script, not told where anything is. It starts where the objects usually are and corrects the place of the part it is about to take "
             "from the depth picture of a camera on its hand, as long as the hand is open and above it. It needs a depth camera from the sensor catalogue. "
             "With a wrist force sensor as well it lowers the last stretch slowly and stops when the hand comes down on something, weighs what it has lifted, "
             "and goes back up, looks again and tries again when the hand met something or came up empty. "
             "Offered for the tray and the sort job only: it failed stack, peg, table, mug and push.")
    LOW, CLEAR = 0.010, 0.030       # a point counts as part of something on the table from 10 mm up, and to 30 mm below the hand
    NEAR, WINDOW, FEW = 0.13, 0.04, 30      # how far from where it thinks the part is it will look; the patch it averages; the fewest points
    EDGE = 9        # pixels: a patch that comes this near the picture's edge is cut off
    GUARD, SLOW = 10, 0.06      # with a force sensor: newtons of push at which a lowering hand stops; the last metres it lowers slowly

    def __init__(self, task, usual, **told):
        super().__init__(task, usual, **told)
        self.found, self.frame, self.looks, self.shown = {}, None, 0, False
        self.recent, self.base, self.lift, self.weighing, self.zeroing, self.fine = deque(maxlen=6), None, None, None, None, True
        self.where = deque(maxlen=6)
        self.free = np.zeros(3)
        self.went = True

    def act(self, now):
        if now.wrench is None:
            return super().act(now)
        self.recent.append(np.array(now.wrench[:3]))
        self.where.append(np.array(now.hand))
        still = len(self.where) == self.where.maxlen and np.linalg.norm(self.where[-1] - self.where[0]) < 0.001
        if self.zeroing is not None and now.t - self.zeroing >= 0.12:
            # The fingers have begun to close and touch nothing yet: what the wrist feels now is the empty hand, if the
            # arm has come to rest. An arm still slowing down reads half a newton of its own.
            if still:
                self.base, self.zeroing = np.mean(self.recent, 0), None
            elif now.t - self.zeroing >= 0.26:
                self.base, self.zeroing = None, None        # the fingers are about to touch: no zero this time, so no weighing
        if self.weighing:       # holding still after a lift, to weigh what is in the hand
            since, move = self.weighing
            if now.t - since < 0.3 or (not still and now.t - since < 1.5):
                return move
            self.weighing = None
            weight = float(np.linalg.norm(np.mean(self.recent, 0) - self.base))
            expected, spread = self.expected(), self.spread(now)
            # An empty hand in free air reads the same above the part as down at it, as long as it points the same way.
            # If it read much more as the fingers began to close, the arm was pushing it down on something, and that is no
            # grasp. A hand that only rested there (the LEAP's fingertips do, with about 8 N) took no clean zero, so it is
            # not weighed.
            pressed = float(np.linalg.norm(self.base - self.free))
            stood, zeroed = pressed > max(20, 12 * spread), pressed < 2
            if stood or (self.fine and zeroed and weight < max(0.15, expected / 2)):
                self.tries += 1
                if self.tries > self.TRIES:
                    self.failure, self.done = f"The hand came up empty {self.TRIES} times: the wrist felt {weight:.1f} N where the part weighs {expected:.1f} N.", True
                    return move
                self.i, self.since, self.arrived, self.lift = 0, now.t, None, None
                self.log.append((now.t, (f"The hand stood on something as it closed ({pressed:.0f} N felt)" if stood else f"Nothing in the hand ({weight:.1f} N felt)") + f". Try {self.tries}"))
            elif self.fine and zeroed and not any(title.startswith("Weighed") for title, _ in self.notes):
                self.notes.append(("Weighed in the hand", f"{weight / 9.81 * 1000:.0f} g by the wrist force sensor; the job says {expected / 9.81 * 1000:.0f} g."))
        step = self.steps[self.i]
        lowering = step.grip < 0.5 and step.to is not None and self.hold is not None and self.hold[2] < now.hand[2] - 0.005
        if lowering and not self.done:
            # Coming down with an open hand it should meet nothing. If the wrist feels a push, something is under the hand:
            # stop at once, go back up and look again. A real arm's own protective stop comes far later than this.
            push = float(np.linalg.norm(self.recent[-1] - self.free))
            if push > max(self.GUARD, 6 * self.spread(now) * np.sqrt(len(self.recent))):
                self.tries += 1
                if self.tries > self.TRIES:
                    self.failure, self.done = f"The hand came down on something {self.TRIES} times ({push:.0f} N felt).", True
                    return Move(np.array(now.hand), step.yaw, step.grip, 0, step.tilt, step.hand)
                self.i, self.since, self.arrived, self.lift, self.zeroing = 0, now.t, None, None, None
                self.log.append((now.t, f"The hand came down on something ({push:.0f} N felt). Try {self.tries}"))
        before = self.i
        move = super().act(now)
        step = self.steps[self.i]
        if step.grip < 0.5 and step.to is not None and 0 < now.hand[2] - self.hold[2] < self.SLOW:
            move = move._replace(speed=min(move.speed, 0.04))      # the last stretch down slowly, so that a touch is felt before it is a push
        if self.i != before and not self.done:
            left, step = self.steps[before], self.steps[self.i]
            if left.grip < 0.5 and step.grip < 0.5 and step.to is not None:
                self.free = np.mean(self.recent, 0)       # an open hand that has just arrived above the part: free air
            if step.to is None and step.grip >= 0.5 and left.grip < 0.5:
                self.zeroing, self.lift = now.t, self.i + 1        # the hand is still and begins to close: zero, then weigh after the next move
            elif before == self.lift:
                self.lift = None
                if self.base is None:       # no clean zero was taken at this grasp
                    return move
                # A sensor too coarse for this part's weight cannot tell a full hand from an empty one: then it only asks
                # whether the hand stood on something, and does not stop to weigh.
                self.fine = self.expected() >= 8 * self.spread(now)
                if not self.fine and not any(title.startswith("Too coarse") for title, _ in self.notes):
                    self.notes.append(("Too coarse to weigh", f"The part weighs {self.expected():.1f} N and this force sensor tells about {8 * self.spread(now):.1f} N apart, so the hand is not weighed."))
                self.weighing = (now.t if self.fine else now.t - 2), Move(np.array(now.hand), left.yaw, left.grip, 0, left.tilt, left.hand)
                return self.weighing[1]
        return move

    def expected(self):
        """What the part should weigh, in newtons, as the job has it."""
        return self.task.s.get("mass", 100) / 1000 * 9.81

    def spread(self, now):
        """How far an average over the last readings is off by chance, in newtons: from the product's noise, or the step its
        readings come in."""
        jig = now.kit.get("force", {})
        one = jig["noise"][2] if jig.get("noise") else jig["resolution"][2] / np.sqrt(12) if jig.get("resolution") else 0.0
        return one / np.sqrt(len(self.recent))

    def places(self, now):
        cam = now.camera()
        if cam is None:
            self.failure, self.done = "This brain needs a depth camera on the hand. Choose one from the sensor catalogue.", True
            return dict(self.usual)
        name = self.handling or self.task.MOVES
        frame = int(now.t * cam["fps"] + 1e-6)
        # A new picture, the hand is open, and it is on its way to take this thing: the step goes to it and the next thing
        # the fingers do is close. A tray it has just put a block into is not looked for again.
        if frame != self.frame and self.looking(now):
            self.frame = frame
            spot = self.see(now, cam, np.asarray(self.found.get(name, self.usual[name]), float))
            if spot is not None:
                self.found[name] = spot
                self.looks += 1
        return {**self.usual, **self.found}

    def looking(self, now):
        """Is the hand open and on its way to take a thing: the step goes to it and the next thing the fingers do is close.
        A tray it has just put a block into is not looked for, and neither is the block it stacks on: with a part in the
        hand the picture is mostly that part (tried on the stack job, 30 December 2026: none of 20 starts)."""
        step = self.steps[self.i]
        if step.grip >= 0.5 or step.to is None or not self.went or now.grip >= 0.3:
            return False
        after = next((s for s in self.steps[self.i + 1:] if s.to is None), None)
        return after is not None and after.grip >= 0.5

    def aim(self, step, view):
        super().aim(step, view)
        self.went = bool(view.asked)        # does this step go to a thing, or only somewhere from where the hand is

    def see(self, now, cam, believed):
        """The middle of the top of whatever stands on the table nearest to where the part is believed to be, or None."""
        depth = now.depth()[::3, ::3]
        rows, columns = np.mgrid[0:cam["rows"]:3, 0:cam["columns"]:3]
        z = depth.ravel()
        ok = z > 0
        f = cam["focal"]["depth"]
        x, y = (columns.ravel() - cam["columns"] / 2 + 0.5) / f * z, -(rows.ravel() - cam["rows"] / 2 + 0.5) / f * z
        points = cam["pos"] + np.column_stack([x, y, -z])[ok] @ cam["rot"].T
        pixels = np.column_stack([rows.ravel(), columns.ravel()])[ok]
        everything = points
        keep = (points[:, 2] > self.LOW) & (points[:, 2] < now.hand[2] - self.CLEAR)
        points, pixels = points[keep], pixels[keep]
        if not self.shown and len(points) >= self.FEW:
            self.shown = True
            self.notes.append(("What the depth camera made of its first picture", f"{len(points)} points stand out from the table, the highest {points[:, 2].max() * 1000:.0f} mm up."))
        away = np.linalg.norm(points[:, :2] - believed[:2], axis=1)
        if not (away < self.NEAR).sum() >= self.FEW:
            return None
        seed = points[np.argmin(away)]
        centre = seed[:2]
        # How high that thing is: its top face is what the camera sees most of. A taller neighbour must not pull the patch over.
        high = np.median(points[np.linalg.norm(points[:, :2] - centre, axis=1) < 0.015][:, 2])
        # The top of a part that stands on the table is twice as high as its middle is believed to be. Anything else at that
        # spot is not its top: from low down the camera sees a flank, which would put the middle half a part off.
        if abs(high - 2 * believed[2]) > 0.012 or now.hand[2] - self.CLEAR < 2 * believed[2] + 0.004:
            return None
        for _ in range(4):
            inside = (np.linalg.norm(points[:, :2] - centre, axis=1) < self.WINDOW) & (abs(points[:, 2] - high) < 0.008)
            patch = points[inside]
            if len(patch) < self.FEW:
                return None
            centre = patch[:, :2].mean(0)
        # A top that runs out of the picture is seen in part only, and its middle would be off: wait for a better view.
        r, c = pixels[inside].T
        if r.min() < self.EDGE or c.min() < self.EDGE or r.max() >= cam["rows"] - self.EDGE or c.max() >= cam["columns"] - self.EDGE:
            return None
        # From close up a finger or the camera's nearest distance can hide part of the top. The part's size is known and it
        # lies square to the table: along each side, an edge with table or the part's own flank beyond it is a real edge,
        # and where only one is real the middle is half the part's size in from it.
        sizes = [getattr(self.task, k, None) for k in ("width", "depth")]
        if None not in sizes:
            below = everything[everything[:, 2] < high - 0.008]
            for axis, size in enumerate(sizes):
                size, other = size / 1000, 1 - axis
                lo, hi = np.percentile(patch[:, axis], [2, 98])
                if hi - lo >= size - 0.005:
                    centre[axis] = (lo + hi) / 2
                    continue
                band = below[(below[:, other] > patch[:, other].min()) & (below[:, other] < patch[:, other].max())][:, axis]
                real_lo, real_hi = ((band < lo) & (band > lo - 0.008)).sum() >= 3, ((band > hi) & (band < hi + 0.008)).sum() >= 3
                if real_lo and not real_hi:
                    centre[axis] = lo + size / 2
                elif real_hi and not real_lo:
                    centre[axis] = hi - size / 2
                elif not real_lo:
                    return None
        return np.array([*centre, believed[2]])
