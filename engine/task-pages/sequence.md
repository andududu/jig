# Press the buttons in order (`sequence`)

Press blue, then green, then red. Release each one before the next.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["panel"]` | Top of the panel under the blue button | `(0.505, 0, 0.05)` |

`shift` moves `panel` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Use `self.task.offsets()` for the x offsets from `panel` in metres. At these settings they are blue 0, green -0.0639, red 0.0639, in press order.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Pressed and released blue, green, then red (`released`) | At least 3 presses | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: sequence
body: ur5e
brain: watch
task: sequence
settings:
  travel: 1.5 mm
  spring: 0.6 N/mm
  gap: 30 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `travel` | Press each button in by | mm | 1.5 | 0.4 to 2.2 | 0.1 | Yes |
| `spring` | Spring stiffness | N/mm | 0.6 | 0.2 to 3 | 0.1 | Yes |
| `gap` | Gap between buttons | mm | 30 | 1 to 90 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/sequence.py) · [Page generator](../task_pages.py)
