# Bring a job to Jig

Could the robot pass by dropping a part in the right place? Write that failure down first. Everything here is simulated.

## Set the table

Open your local copy of Jig. Paths start in the folder containing `engine/`. Use Python 3.12 with NumPy, MuJoCo 4.2.0 and Pillow. Set `ENGINE_MODELS` to your MuJoCo Menagerie folder containing `franka_emika_panda`.

Copy [peg.py](tasks/peg.py) to `engine/tasks/coin.py`. The lowercase filename gives the key. Jig imports every module there on startup. Keep one Task subclass. Rename it, change `name`, `about`, `MOVES` and `THING`, remove old presets and choose your own `FIELDS`. Each tuple gives key, label, default, minimum, maximum, slider step and unit. Use `self.s["gap"]` for a setting. Convert millimetres to metres before building.

* `usual()` returns the unshifted centres or landmarks as NumPy vectors keyed by body name. The robot faces +x. The table is at z = 0.
* In `build(w)`, use [loose and fixed](tasks/base.py) for the part and fixture. Build the pocket from walls with a real opening between them. A box takes half sizes, a local centre, colour, mass in kg and friction.
* The peg example shifts the hole. Remove `TAKES` to drop the extra peg slider. Set `MOVES = THING = "coin"`. Jig adds `shift` along y once and applies knocks there. To vary the fixture too, add `[0, -self.s["shift"]/2000, 0]` to its position in `build`. Check both ends of the default ±100 mm range for overlap.

In `build(self, w)`, give the coin two names. Jig tracks the body `coin`. The grip check looks for its contact shape `disc`. Add `CYL` to the imports from `.base`. The cylinder stands along its local z axis. In `usual()`, place the centre of `coin` half its height above the table. These dimensions and mass are guesses for practice.

```python
self.inserted = False
radius, half_height = 0.018, 0.014
body = loose(w, "coin", self.usual()["coin"])
body.add_geom(name="disc", type=CYL, size=(radius, half_height, 0), mass=0.045)
```

## Decide what passes

Write `measure(m,d)` before `steps()`. Return named numbers from the actual bodies. For a slot, measure depth, sideways error and tilt. Check that the coin stays inside after release. See [nut.py](tasks/nut.py) for measuring a turn and `left(self, m, ready)` for checking contact. Test speed separately.

To reject a dropped coin, remember whether the Panda still held it as it entered the pocket. In `measure`, set `inside` when the coin fits between the walls and its bottom is below the rim. Then check both fingers.

```python
disc = m.geom("disc").id
touching = {m.body(m.geom_bodyid[x]).name
            for a, b, _ in self.sim.contacts()
            for x, y in ((a, b), (b, a)) if y == disc}
pinched = {"r_left_finger", "r_right_finger"} <= touching
self.inserted = inside and (self.inserted or pinched)
```

The grip counts after release, until the coin comes out. Return `guided=int(self.inserted)` and `released=left(self, m, seated)` alongside speed. Set `seated` from the required depth, alignment and tilt. Require both flags to be 1. The finger names are specific to the Panda. Adapt the check before using another hand.

Each row in `checks()` gives label, reading key, comparison, limit and unit. Use `<=` or `>=` for the last half second, `never >` for the entire attempt. Jig samples every 20 ms. Give other readings units in `UNITS` for CSV. Explain each limit. Try a crooked part, a shortcut and a held finish like [these tests](test_nut.py). Keep a positive example too.

## Move the hand

Return a list of [Step](brains/base.py) objects. Approach, lower, close, lift, align, insert, release and withdraw. A target such as `lambda v: v.at("coin") + [0,0,0.1]` aims the point between the fingers. Leave the target out to stay there. Repeat `grip=1` through the carry. Use `feel=True, wait=1` when closing. Speed is m/s, yaw radians and wait seconds. At zero yaw the jaws close along y. Live tracking updates targets throughout a step. Lift to an absolute height with `lambda v: [*v.tcp[:2], 0.16]`. A relative lift target keeps rising. Subtract `v.carry("coin")[:2]` from the destination’s x and y to correct a loose grip.

## Check it

    python -c "from engine.run import run; r=run(dict(body='panda', task='coin', brain='watch', seed=77, settings=dict(shift=13.75))); print(r['passed'], r['why'], r['checks'])"

In [task_pages.py](task_pages.py), match `POINTS` to every `usual()` key. Add aiming advice in `GOALS` and a target in `destination()`. The usual example arm is a UR5e. Its fingers have different names, so it cannot pass the check above. In `page()`, replace the line that chooses `body` to give the coin the same Panda as the clamp.

```python
body = "duo" if kind.HANDS == 2 else "panda" if key in ("clamp", "coin") else "ur5e"
```

Add the key to `GROUPS` in [picker.js](web/picker.js) and check `AREAS` in [hall.js](web/hall.js). Before making the picture, add `"coin": dict(at="Insert+0.45")` to [MOMENTS](task_pictures.py). Match the step name exactly. The picture uses the usual start. If you plan to count [the standard starts](sims/table.py), commit your pass rule and prediction first.

    python -m engine.task_pages
    python -m engine.task_pictures coin
    python -m unittest engine.test_task_pages engine.test_task_pictures

Open `engine/task-pages/coin.md` and check that **Copy this job** says `body: panda`. The page tests can pass with the wrong arm. Make the picture again after changing the step or timing.

Restart Jig. Select the new task and change a setting. Below the player, open **Job file** and choose **Save job**. Press **Run**, scrub through the replay and select **CSV** beside the verdict to see every reading. Switch tasks, then choose **Open job** and check that your setting returns.

Use `MODEL_LIMIT` for a short note under the task picker explaining what a pass cannot prove. Its first sentence stands there, so make it short; the rest is behind the small i. List your guesses. Measure dimensions with calipers, mass with scales, friction with a pull gauge under known load, and turning resistance with a torque gauge. [The nut example](NUT.md) records what the model leaves out. `NOTES = dict(key="…")` puts a sentence behind the small i beside one setting.
