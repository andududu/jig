# Sort by colour (`sort`)

Put each orange block in the orange tray and each blue block in the blue tray.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["block1"]` | Centre of the orange block | `(0.5, 0, 0.02)` |
| `now.seen["block2"]` | Centre of the blue block | `(0.425, 0.068, 0.02)` |
| `now.seen["block3"]` | Centre of the orange block | `(0.425, -0.068, 0.02)` |
| `now.seen["block4"]` | Centre of the blue block | `(0.575, 0.03, 0.02)` |
| `now.seen["orange"]` | Centre of the orange tray base | `(0.48, 0.24, 0.004)` |
| `now.seen["blue"]` | Centre of the blue tray base | `(0.48, -0.24, 0.004)` |

`shift` moves `block1` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Use `self.task.blocks()` for each name, colour and usual x and y. Aim at `now.seen[colour]`. The names run from `block1` up to `block5` according to `count`, alternating from orange.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| On the floor of the matching tray (`inside`) | At least 4 blocks (depends on `count`) | Last 0.5 s |
| Still in the right tray after release (`settled`) | At least 4 blocks (depends on `count`) | Last 0.5 s |

A cylinder takes its depth from its diameter. Keep the weight offset strictly inside the part, less than half the longer horizontal dimension from the centre.

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: sort
body: ur5e
brain: watch
task: sort
settings:
  shape: 0
  size: 40 mm
  depth: 0 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `shape` | Shape (0 is a box, 1 a cylinder) | — | 0 | 0 to 1 | 1 | No |
| `size` | Width or diameter | mm | 40 | 20 to 70 | 1 | Yes |
| `depth` | Depth (0 is the same as the width) | mm | 0 | 0 to 70 | 1 | Yes |
| `height` | Height (0 is the same as the width) | mm | 0 | 0 to 160 | 1 | Yes |
| `offset` | Weight off centre, along the longer side | mm | 0 | -50 to 50 | 1 | Yes |
| `count` | Number of blocks | — | 4 | 2 to 5 | 1 | Yes, rounded to a whole number |
| `mass` | Weight of each block | g | 80 | 20 to 1200 | 20 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/sort.py) · [Page generator](../task_pages.py)
