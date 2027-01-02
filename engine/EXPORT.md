# Train on simulated runs

To keep the run you just watched, choose **Film** for a movie, **CSV** for the readings or **JSON** for the whole run. The **Training data** button appears on a batch of variations.

## Download a training set

Try **Franka Panda**, **Script, live tracking** and **Put the block in the tray**. Press **Run 20 variations**. When the batch finishes, choose **Training data** to download a LeRobot ZIP. This needs a brain Jig can replay automatically and the dataset packages below.

Jig films each completed attempt again with its saved settings and seed. It stops if a pass becomes a failure or a failure becomes a pass. When the batch saved final positions, Jig also stops if the active hand or any tracked object ends up more than 1 mm from its original final position. Older batches without those positions get only the pass or fail check. Different paths and pictures can still give the same result.

Unpack the ZIP. In the Python example below, set `root` to the folder containing `meta/starts.json`.

    from lerobot.datasets import LeRobotDataset

    runs = LeRobotDataset("local/engine", root="tray-data", video_backend="pyav")
    print(runs[0]["task"], runs[0]["action"])

## Set up LeRobot and try one new attempt

Check the Python environment that starts Jig. LeRobot needs its dataset packages, including `datasets` and PyAV (`av`).

    python -c "import datasets, av; from lerobot.datasets import LeRobotDataset"

If an import fails, run `python -m pip install 'lerobot[dataset]==0.7.0' av` in that environment and restart Jig.

From the repository root, use the same robot models as Jig and a fresh output folder. This creates new starts. A seed alone cannot recover the exact run you watched.

    python -m engine.export --task tray --brain watch --body panda --runs 1 --seed 0 tray-data
    python -m engine.test_export tray-data

The second command replays the attempt and compares the first, middle and last saved readings, hand commands and pictures with the replay. It also checks the shapes of a training batch. For a larger set, change `--runs 1` to `--runs 50` and choose a new folder. The checker samples the first, middle and last attempts.

## What one example contains

LeRobot writes one episode per attempt, including failures. Each row pairs a reading with the command the brain gave at that instant. The simulator makes decisions 50 times a second. The export takes every fifth decision and both camera pictures at that instant, giving 10 frames a second. The frames are evenly spaced, including during pauses.

**Keep frames where the arm barely moves.** The fingers can close in just a few frames as the arm slows down. Dropping those frames can hide the grasp.

- `observation.state` holds hand x, y and z in metres, hand turn in radians, gripper closure from 0 open to 1 shut, then the measured joint angles in radians. On the Panda those are `r_joint1` through `r_joint7`. The actual joint names are in the feature metadata for each arm. In a job for two hands the position is that of the hand that moved last. The turn, the closure and the joint angles are always the first arm's; the second arm's aren't in the dataset yet.
- `observation.environment_state` holds the position sensor readings, including the selected sensor error, in metres. The tray job lists the block and then the tray, each in x, y, z order.
- `observation.images.top` and `observation.images.front` are simulated colour video. The sensor error changes the reported positions, not the pictures.
- `action` follows `engine.record.COMMAND`. It gives the target x, y and z in metres, turn in radians, requested gripper closure and speed limit in metres per second. Jobs that lean the hand, such as pouring and scooping, have a seventh number: the tilt away from straight down, in radians. Jobs for two hands end with the hand the command is for, 0 or 1. The names are in the feature metadata.
- `task` names the job. `success` repeats the attempt's final pass (1) or fail (0) on each row. Keep it out of the policy inputs.

## Keep test starts separate

The command shuffles whole-millimetre offsets across the table without replacement until it exhausts them. Every other attempt varies one other setting. These offsets are separate from the fractional positions held back in the Panda tray experiment. The page uses the variations it already showed you.

`meta/starts.json` lists every episode index, complete configuration, simulation seed, frame count and outcome. In a page download, `replay_check` says which comparisons passed. `final_positions_mm` gives simulated positions at the verdict, which can come after the last picture.

When splitting, keep matching starts together, including repeated offsets from the page. A different seed alone does not guarantee new positions.
