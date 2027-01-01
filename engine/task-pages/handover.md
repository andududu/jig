# Pass the block from one hand to the other (`handover`)

Take one end, let the other hand grip the free end in midair, then set the block on the green mark. Needs two arms.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the Franka FR3 Duo before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["block"]` | Centre of the block | `(0.46, -0.14, 0.021)` |
| `now.seen["mark"]` | Centre of the green pad | `(0.86, 0.41, 0.001)` |

`shift` moves `block` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Pass the block in midair, then centre it on `mark` with its long side along y.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Both hands held the block in the air (`shared_centre_z`) | At least 80 mm above the table at the block centre | Last 0.5 s |
| Block fits over the green mark (`overhang`) | At most 0 mm beyond the mark | Last 0.5 s |
| Block lies flat on the mark (`from_place`) | At most 3 mm from its resting place | Last 0.5 s |
| Block stays on the mark with both hands clear (`placed`) | At least 1 block | Last 0.5 s |

## Copy this job

Franka FR3 Duo. Two arms on one stand, each with a Panda gripper. Omitted settings keep their defaults.

```text
job: handover
body: duo
brain: watch
task: handover
settings:
  mass: 70 g
  grip: 0.8
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `mass` | Block weight | g | 70 | 20 to 1500 | 10 | Yes |
| `grip` | Block friction | — | 0.8 | 0.02 to 1.5 | 0.02 | Yes |

### Shared settings

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `shift` | Moved from its usual spot | mm | 60 | -100 to 100 | 5 | Yes |
| `knock` | Knocked while the arm is on its way | mm | 0 | -60 to 60 | 5 | Yes |
| `knock_at` | Time of the knock | s | 0.6 | 0.2 to 6 | 0.1 | Yes |
| `knock_high` | Or knocked when the hand is this far above | mm | 0 | 0 to 200 | 5 | Yes |
| `knock_push` | Knocked by a push | — | 0 | 0 to 1 | 1 | No |
| `look` | Vary the light, colours and cameras | — | 0 | 0 to 1 | 1 | No |
| `blur` | Position error, steady | mm | 0 | 0 to 30 | 1 | Yes |
| `shake` | Position error, jumping | mm | 0 | 0 to 30 | 1 | Yes |

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/handover.py) · [Page generator](../task_pages.py)
