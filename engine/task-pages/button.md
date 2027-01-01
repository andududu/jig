# Press the button (`button`)

Push the button in, hold it, and don't press too hard.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["button"]` | Top of the housing under the centre of the moving cap | `(0.5, 0, 0.05)` |

`shift` moves `button` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Press straight down over `button` by `travel` mm from first contact. The sensor reports the housing.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Button is held in (`depth`) | At least 1.5 mm (depends on `travel`) | Last 0.4 s |
| Never pressed too hard (`force`) | At most 25 N (depends on `most`) | Whole run |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: button
body: ur5e
brain: watch
task: button
settings:
  travel: 1.5 mm
  spring: 0.6 N/mm
  most: 25 N
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `travel` | Press it in by | mm | 1.5 | 0.4 to 2.2 | 0.1 | Yes |
| `spring` | Spring stiffness | N/mm | 0.6 | 0.2 to 3 | 0.1 | Yes |
| `most` | Most force allowed | N | 25 | 5 to 60 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/button.py) · [Page generator](../task_pages.py)
