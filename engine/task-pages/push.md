# Push the block to the mark (`push`)

Slide the orange block onto the blue cross and leave it there.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["block"]` | Geometric centre of the part | `(0.48, -0.14, 0.02)` |
| `now.seen["mark"]` | Centre of the cross at table level | `(0.48, 0.12, 0)` |

`shift` moves `mark` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Match `block` to `mark` in x and y. The mark is the part that moves with `shift`.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Block is centred on the cross (`off`) | At most 7 mm off (depends on `tol`) | Last 0.5 s |
| Block stays on the cross with the hand clear (`placed`) | At least 1 block | Last 0.5 s |

A cylinder takes its depth from its diameter. Keep the weight offset strictly inside the part, less than half the longer horizontal dimension from the centre.

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: push
body: ur5e
brain: watch
task: push
settings:
  shape: 0
  size: 80 mm
  depth: 70 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `shape` | Shape (0 is a box, 1 a cylinder) | — | 0 | 0 to 1 | 1 | No |
| `size` | Width or diameter | mm | 80 | 20 to 120 | 1 | Yes |
| `depth` | Depth (0 is the same as the width) | mm | 70 | 0 to 120 | 1 | Yes |
| `height` | Height (0 is the same as the width) | mm | 40 | 0 to 160 | 1 | Yes |
| `offset` | Weight off centre, along the longer side | mm | 0 | -50 to 50 | 1 | Yes |
| `mass` | Block weight | g | 200 | 50 to 4000 | 50 | Yes |
| `friction` | Table friction | — | 0.75 | 0.01 to 1.5 | 0.01 | Yes |
| `tol` | How close to the centre | mm | 7 | 1 to 30 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/push.py) · [Page generator](../task_pages.py)
