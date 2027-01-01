# Robotics engine

Pick a body, a brain and a task, change the settings, press Run. You see the run in 3D and whether it did the job. On the page it is called Jig.

Everything here is simulated. The scenes are built for MuJoCo; a run can also be done in Drake, PyBullet or Genesis for a second opinion. Sizes, weights and friction are settings we chose, not measurements of real objects.

    python -m engine.get_models
    python -m engine.server 4954

Needs Python 3.12, `mujoco` 4.2.0 and `numpy`. Everything else is optional: `drake` and `pybullet` add their entries to the Simulator menu, `opencv-python` the camera brain, [`lerobot[dataset]` and PyAV](EXPORT.md) the export for training. Genesis needs a setup of its own and isn't in the menu. The robot models come from [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie) at `0b8773a`, downloaded by `get_models.py` into `models/` or the folder `ENGINE_MODELS` names.

One run without the page:

    python -c "from engine.run import run; r = run(dict(body='panda', brain='watch', task='tray', seed=1, settings=dict(shift=40)), False); print(r['passed'], r['why'], r['checks'])"

- `bodies.py`: the arms, their grippers, and how the hand is moved. [Bring your own arm](OWN-ROBOT.md).
- `brains/`: what decides the next move, one file each. Copy `brains/watch.py` to add one.
- `eyes.py`: the cameras a brain can ask for a picture from.
- `record.py`, `export.py`: an attempt as examples to train on, and a batch of them as a LeRobot dataset.
- `train.py`, `brains/trained.py`: train a brain on the page from runs that passed, with its record and its score.
- [Task reference](task-pages/README.md) and its [generator](task_pages.py). Find a job to copy, its settings and what it takes to pass. [Add your own job](OWN-JOB.md), from the objects on the table to the pass rule and replay.
- `run.py`: one attempt, start to finish, and the verdict.
- [`check_job.py`, `jobs/`](jobs/README.md): the check before a run, and jobs as text files with ranges and rules of their own.
- `batches.py`, `ranges.py`: many attempts from one click, spread over the ranges asked for.
- `sims/`: one file per simulator.
- `test_*.py`: the tests. `test_batches` is a plain script (`python -m engine.test_batches`), the others run with `python -m unittest engine.test_...`.
- `server.py`, `web/`: the page.

## What "passed" means

Each job has its own checks, such as "the block is in the tray, lying still, with the hand clear of it". They have to hold for the last moments of the run (half a second for most jobs), and the worst value in that time counts. What a job forbids, such as pressing a lever too hard, is checked in every reading, 50 a second. A spike between two readings isn't seen.

"Passed" doesn't say how. Beside it stand `tries` (a second grip after a miss is another try, whichever brain it is; a closing where one finger only brushes the part isn't counted as a miss), `drops` (how often the part fell out of the hand) and `slid` (how far it slid in the hand, in mm). A run is clean if it passed at the first try with no drop and at most 5 mm of slide. A failed run carries a `cause` in one word and a sentence in `why`. `pressed` says how hard the robot pushed against itself or the table, in newtons, held for a tenth of a second. `made_with` names the commit of Jig and the release of the simulator, which one needs to make a result again. `torque` (MuJoCo only) says for each arm joint how much its motor gave at most, and how much with the arm's own weight on top, which the engine otherwise carries for free; `over` is the share of the run in which both together were at least 2 percent more than the motor's limit, so where a real arm would have sagged. `knocked` says when a knock came; it is empty if the run was over first, and then the run says nothing about surviving one. None of these change the verdict.

### What the robot believes
A run can carry `believed`, numbers the brain has in mind where they differ from the real ones: `dict(settings=dict(size=44), believed=dict(size=40))` is a block of 44 mm that the robot takes for 40. The world, the checks and the knock keep the real numbers; the steps, the grip height and the stance come from the believed ones. That is the question behind measuring: how wrong may a number be before the job fails? A setting changed without `believed` is known to the brain, too. Where the thing stands isn't a belief of this kind: a brain that looks sees it, one that doesn't takes the usual spot.

A knock comes by the clock (`knock_at`, in seconds) or, with `knock_high` above 0, when the hand is that many millimetres above the part. By the clock the same knock finds a quick brain with the part already between its fingers, where it does nothing, and a slow one on its way down. By the height both get it at the same point of their work, so that is the one to use when brains are compared; between 60 and 150 mm it works as meant on a 40 mm block, under about 40 mm the fingers are already around it. Every knocked run says in `at_knock` how far the hand was above the part then and whether it touched it.

A knock is one of two kinds. Without `knock_push`, or with 0, the part is moved aside a little every step for 0.2 s, whatever is in the way: a part between the fingers goes into a finger, and the simulators don't agree on what happens then. With `knock_push: 1` it is pushed, a steady force on its centre of mass for the same 0.2 s, so a held part stays held. The setting is still a distance: the force is the one that slides the free part that far on the table in MuJoCo, worked out from the part's weight and the friction in the built scene, and the same force goes into every simulator. The run says in `push` the force in newtons, the impulse and the friction used; when the robot first touched the part after the push began (`touched_at_s`, None if not within a second); how far the part went along the push, with the knock's sign, read when it had come to rest or the robot touched it or a second had passed, whichever came first (`went_mm`, and `went_at_s` for when); and how far it leaned until the robot touched it (`lean_before_touch_deg`, and `tipped_before_touch` above 45 degrees). That is what the push did. `lean_deg` and `tipped` cover the whole second with the hand included: a hand that takes a cube and turns it counts there, so they don't say the push tipped it. With the hand 60 to 70 mm above a 40 mm block the fingers reach it about 0.2 s after the push begins, before it has slid its distance. It lands within a tenth of the distance for parts no taller than they are wide with friction up to 0.8; a taller one leans and comes short or falls (48 mm tall on 40 wide: 16 mm for 20; 60 mm tall: it falls). At friction 1.0 a cube leans too and goes less far than asked: the stack's blue block went 24 mm for 40 and leaned 35 degrees. A part with something lying on it hardly moves (the carried tray with its ball: 1.3 mm for 40). The rule is not bent for these; a list drops such rows by `lean_deg` and `tipped`. A twentieth more or less friction than the scene says turns 40 mm into 29 or 52. Only a loose part can be pushed: asking for it on a fixture, or in Genesis, is refused with a sentence. Old job files have no such line and run as before.

It can also carry `misplaced`, cameras that sit somewhere else than the brain takes them to be: `misplaced=dict(top=[10, 0, 0])` puts the top camera 10 mm to the right in its own picture (right, up, back, in mm; at most 100, on the wrist 20). It keeps its direction, and a look that varies the cameras comes on top. The script with a camera then misses by just that much. `unused_cameras` in the result names a moved camera this brain never looked through. In a job file it is a section, `misplaced:` with lines like `top: 10, 0, 0 mm`. The page has no field for `believed`, `misplaced` and `motors`, but it keeps them when it opens such a job, shows them under the grip force and can remove them.

A job file can end with a fixed list of runs, `cases:`, one per line: `far 3: shift=-95 mm, seed=3`. What a line does not name stays as under `settings:`. `python -m engine.cases FILE --brain watch camera` runs the same list for each brain and counts the passes per kind (here "far"), `--csv` writes every run. That is how brains are compared on the same hard starts. The page and `engine.verdict` do not run the list, and say so.

The same list of cases does not mean the same knowledge. Here the UR5e's live tracking script passed 4 of 4 when told how far to turn each lid. On the same jars it passed 2 of 4 when it expected half a turn every time. The second command adds `believed.turns` to every case.

```sh
jars='body: ur5e
brain: watch
task: jar
cases:
  jar 1: turns=0.4 turns
  jar 2: turns=0.5 turns
  jar 3: turns=0.6 turns
  jar 4: turns=0.7 turns'
printf '%s\n' "$jars" | python -m engine.cases /dev/stdin --workers 1
printf '%s\n' "$jars" | sed '/turns=/s/$/, believed.turns=0.5 turns/' | python -m engine.cases /dev/stdin --workers 1
```

## The brains

- **Script, blind**, **Script, one look**, **Script, live tracking**: they carry out the job's own list of steps and are told where things are by a position sensor, with an error you can set. They differ in how often they look.
- **[Script with camera](camera/README.md)**: finds the parts in overhead pictures and does the job from that. It never reads the position sensor.
- **[Small network, 10, 50 or 200 recordings](learned/README.md)**: trained on recordings of Script, live tracking doing the tray job, scored on starts they never saw. `python -m engine.learn` repeats the training and the scoring.
- **Diffusion Policy**: a published model trained on recordings, working from camera pictures. Our weights aren't in this repository, so it shows up only where you have trained your own.
- **[Chatbot](CHAT.md)**: a chatbot on the `codex` command line is told the job and the positions and answers with a list of moves. The conversation is shown with the result.
- **[Your own brain](#plug-in-your-own-brain)**: a Python file of yours, or any server that answers the readings with a hand command.

Any run can be recorded as examples (`record.py`), and a batch can be [exported as a LeRobot dataset](EXPORT.md) to train on.

`python -m engine.check` scores every arm and brain on every job. `python -m engine.check --settings` turns each setting from low to high and shows where the result changes.

Script, blind is meant to fail when a part is not where it believes. On the lever job it loses one more of its 20 starts on eight arms since 29 December 2026 (UR5e and Kinova Gen3 with either gripper, KUKA iiwa, xArm 7, the LEAP hand, ALOHA), each time on a start where the lever stands 20 to 35 mm away from where the brain believes it. That came with a pull that follows the handle's arc: over all robots and lever settings Script, live tracking went from 843 to 897 of 920 runs and Script, blind from 290 to 294. Catching the lever on those starts before was luck, so the lost start is not a setback.

Where two things touch, the object's own friction counts, not the fingertip's. The position error (called camera error until 30 December 2026) is a separate error for each object.

The [camera brain](camera/README.md) uses overhead pictures. The position error controls affect only the position sensor: a brain that looks through a camera itself, or never looks, is not touched by them, and a run says so (`unused_settings`, `uses.py`). For such a brain the matching setting is a camera out of place, `misplaced:` in a job file.

How hard each hand presses, per side: the Franka Hand starts at 50 N (30 to 70), the Robotiq 2F-85 at 127.5 N (20 to 235), ALOHA at 27.9 N. The xArm gripper is set to 32 N, though its manual says 30 at most. Most of them can be changed with a slider, and some of those ranges are our own estimates. How hard a hand really presses in the simulator depends on the part. The settings are in `bodies.py`, the makers' figures in `hands.py`, and `limits.json` has what was measured for five earlier setups.

## The bodies

[AgileX PiPER](PIPER.md) is optional. Install the Menagerie folder `agilex_piper` with its licence to offer the arm with its 70 mm gripper. A simulated 160 mm stand keeps its wrist inside its travel above the tray.

Eight single arms: Franka Panda, UR5e, xArm 7, Kinova Gen3, KUKA iiwa 14, and three small cheap ones on a stand, the SO-ARM100, the SO-101 and the Koch low-cost arm. Two arms with a fingered hand: the UR5e with a four-finger Allegro hand and the KUKA iiwa with a LEAP hand. Five with two hands, where a step says which hand moves: ALOHA (two small arms facing each other), the Franka FR3 Duo (two full-size arms on one stand), the Rainbow RB-Y1 (a torso with two arms and grippers), the Unitree G1 (hips fixed at the table edge, two three-finger hands) and PAL TALOS (a full-size humanoid with grippers, standing at the table edge).

They need these Menagerie folders: `franka_emika_panda`, `universal_robots_ur5e`, `robotiq_2f85`, `ufactory_xarm7`, `kinova_gen3`, `kuka_iiwa_14`, `trs_so_arm100`, `robotstudio_so101`, `low_cost_robot_arm`, `wonik_allegro`, `leap_hand`, `aloha`, `franka_fr3_duo`, `rainbow_robotics_rby1`, `unitree_g1`, `pal_talos`. `python -m engine.get_models` fetches them, and Tesollo's DG-5F-M hand for the UR5e from Tesollo's own repository. Its real pad friction is unknown.

Where they differ from the stock models, besides the grip forces above.
- How strong the joints are comes from the model files. Where we checked those against the makers' figures, ALOHA's joints are 2 to 8 times stronger than its servos, the KUKA iiwa and the fingers of the Allegro and LEAP hands have no limit at all, and the SO-ARM100 is allowed a little more than its servo gives. The Koch arm is corrected: each joint has the stall torque of its real servo (1.5 Nm on the first two, 0.52 Nm on the rest), and in place of the file's very heavy joints a light inertia and friction that we assumed, since no maker's figure exists. We estimate its grip at 12.5 N per side on a 40 mm block.
- Joint servos are stiffer than in the model files on the three small arms, ALOHA and TALOS; finger servos are softer on the G1; the Allegro and LEAP finger stiffness is a value we chose; the RB-Y1's last wrist joint and fingers have less damping.
- Fingertips of the small arms, ALOHA, the G1 and TALOS get the same contact stiffness as the other grippers. The Duo's Panda grippers and TALOS's grippers have one flat pad per finger in place of the stock contact shapes. On the RB-Y1 one jaw's mesh is turned so both pads face inwards, its jaws are tied to move in step, and the wrist collides with its real surface instead of a round cover.
- The humanoids and the RB-Y1 do not balance, walk or drive: legs, wheels, waist, torso and head are frozen in a working pose, and their table is shortened so they can stand at its edge. The G1, TALOS and the small arms stand in a different place for some jobs; each body's row says where.
- The small arms and the G1 lean the hand instead of pointing it straight down when they reach far. The fingered hands and the G1 use a different finger pose for some jobs, kept in the body's row.

Not every body can do every job. A one-armed body stops a two-handed job with "This move needs a second hand." `python -m engine.check <job> <body>` counts it for any pair. The menus mark the jobs a robot can't do and the ones it has never passed (`never.json`). The same file lists the pairs that passed at least 19 of 20 starts; for those, with the usual settings, the check doesn't warn that something might be too close.

## A scanned object

The block in the tray and stack jobs can be a scanned thing: a mesh file (.obj with its picture, .stl, .ply or .glb) and its weight and friction. On the page it is the third shape under "Add your own object".

    python -m engine.scans bottle.obj --name "Mustard bottle" --licence "own scan" --texture bottle.png

It answers with the size it read (check it: units and which way is up are where scans go wrong, `--unit mm`, `--up y`; a scan made from photos has no unit at all, then give its real longest side, `--longest 95`), puts the thing down on a table and keeps it the way it comes to rest, and prints the line that runs it. A run names the shape with `scan`, beside its name:

    python -c "from engine.run import run; r = run(dict(body='ur5e', brain='watch', task='tray', seed=1, object='Mustard bottle', scan='mustard_bottle', settings=dict(mass=603, grip=0.55)), False); print(r['passed'], r['why'])"

What is what. The surface is the scan's, with the colours of its picture. The simulator touches a simpler shape: convex pieces cut from the scan (with the `coacd` package; without it one convex hull, which fills a mug), and how far those are from the scan is written down with each shape. Width, depth and height are the box around the scan as it stands. The centre of mass and the inertia are worked out as if the thing were one material all through, which is a guess for a half-full bottle. A scanner doesn't see the underside: where a thing rests on a flat, the lowest 2 mm are made one flat, and the shape says so. Weight and friction are yours to give; friction is a guess for every example here.

The hand takes it where the shape says: two faces opposite each other that the pads fit on, inside the opening and within the fingers' reach below the top, as near the centre of mass as they come (`scan_grip.py`). Where it finds none, the run ends before it starts, with the reason: the Panda's fingers reach 39 mm below a thing's top, and on a 191 mm bottle that is only the cap. `take='box'` in a run makes the hand close where it would on the box around the scan instead. A scan also runs in Drake and PyBullet, and the run says what a count against MuJoCo found there, or that there is none yet; Genesis refuses it. The check before a run has no measurements for scanned shapes yet, and says so. Prepared shapes are kept outside this repo, in `ENGINE_SCANS` or `scans/` beside the runs. The example scans are from the YCB set (CC BY 4.0); `scans/SOURCES.md` has the licence as read at the source and each object's published numbers. Needs `scipy`.

## Plug in your own brain

[Connect a separate program over HTTP](OWN-BRAIN.md) for a runnable Panda example, the readings, command limits and common errors.

### Start Jig and load a Python file

From the repository root, use the Python environment above. Set `ENGINE_MODELS` to your Menagerie folder. For the Panda it must contain `franka_emika_panda`.

```sh
ENGINE_BRAINS=examples/python python -m engine.server 4972
```

Open [Jig](http://127.0.0.1:4972/). Choose **Franka Panda**, **Put the block in the tray**, **MuJoCo** and **Python tray example**. Press **Run** with the default settings.

To add your own brain, copy [my_tray.py](../examples/python/my_tray.py) to `my_brains/pick.py`. Change its name, description and `act` method. Restart with `ENGINE_BRAINS=my_brains python -m engine.server 4972` after each edit. Only load trusted files. Jig imports every `.py` file in that folder except names starting with `_`. The filename without `.py` gives the brain its key. Set a unique `key` on each class if you put several in one file.

Jig calls `act(now)` every 0.02 simulated seconds. Read [Now and Move](brains/base.py) for the fields. Use `self.task.body`, `self.task.name` and `self.task.about` for the robot and job. Call `now.photo("top")` for a 240 × 320 × 3 array of RGB bytes. You can also ask for `front`, `wrist` or `top_close`.

Look up [your task](task-pages/README.md) for the names in `now.seen`, the point each tracks and where to aim. For example, the [jar](task-pages/jar.md) gives you the jar’s position even after you lift the lid.

Return `Move(pos, yaw=0, grip=0, speed=0.35, tilt=0, hand=0)` in the same units as HTTP. Python allows tilt and skips HTTP range checks and reply deadlines. Set `self.notes` to a list of title and text pairs to show up to 12 with the result. Set `self.done = True` when finished and keep returning the final move while the scene settles.

For an HTTP program on another computer, start Jig with the exact hosts and ports allowed, for example `ENGINE_BRAIN_HOSTS=lab.example:8000,lab.example:8001`. Jig connects directly over unencrypted HTTP. Use a trusted network. The address is saved with the run.

[Run a trained ACT controller](../examples/README.md) through the same connection or try the offline SmolVLA timing probe.
