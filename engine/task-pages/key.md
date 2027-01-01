# Turn the key (`key`)

Lift the key from its stand, push it into the lock and turn the barrel a quarter turn. The slot drives the barrel.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["key"]` | Centre of the orange grip | `(0.46, -0.14, 0.068)` |
| `now.seen["lock"]` | Centre of the slot entrance | `(0.46, 0.14, 0.052)` |

`shift` moves `lock` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Align the blade with `lock` and turn around the vertical axis by `turn` degrees.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Key pushed into the slot (`depth`) | At least 28 mm | Last 0.5 s |
| Lock turned (`angle`) | At least 90 degrees (depends on `turn`) | Last 0.5 s |
| Key stays in with the hand clear (`seated`) | At least 1 key | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: key
body: ur5e
brain: watch
task: key
settings:
  gap: 3 mm
  stiff: 0.05 N m
  turn: 90 degrees
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `gap` | Extra width of the keyhole | mm | 3 | 0.2 to 10 | 0.2 | Yes |
| `stiff` | Resistance to turning | N m | 0.05 | 0.01 to 3 | 0.01 | Yes |
| `turn` | Turn the lock at least | degrees | 90 | 45 to 120 | 5 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/key.py) · [Page generator](../task_pages.py)
