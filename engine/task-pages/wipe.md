# Wipe the surface (`wipe`)

Pick up the sponge and sweep every crumb out of the blue rectangle.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["sponge"]` | Centre of the yellow grip | `(0.44, -0.18, 0.03)` |
| `now.seen["patch"]` | Centre of the rectangle at table level | `(0.46, 0.09, 0)` |

`shift` moves `sponge` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Sweep every crumb beyond the edges around `patch`, then lift the sponge. There are no individual crumb readings.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Crumbs left in the rectangle (`left`) | At most 0 crumbs | Last 0.5 s |
| Swept clear and sponge lifted 50 mm (`cleared`) | At least 5 crumbs (depends on `crumbs`) | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: wipe
body: ur5e
brain: watch
task: wipe
settings:
  crumbs: 5
  width: 120 mm
  friction: 0.4
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `crumbs` | Number of crumbs | — | 5 | 2 to 18 | 1 | Yes, rounded to a whole number |
| `width` | Sponge width | mm | 120 | 50 to 160 | 5 | Yes |
| `friction` | Crumb friction | — | 0.4 | 0.1 to 2.5 | 0.1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/wipe.py) · [Page generator](../task_pages.py)
