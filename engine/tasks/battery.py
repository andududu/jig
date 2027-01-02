"""Fit a real AA cell (GP GN15A) into a real one-cell holder (MPD BCAAPC): flat end against the spring, button end down, let go, press it home."""
import numpy as np

from .. import props
from ._finish import left
from .base import CYL, GREY, SLIDE, Step, Task, box, fixed, loose

CELL, HOLDER = "battery_gp_gn15a", "holder_mpd_bcaapc"
C, H = props.product(CELL)["use"], props.product(HOLDER)["use"]
HALF, R = C["length"] / 2, C["radius"]
SEAT = np.array(H["cell_centre"])                       # the middle of a seated cell, seen from the holder's own origin
FREE = H["negative_free"][0] - SEAT[0]                  # where the spring ends by itself, seen from there
SEATED = FREE - (H["negative_seated"][0] - SEAT[0])     # how far a seated cell presses it in
CLIP = H["clip_top"] - SEAT[2]                          # the middle clips' top, above the middle of a seated cell
WALL = H["housing_height"] - SEAT[2]
BELOW = 0.0012      # m. How far the fingertips reach below the middle of the cell: enough to hold it, and they end above the clips
OVER = 0.0008       # m. How far above the clips they stop
LEAN = 0.26         # rad. How far the button end is up while the flat end goes in
DOWN = 0.08         # rad. How far it goes below level before the hand lets go: the button has to be lower than the front contact's top, or the spring pushes it over
PAST = 0.0022       # m. How much further than a seated cell the hand pushes: 1 mm more than the spring gives, so that it's pressed in all the way even by an arm that gives way
ENOUGH = 0.0009     # m. This far past a seated cell is enough. Who sees that it got there pushes no harder: the spring has an end, and a cell pushed on against it turns in the fingers
TOUCH = 0.0003      # m. So far past the front contact the hand eases the cell before it lets go: let go while still held back, the spring shot it over the contact's edge in Drake
TURNS = 40          # in so many small turns the button end goes down, one right after the other. Eight of them tipped the hand 2.4 degrees at a jerk. The
                    # Gen3's wrist lagged behind by 1.3 degrees more each time, the fingertips swung back 4 mm and the button knocked against the contact
FIRMER = 5.0        # how many times what is missing the hand pushes further while the spring pushes back
SLIDES = 0.0015     # m. Up to here it may have slid in the fingers and the hand still pushes with all of that; at twice as much it stops
LOWERING = 4.0      # s. They take this long together at most
ROUND = np.array([-1, -1, 1])       # the holder stands with its spring away from the robot: leaning that way every arm with six joints gets there, the other way four of nineteen didn't
BOARDS = (0.07, 0.24, 0.20, 1)      # a dark circuit board, so that the green battery stands out
BOARD = 0.0135      # m. The top of the circuit board: the holder's pins go through it


class Battery(Task):
    START = dict(lookat=(0.48, -0.03, 0.14), distance=0.9, azimuth=128, elevation=-28)
    name = "Fit a battery into its holder"
    about = "Push the flat end against the spring, lower the button end, let go and press the battery home."
    MOVES, THING = "holder", "holder"
    TAKES = ("cell",)
    PRODUCTS = (CELL, HOLDER)
    # The spring may not bump into its own holder. In PyBullet its last turn ran into the rivets when it was pressed in by 8.7 mm, stuck there, and the battery was
    # pushed out of the fingers with twice the force.
    APART = tuple((part, f"turn_{i}") for part in ("holder", "tray", "rivets", "pins") for i in (1, 2, 3))
    FIELDS = [("spring", "Contact spring stiffness", 0.8, 0.1, 2.5, 0.1, "N/mm"),
              ("grip", "Battery sleeve friction", 0.3, 0.05, 1.5, 0.01, ""),
              ("early", "Let go too early", 0, 0, 100, 5, "%")]
    PRESETS = [("Stiff spring", dict(spring=2.0)), ("Slippery battery", dict(grip=0.1)), ("Lets go a little early", dict(early=40))]
    UNITS = dict(height="mm", speed="mm/s")

    def usual(self):
        return {"cell": np.array([0.43, -0.18, R]), "holder": np.array([0.46, 0.0, BOARD + SEAT[2]])}

    def build(self, w):
        u = self.usual()
        cell = loose(w, "cell", u["cell"])
        cell.quat = (0, 0, 0, 1)        # the button towards the robot, as it goes in
        props.fit(self.spec, cell, CELL)
        for name in ("sleeve", "button"):
            low, high, r = C[name]
            cell.add_geom(name=name, type=CYL, size=(r, (high - low) / 2, 0), pos=((low + high) / 2, 0, 0), quat=(1, 0, 1, 0), mass=0,
                          friction=(self.s["grip"], props.NO_TWIST, 0.0001), **props.NOTHING, **dict(props.TOUCH, condim=6))        # 6: with resistance to rolling, or it rolls off by itself

        holder = fixed(w, "holder", u["holder"])
        board = BOARD / 2 - 0.0008
        box(holder, (0.036, 0.014, 0.0008), (SEAT[0], 0, -SEAT[2] - 0.0008), BOARDS)
        box(holder, (0.034, 0.012, board), (SEAT[0], 0, -SEAT[2] - 0.0016 - board), GREY)
        for part in ("tray", "rivets", "pins"):
            props.fit(self.spec, holder.add_body(name=part, pos=-SEAT * ROUND, quat=(0, 0, 0, 1)), HOLDER, part, friction=0.2)
        # Three turns, one behind the other, as a spring gives: each joint takes its share of the whole travel. In a row they are as stiff as the setting says.
        share, most, behind = (1 / 6, 2.5 / 6, 2.5 / 6), H["most_compression"], holder
        for i, part in enumerate(share, 1):
            k = 1000 * self.s["spring"] / part
            behind = behind.add_body(name=f"turn_{i}", pos=-SEAT * ROUND if i == 1 else (0, 0, 0), quat=(0, 0, 0, 1) if i == 1 else (1, 0, 0, 0))
            behind.add_joint(name=f"turn_{i}", type=SLIDE, axis=(-1, 0, 0), stiffness=k, damping=4e-4 * k, armature=0.005, limited=True,       # a turn weighs 0.07 g. Without this its stop gives way, and with 0.002 the stiffest spring still went 5 mm past it at 40 N
                             range=(0, most * part), solref_limit=(0.001, 1), solimp_limit=(0.9999, 0.9999, 0.001, 0.5, 2))
            props.fit(self.spec, behind, HOLDER, f"turn_{i}", friction=0.2)
        for g in behind.geoms:      # so light a coil gives way where it is touched: with the usual 4 ms its wire sank 0.6 mm into the battery
            g.solref = (0.001, 1)

    def steps(self):
        up = self.tip - min(self.tip, BELOW)        # how far above the middle of the cell the hand holds it
        gone = self.s["early"] / 100

        def put(x, z, lean, firm=False):
            """The hand, for a cell whose flat end stands at x and z, seen from the middle of a seated one, and whose button end is up by this angle."""
            along, over = np.array([np.cos(lean), 0, np.sin(lean)]), np.array([-np.sin(lean), 0, np.cos(lean)]) * ROUND
            middle = (np.array([x, 0, z]) + HALF * along) * ROUND
            there = (np.array([x + PAST - ENOUGH, 0, z]) + HALF * along) * ROUND

            def hand(v):
                at = v.at("holder")
                if not v.live:
                    return at + middle + up * over
                # The spring pushes back and the arm gives way. Whoever sees the cell pushes that much further.
                # Where the cell slides in the fingers instead, more push only makes it slide further, so there it stops.
                short = at + there - v.at("cell") if firm else np.zeros(3)
                slid = abs(v.carry("cell") @ (along * ROUND))
                return at + middle - v.carry("cell") + np.clip(FIRMER * short, -0.008, 0.008) * np.clip(2 - slid / SLIDES, 0, 1)
            return hand

        def turned(lean):
            return dict(grip=1, tilt=lean)

        front, back = FREE + 0.0015, -HALF - PAST       # the flat end: before it meets the spring, and with the spring pressed in
        low = CLIP + 0.0021 - 0.0005        # the flat end's middle as it goes in: the cell narrows below it, and there the clips leave room
        level = CLIP + BELOW + OVER       # as low as the fingers can take it
        lean = gone * LEAN - (1 - gone) * DOWN
        end = gone * low + (1 - gone) * (level - HALF * np.sin(lean))
        x, y = self.spots.get("one_finger", (0, 0))
        top = R + self.spots.get("closed_tip", self.tip)
        press = lambda z: lambda v: v.at("holder") + [-x, -y, top + z]

        def home(v):
            """Down to where a seated cell's top is; whoever sees the cell still standing higher presses further."""
            still = np.clip(v.at("cell")[2] - v.at("holder")[2], 0, 0.004) if v.live else 0
            return press(-0.0005 - 1.5 * still)(v)
        free = dict(yaw=self.spots.get("neutral", 0.0)) if "one_finger" in self.spots else {}
        return [
            Step("Reach over the battery", lambda v: v.at("cell") + [0, 0, up + 0.10]),
            Step("Lower the fingers", lambda v: v.at("cell") + [0, 0, up], speed=0.13, tol=0.002, wait=0.2),
            Step("Grip the battery", grip=1, wait=1, feel=True),
            Step("Lift it", lambda v: [*v.tcp[:2], up + 0.11], grip=1, speed=0.15),
            Step("Tilt it over the holder", put(front + 0.002, 0.045, LEAN), **turned(LEAN), speed=0.2, wait=0.3),
            Step("Flat end to the spring", put(front, low, LEAN), **turned(LEAN), speed=0.06, tol=0.001, wait=0.15, limit=1.5),
            Step("Push the spring back", put(back, low, LEAN, True), **turned(LEAN), speed=0.03, tol=0.001, wait=0.15, limit=1.2),
            *(Step("Lower the button end", put(back, low + k * (end - low), LEAN + k * (lean - LEAN), True), **turned(LEAN + k * (lean - LEAN)),
                   speed=0.03, tol=0.001, limit=LOWERING / TURNS) for k in np.arange(1, TURNS + 1) / TURNS),
            Step("Ease it against the contact", put(TOUCH - HALF, end, lean), **turned(lean), speed=0.02, tol=0.0008, wait=0.05, limit=0.5),
            Step("Let go", tilt=lean, wait=0.35),
            Step("Lift clear", lambda v: v.at("holder") + [0, 0, top + 0.035], speed=0.2),
            Step("Close the fingers", press(0.03), grip=1, wait=0.6, **free),
            Step("Press it home", home, grip=1, speed=0.03, tol=0.001, wait=0.4, limit=1.5, **free),
            Step("Lift off", press(0.06), grip=1, **free),
        ]

    def measure(self, m, d):
        cell = d.body("cell")
        centre, along = (cell.xpos - self.pos(d, "holder")) * ROUND, cell.xmat[::3] * ROUND
        ends = centre + np.outer([-HALF, HALF], along - [1, 0, 0])
        # Only the button on the front contact and the flat end on the spring count.
        where = lambda g: m.body(m.geom_bodyid[g]).name
        pressure = lambda end, part: sum(n for a, b, n in self.sim.contacts() for x, y in ((a, b), (b, a)) if x == m.geom(end).id and where(y) == part)
        load = min(pressure("button", "rivets"), pressure("sleeve", "turn_3"))
        speed = self.speed(d, "cell")
        return dict(error=1000 * np.linalg.norm(ends, axis=1).max(), compression=1000 * sum(float(d.joint(f"turn_{i}").qpos[0]) for i in (1, 2, 3)),
                    contact=load, height=self.height(m, d, "cell"), speed=speed, seated=left(self, m, speed <= 10 and load >= 0.2))

    def checks(self):
        return [("Both ends in position", "error", "<=", 2, "mm"),
                ("Spring compressed", "compression", ">=", 7, "mm"),
                ("Pressure at both terminals", "contact", ">=", 0.2, "N"),
                ("Battery stays still with the hand clear", "seated", ">=", 1, "cell")]
