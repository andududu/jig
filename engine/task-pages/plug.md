# Plug it in (`plug`)

Lift the plug from its stand, turn it to match the socket and push both pins home.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["plug"]` | Centre of the orange grip | `(0.47, -0.14, 0.055)` |
| `now.seen["socket"]` | Midpoint between the holes at the top face | `(0.47, 0.11, 0.035)` |
| `now.seen["stripe"]` | Base of the stripe on the socket face | `(0.502766, 0.132943, 0.035)` |

`shift` moves `socket` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Aim at `socket`. The vector `now.seen["stripe"] - now.seen["socket"]` gives the direction of the marked pin.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Both pins are in (`depth`) | At least 19 mm | Last 0.5 s |
| Both contacts are pushed down (`travel`) | At least 16 mm | Last 0.5 s |
| Plug stays in with the hand clear (`seated`) | At least 1 plug | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: plug
body: ur5e
brain: watch
task: plug
settings:
  gap: 4 mm
  angle: 35 degrees
  force: 1 N
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `gap` | Extra width of each hole | mm | 4 | 0.1 to 6 | 0.1 | Yes |
| `angle` | Socket turned by | degrees | 35 | 0 to 165 | 5 | Yes |
| `force` | Push needed per pin | N | 1 | 0.2 to 30 | 0.2 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/plug.py) · [Page generator](../task_pages.py)
