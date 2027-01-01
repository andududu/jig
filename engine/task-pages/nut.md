# Thread a nut onto a bolt (`nut`)

Lower the orange nut onto the upright bolt. Turn it clockwise once and leave it seated. Once aligned, each turn lowers it by the set pitch. Thread faces do not touch in this model, so threads cannot cross or jam. All settings are estimates.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["nut"]` | Centre of the hex nut | `(0.45, -0.15, 0.016)` |
| `now.seen["bolt"]` | Centre of the seating face at the foot of the bolt | `(0.45, 0.12, 0.04)` |

`shift` moves `nut` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** The bolt moves half the shift in the opposite direction. Only the nut gets knocked. Centre the nut over the bolt, then lower its centre to 16 mm plus one pitch above the seat. Turn clockwise in three strokes, opening and resetting the wrist between strokes. On the standard starts the xArm 7 missed twice when its last grip pushed the nut just beyond the assumed 1 mm of vertical play. Hold your nut against each side of the thread in turn without rotating it and measure the change in height with calipers. See [the model and limits](../NUT.md).

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Clockwise turn on the thread (`angle`) | At least 350 degrees | Last 0.5 s |
| Nut centred on the bolt (`off`) | At most 1 mm | Last 0.5 s |
| Nut level (`lean`) | At most 2 degrees | Last 0.5 s |
| Nut against the seat (`gap`) | At most 0.2 mm | Last 0.5 s |
| Nut still with the hand clear (`released`) | At least 1 nut | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: nut
body: ur5e
brain: watch
task: nut
settings:
  pitch: 8 mm
  drag: 0.05 N m
  grip: 0.9
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `pitch` | Travel per turn | mm | 8 | 4 to 10 | 0.5 | Yes |
| `drag` | Resistance to turning | N m | 0.05 | 0.01 to 1 | 0.01 | Yes |
| `grip` | Nut friction | — | 0.9 | 0.05 to 1.5 | 0.05 | Yes |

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
