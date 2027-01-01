# Put the plate in the rack (`rack`)

Take the plate by its top rim and stand it between the green prongs. It starts upright in a small stand.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["plate"]` | Centre of the plate | `(0.47, -0.16, 0.130551)` |
| `now.seen["rack"]` | Middle of the slot on the rack floor | `(0.47, 0.15, 0.008)` |

`shift` moves `plate` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Centre the plate above `rack` with its faces pointing along y. Lower it between the green prongs.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Plate between the green prongs (`outside_slot`) | At most 0.5 mm outside the slot | Last 0.5 s |
| Plate stands upright (`lean`) | At most 12 degrees | Last 0.5 s |
| Plate down on the rack (`resting_height_error`) | At most 2 mm above or below its resting height | Last 0.5 s |
| Plate stays put with the hand clear (`placed`) | At least 1 plate | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: rack
body: ur5e
brain: watch
task: rack
settings:
  width: 36 mm
  grip: 0.5
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `width` | Slot width | mm | 36 | 8 to 58 | 2 | Yes |
| `grip` | Rim friction | — | 0.5 | 0.005 to 1.5 | 0.005 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/rack.py) · [Page generator](../task_pages.py)
