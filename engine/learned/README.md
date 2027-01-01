# Learning the Panda tray job

Pick **Franka Panda**, a brain called **Learned from … examples**, and **Put the block in the tray**. Press **Run**. The verdict describes that run. The Brain menu uses networks trained with different block sizes, bumps and sensor errors. The two tables below the verdict compare them and the earlier, simpler networks with **Script, live tracking**, the teacher.

These are separate trials on a simulated Panda. Each uses its own recordings for training. The networks read positions from a sensor. No real robot or camera images were used.

| Setting | Only moved sideways | Mixed situations |
| --- | --- | --- |
| Starting shift | −100 to 100 mm | −100 to 100 mm |
| Block width | 40 mm | 20 to 65 mm |
| Sideways knock while reaching | None | −60 to 60 mm |
| Fixed sensor error | None | 0 to 10 mm |
| Fresh noise on each reading | None | 0 to 3 mm standard deviation per horizontal axis |

The other settings stay at their defaults. In the mixed experiment a seed determines the settings and sensor errors. The networks never receive the seed, the chosen width or the error settings. They see the measured positions, including how high the centre of the block sits above the table.

## Reproduce the comparison

Set up the models as in the [engine guide](../README.md). Install PyTorch in the training environment. From the repository root, run

    python -m engine.learn

This records fresh attempts in memory and rebuilds both comparisons. Use `--only shift` or `--only mixed` to run just one. The sideways experiment saves three NumPy weight files and `scores.json` here. The mixed experiment saves its own copies under `mixed/`. Restart the page server to pick up new tables. The page itself needs no PyTorch. Training and scoring run in one process.

[The split](../starts.py) fixes the order of candidate starts, separate tuning starts, and the same 50 test starts for every brain within each experiment. Every training and tuning position is more than 2 mm from every test position. The smaller training sets are prefixes of the larger ones. A single example is a whole successful teacher attempt.

## What the network learns

At each reading, the network sees the hand, all object positions in alphabetical order, its last command, how long that command has held, and how far the hand is from the last target. It picks a command and a stop signal. The horizontal target is relative to a point it can see or to its hand, so it can follow a moving object.

Both trials use the same network design. Training groups recorded commands by the nearest horizontal reference point, height rounded to centimetres, turn, grip, speed and stop signal. Each group uses the mean recorded offset and values. A network with two hidden layers learns to choose among these groups. Of each 256 training rows, 32 are drawn specifically from command changes. These are repeated readings from the same examples. There are no extra teacher corrections, augmented examples or task steps. A time limit of twice the longest training recording stops a network that never signals done.
