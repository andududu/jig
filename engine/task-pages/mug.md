# Hang the mug (`mug`)

Slide the handle over the peg and let go. The mug has to stay hanging. Jig uses a scan of a real mug from the YCB set, maker unknown.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["mug"]` | Centre of the cup body, excluding the handle | `(0.47, -0.17, 0.0406515)` |
| `now.seen["rack"]` | Root of the peg on its axis | `(0.59, 0.14, 0.17)` |

`shift` moves `rack` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** The peg extends from `rack` along its local −y direction for `length` mm. Use `self.task.YAW` for the rack angle in radians.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Peg passes through the handle (`depth`) | At least 1 mm past the middle | Last 0.5 s |
| Mug hangs still after release (`hanging_centre_z`) | At least 85 mm above the table at the mug centre | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: mug
body: ur5e
brain: watch
task: mug
settings:
  length: 110 mm
  grip: 0.5
  taken: 0 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `length` | Peg length | mm | 110 | 40 to 140 | 5 | Yes |
| `grip` | Rim friction | — | 0.5 | 0.1 to 1 | 0.01 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/mug.py) · [Page generator](../task_pages.py)
