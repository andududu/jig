# Set the table (`table`)

Put the fork to the left of the plate, the knife to the right and the mug above the knife.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["mug"]` | Centre of the mug body, excluding the handle | `(0.57, -0.25, 0.0406515)` |
| `now.seen["fork"]` | Grip point along the fork handle | `(0.45, 0.34, 0.00690434)` |
| `now.seen["knife"]` | Grip point along the knife handle | `(0.350072, -0.215, 0.00804246)` |

`shift` moves `mug` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Use `self.task.PLACES[name]` for the fixed (x, y) targets in metres, mug `(0.625, -0.072)`, knife `(0.413019, -0.066)`, fork `(0.413366, 0.256)`. Point the tines and blade along +x.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Fork on the left (`fork_from_place`) | At most 12 mm from its place (depends on `tol`) | Last 0.5 s |
| Knife on the right (`knife_from_place`) | At most 12 mm from its place (depends on `tol`) | Last 0.5 s |
| Mug above the knife (`mug_from_place`) | At most 12 mm from its place (depends on `tol`) | Last 0.5 s |
| Table set with the mug upright and the hand clear (`placed`) | At least 1 place setting | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: table
body: ur5e
brain: watch
task: table
settings:
  tol: 12 mm
  grip: 0.5
  stray: 5 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `tol` | How far off is allowed | mm | 12 | 0.1 to 25 | 0.1 | Yes |
| `grip` | Friction of mug, fork and knife | — | 0.5 | 0.1 to 1 | 0.01 | Yes |
| `stray` | Fork and knife off their spots | mm | 5 | 0 to 15 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/table.py) · [Page generator](../task_pages.py)
