# Thread a nut onto a bolt (`nut`)

Set the nut on the end of the bolt, turn it clockwise once and let go. Each turn takes it 2.5 mm further down. The faces of the threads do not touch in this model, so they cannot cross or jam.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["nut"]` | Centre of the hex nut | `(0.45, -0.15, 0.015)` |
| `now.seen["bolt"]` | Middle of the bolt's free end | `(0.45, 0.12, 0.1)` |

`shift` moves `nut` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** The bolt moves half the shift in the opposite direction. Only the nut gets knocked. Centre the nut over the bolt and lower its centre to 12.5 mm above `bolt`: there it sits on the end. Turn clockwise in three strokes, opening and resetting the wrist between strokes. One turn takes the nut 2.5 mm further down. See [the model and limits](../NUT.md).

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Clockwise turn on the thread (`angle`) | At least 350 degrees | Last 0.5 s |
| Nut further down the bolt (`down`) | At least 2.2 mm | Last 0.5 s |
| Nut centred on the bolt (`off`) | At most 1 mm | Last 0.5 s |
| Nut level (`lean`) | At most 2 degrees | Last 0.5 s |
| Nut stays with the hand clear (`released`) | At least 1 nut | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: nut
body: ur5e
brain: watch
task: nut
settings:
  drag: 0.05 N m
  grip: 0.5
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `drag` | Resistance to turning | N m | 0.05 | 0.01 to 3 | 0.01 | Yes |
| `grip` | Nut friction | — | 0.5 | 0.05 to 1.5 | 0.05 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/nut.py) · [Page generator](../task_pages.py)
