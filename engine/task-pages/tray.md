# Put the block in the tray (`tray`)

Pick up the block, carry it over and let go of it inside the tray.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["block"]` | Geometric centre of the part | `(0.48, -0.18, 0.02)` |
| `now.seen["tray"]` | Centre of the tray base, halfway through its thickness | `(0.48, 0.2, 0.004)` |

`shift` moves `block` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Match the x and y of `tray`. Lower the part until its underside rests on the tray floor.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Block is over the tray (`off`) | At most 61 mm from the middle (depends on `depth`, `size`) | Last 0.5 s |
| Block is down on the tray floor (`from_place`) | At most 1 mm from a place on the tray floor | Last 0.5 s |
| Block speed at the end (`speed`) | At most 10 mm/s | Last 0.5 s |
| Block left in the tray with the hand clear (`placed`) | At least 1 block | Last 0.5 s |

A cylinder takes its depth from its diameter. Keep the weight offset strictly inside the part, less than half the longer horizontal dimension from the centre.

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: tray
body: ur5e
brain: watch
task: tray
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
| `size` | Width or diameter | mm | 40 | 20 to 120 | 1 | Yes |
| `depth` | Depth (0 is the same as the width) | mm | 0 | 0 to 160 | 1 | Yes |
| `height` | Height (0 is the same as the width) | mm | 0 | 0 to 220 | 1 | Yes |
| `offset` | Weight off centre, along the longer side | mm | 0 | -50 to 50 | 1 | Yes |
| `mass` | Block weight | g | 100 | 20 to 4000 | 20 | Yes |
| `grip` | Block friction | — | 0.8 | 0.1 to 1.5 | 0.1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/tray.py) · [Page generator](../task_pages.py)
