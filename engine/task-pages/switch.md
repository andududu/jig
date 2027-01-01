# Flip the switch (`switch`)

Press the green end of the rocker until it clicks over, then lift away.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["switch"]` | Centre of the rocker pivot | `(0.48, 0, 0.057)` |

`shift` moves `switch` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Press the +x end of the rocker down. Only its pivot is in `now.seen`.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Green end stays down (`angle`) | At least 14 degrees (depends on `throw`) | Last 0.5 s |
| Peak force on the switch (`force`) | At most 8 N (depends on `most`) | Whole run |
| Switch stays flipped with the hand clear (`flipped`) | At least 1 switch | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: switch
body: ur5e
brain: watch
task: switch
settings:
  spring: 0.8 N m/rad
  throw: 30 degrees
  most: 8 N
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `spring` | Spring stiffness | N m/rad | 0.8 | 0.2 to 8 | 0.1 | Yes |
| `throw` | Full swing | degrees | 30 | 8 to 60 | 2 | Yes |
| `most` | Most force allowed | N | 8 | 1 to 60 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/switch.py) · [Page generator](../task_pages.py)
