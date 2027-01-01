# Put the peg in the hole (`peg`)

Pick up the square peg and slide it into a slightly bigger hole.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["peg"]` | Centre of the peg | `(0.46, -0.16, 0.05)` |
| `now.seen["hole"]` | Centre of the opening at the top face | `(0.5, 0.14, 0.04)` |

`shift` moves `hole` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Centre the lower end over `hole` and insert it by `depth` mm.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Peg is over the hole (`off`) | At most 6 mm off | Last 0.5 s |
| Peg stands upright in the hole (`depth`) | At least 25 mm deep (depends on `depth`) | Last 0.5 s |
| Peg stays in after release (`seated`) | At least 1 peg | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: peg
body: ur5e
brain: watch
task: peg
settings:
  gap: 4 mm
  depth: 25 mm
  taken: 0 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `gap` | Hole is wider by | mm | 4 | 1 to 12 | 1 | Yes |
| `depth` | Push it in by | mm | 25 | 10 to 35 | 5 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/peg.py) · [Page generator](../task_pages.py)
