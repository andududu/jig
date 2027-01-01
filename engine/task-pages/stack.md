# Stack two blocks (`stack`)

Put the orange block on top of the blue one and leave it standing.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["block"]` | Centre of the orange block | `(0.46, -0.17, 0.0225)` |
| `now.seen["base"]` | Centre of the blue block | `(0.48, 0.15, 0.0225)` |

`shift` moves `base` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Match the x and y of `base` and set `block` one block height above it.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Orange block is centred on the blue one (`off`) | At most 12 mm off (depends on `tol`) | Last 0.5 s |
| It rests on top (`from_place`) | At most 3 mm from a place on top | Last 0.5 s |
| Speed of the faster block (`speed`) | At most 10 mm/s | Last 0.5 s |
| Stack stands with the hand clear (`stacked`) | At least 1 stack | Last 0.5 s |

A cylinder takes its depth from its diameter. Keep the weight offset strictly inside the part, less than half the longer horizontal dimension from the centre.

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: stack
body: ur5e
brain: watch
task: stack
settings:
  shape: 0
  size: 45 mm
  depth: 0 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `shape` | Shape (0 is a box, 1 a cylinder) | — | 0 | 0 to 1 | 1 | No |
| `size` | Width or diameter | mm | 45 | 20 to 120 | 1 | Yes |
| `depth` | Depth (0 is the same as the width) | mm | 0 | 0 to 160 | 1 | Yes |
| `height` | Height (0 is the same as the width) | mm | 0 | 0 to 220 | 1 | Yes |
| `offset` | Weight off centre, along the longer side | mm | 0 | -50 to 50 | 1 | Yes |
| `mass` | Block weight | g | 100 | 20 to 1000 | 20 | Yes |
| `tol` | Allowed offset | mm | 12 | 3 to 20 | 1 | Yes |
| `taken` | What the hand takes, moved too | mm | 0 | -100 to 100 | 5 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/stack.py) · [Page generator](../task_pages.py)
