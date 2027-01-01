# Pull the lever (`lever`)

Reach behind the black ball and pull it towards the green mark. Let the spring click it into place.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["base"]` | Centre of the pivot | `(0.46, 0, 0.048)` |

`shift` moves `base` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Pull towards −x about `base` through `swing` degrees to the opposite stop.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Lever reached the other stop (`angle_from_stop`) | At most 2 degrees from the stop | Last 0.5 s |
| Lever stays there with the hand clear (`latched`) | At least 1 lever | Last 0.5 s |
| Peak force on the lever (`force`) | At most 18 N (depends on `most`) | Whole run |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: lever
body: ur5e
brain: watch
task: lever
settings:
  spring: 3 N m/rad
  swing: 40 degrees
  most: 18 N
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `spring` | Spring stiffness | N m/rad | 3 | 1 to 35 | 1 | Yes |
| `swing` | Swing between stops | degrees | 40 | 16 to 110 | 2 | Yes |
| `most` | Most force allowed | N | 18 | 1 to 60 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/lever.py) · [Page generator](../task_pages.py)
