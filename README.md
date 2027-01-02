# Jig

An agentic robotics simulator / trainer. You pick a robot, a brain and a job, change the settings and press Run. You see the run in 3D and whether the robot did the job, with the reading behind every check.

![The hall: every job you ran stands on its own bench](docs/hall.jpg)

## What you can do with it

- Run 33 jobs (put a block in a tray, hang a mug, wind a crank, thread a nut onto a bolt) with 20 robots, from small cheap arms to humanoids at a table. Not every robot can do every job; the menu says which.
- Let a script, a small network, a chatbot or your own program control the robot, and compare them on the same starts.
- Move, knock or swap things, make them heavier or more slippery, and run 20 variations at once.
- Get told before a run what may go wrong: a grip too weak, a reach too short.
- Train a small network from runs that passed, on the page, and see its score (needs `pip install torch==2.15.0`). Export runs as a LeRobot dataset (needs [LeRobot](engine/environment/README.md)).
- Run the same job in Drake or PyBullet too, if you install them.
- Add [your own robot](engine/OWN-ROBOT.md), [job](engine/OWN-JOB.md), [brain](engine/OWN-BRAIN.md) or [simulator](engine/OWN-SIMULATOR.md).

## Install and start

You need Python 3.12 or newer, on a Mac or Linux. Check with `python3 --version`. If it's older, install a newer one from python.org or with `brew install python`, and open a new terminal.

    git clone https://github.com/andududu/jig && cd jig
    python3 -m venv .venv && . .venv/bin/activate
    pip install -r requirements.txt
    python -m engine.get_models panda

One job from the command line, a few seconds:

    python -m engine.check_job engine/jobs/tray.job --run

The page, on http://127.0.0.1:4954 (Ctrl+C stops it):

    python -m engine.server

## The robots' models

They belong to their makers and aren't in this repository. `python -m engine.get_models` downloads all of them (about 480 MB) into `models/`, or into the folder `ENGINE_MODELS` names; add names to get only some. Each folder brings its maker's licence. A robot you haven't downloaded is listed on the page as "Not downloaded".

| What | From | Commit | Licence |
| --- | --- | --- | --- |
| Franka Panda, FR3 Duo; SO-ARM100, SO-101; Koch; Rainbow RB-Y1; PAL TALOS | [MuJoCo Menagerie](https://github.com/google-deepmind/mujoco_menagerie) | `0b8773a` | Apache 2.0 |
| UR5e, Robotiq 2F-85, xArm 7, Kinova Gen3, KUKA iiwa 14, Allegro Hand, ALOHA, Unitree G1 | MuJoCo Menagerie | `0b8773a` | BSD |
| LEAP Hand, AgileX PiPER | MuJoCo Menagerie | `0b8773a` | MIT |
| Tesollo DG-5F-M hand | [Tesollo](https://github.com/tesollodelto/tesollo_model) | `2ce9aca` | BSD |

## What it can't do

- Everything is simulated. A pass says nothing yet about a real robot. Many frictions are our guesses.
- Flat fingers still hold things against turning about one and a half to two and a half times as firmly as even pressure would. That comes from how MuJoCo handles contacts.
- No walking and no driving: the humanoids stand still and work with their arms.
- The page has no login. It listens on your own computer only; don't put it on the internet.
- The larger models trained on camera pictures aren't included. Their code is.
- Tested on Macs. On Linux it hasn't been tried as a whole.

## What changed

**2 January 2027**

- Fingers no longer get extra help against turning. That was a number we had made up. Only the clamp, the table knife and uploaded shapes keep a small one, which is an estimate. Some robots fail at things they used to manage, and every pair of robot and job was counted again.
- The battery, its holder, the nut and the bolt are built from their makers' data sheets.
- Forces are read at every step of the simulation and not 50 times a second, so a short hard push counts. Some robots now fail at the long crank because of it. The light switch is pressed more gently, and the cupboard door is let go of differently.
- The form says how often the script with the camera passed each of its jobs, robot by robot.

More about how it works is in [engine/README.md](engine/README.md). Our code is under the [MIT licence](LICENSE); what comes from others is listed in [THIRD-PARTY.md](THIRD-PARTY.md). Makers' names are used only to say what is simulated.
