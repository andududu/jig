# Stack the cups (`cups`)

Nest the orange cup inside the blue one, then put the green cup inside the orange one.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["blue"]` | Centre of the blue cup at the grip band around its rim | `(0.47, 0.12, 0.065)` |
| `now.seen["orange"]` | Centre of the orange cup at the grip band around its rim | `(0.47, -0.12, 0.065)` |
| `now.seen["green"]` | Centre of the green cup at the grip band around its rim | `(0.6, -0.12, 0.065)` |

`shift` moves `blue` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Line up the rim centres in x and y. Lower orange into blue, then green into orange.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Cups line up (`off`) | At most 8 mm apart | Last 0.5 s |
| Cups stand upright and nest in order (`depth`) | At least 40 mm deep (depends on `taper`) | Last 0.5 s |
| Stack stands still after release (`stacked`) | At least 1 stack | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: cups
body: ur5e
brain: watch
task: cups
settings:
  width: 62 mm
  taper: 22 mm
  mass: 100 g
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `width` | Cup width at the rim | mm | 62 | 48 to 96 | 2 | Yes |
| `taper` | How much narrower the base is | mm | 22 | 4 to 26 | 2 | Yes |
| `mass` | Weight of each cup | g | 100 | 20 to 1200 | 20 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/cups.py) · [Page generator](../task_pages.py)
