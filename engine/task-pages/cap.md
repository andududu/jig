# Put the cap on the bottle (`cap`)

Fit the cap over the loose bottle’s neck. Press the seal down without tipping the bottle or pressing too hard.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["cap"]` | Centre of the orange grip | `(0.46, -0.16, 0.034)` |
| `now.seen["bottle"]` | Centre of the mouth at the top of the neck | `(0.46, 0.14, 0.145)` |

`shift` moves `cap` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Centre the cap over `bottle` and press down along the neck.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Bottle and cap upright (`lean`) | At most 4 degrees | Last 0.5 s |
| Seal pressed home (`depth`) | At least 7 mm | Last 0.5 s |
| Never pressed too hard (`force`) | At most 25 N (depends on `most`) | Whole run |
| Cap stays on with the hand clear (`seated`) | At least 1 cap | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: cap
body: ur5e
brain: watch
task: cap
settings:
  gap: 3 mm
  tight: 2 N
  most: 25 N
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `gap` | Room around the neck (negative means too small) | mm | 3 | -2 to 6 | 0.1 | Yes |
| `tight` | Push needed to seat the seal | N | 2 | 1 to 35 | 1 | Yes |
| `most` | Most force allowed on the seal | N | 25 | 1 to 60 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/cap.py) · [Page generator](../task_pages.py)
