# Put the lid on the pot (`lid`)

Pick up the lid by its orange knob and fit the lip inside the rim of the pot.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["lid"]` | Grip point on the axis of the orange knob | `(0.5, -0.16, 0.044)` |
| `now.seen["pot"]` | Centre of the rim plane | `(0.5, 0.19, 0.09)` |

`shift` moves `lid` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Align the knob with `pot` in x and y and lower the lip inside the rim.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Lid is centred (`off`) | At most 5 mm from the middle (depends on `play`) | Last 0.5 s |
| Lid sits level on the rim after release (`seated`) | At least 1 lid | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: lid
body: ur5e
brain: watch
task: lid
settings:
  play: 5 mm
  mass: 400 g
  grip: 0.25
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `play` | Gap on each side of the lid | mm | 5 | 0.1 to 8 | 0.1 | Yes |
| `mass` | Lid weight | g | 400 | 50 to 2500 | 50 | Yes |
| `grip` | Knob friction | — | 0.25 | 0.01 to 1.5 | 0.01 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/lid.py) · [Page generator](../task_pages.py)
