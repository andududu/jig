# Scoop the beads (`scoop`)

Scoop beads from the tub and tip them into the green bowl. The beads stand in for powder.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["scoop"]` | Grip point on the handle | `(0.43, -0.3, 0.065)` |
| `now.seen["tub"]` | Centre of the tub footprint at table level | `(0.5, 0, 0)` |
| `now.seen["bowl"]` | Centre of the bowl footprint at table level | `(0.55, 0.19, 0)` |

`shift` moves `scoop` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Take beads from `tub` and tip them over `bowl`. There are no individual bead readings.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Beads in the bowl (`inside`) | At least 4 beads (depends on `need`) | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: scoop
body: ur5e
brain: watch
task: scoop
settings:
  need: 4
  size: 18 mm
  width: 76 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `need` | Beads to put in the bowl | — | 4 | 1 to 10 | 1 | Yes |
| `size` | Bead diameter | mm | 18 | 4 to 22 | 2 | Yes |
| `width` | Scoop width | mm | 76 | 28 to 108 | 4 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/scoop.py) · [Page generator](../task_pages.py)
