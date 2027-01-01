# Fit a battery into its spring holder (`battery`)

Push the flat end against the spring, lower the button past the green contact and let the spring hold both ends.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["cell"]` | Midpoint between the ends, including the button | `(0.46, -0.12, 0.045)` |
| `now.seen["holder"]` | Desired midpoint of the seated cell | `(0.46, 0.09, 0.045)` |

`shift` moves `holder` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Line up `cell` with `holder`, button towards +x. Compress the spring at the −x end before lowering the button.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Both ends in position (`error`) | At most 2 mm | Last 0.5 s |
| Spring compressed (`compression`) | At least 3 mm | Last 0.5 s |
| Pressure at both terminals (`contact`) | At least 0.2 N | Last 0.5 s |
| Cell stays still with the hand clear (`seated`) | At least 1 cell | Last 0.5 s |
| Outward travel past the seat after pressing (`outward`) | At most 15 mm | Whole run |
| Peak load on either terminal (`peak`) | At most 12 N (depends on `most`) | Whole run |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: battery
body: ur5e
brain: watch
task: battery
settings:
  diameter: 14.5 mm
  length: 50.5 mm
  mass: 23 g
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `diameter` | Cell diameter | mm | 14.5 | 13.5 to 34.2 | 0.1 | Yes |
| `length` | Cell length | mm | 50.5 | 48.5 to 61.5 | 0.1 | Yes |
| `mass` | Cell weight | g | 23 | 23 to 139 | 1 | Yes |
| `early` | Descent skipped before release | % | 0 | 0 to 100 | 5 | Yes |
| `spring` | Contact spring stiffness | N/mm | 0.8 | 0.1 to 3 | 0.1 | Yes |
| `grip` | Cell sleeve friction | — | 0.3 | 0.05 to 1.5 | 0.01 | Yes |
| `most` | Most force per terminal | N | 12 | 1 to 30 | 1 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/battery.py) · [Page generator](../task_pages.py)
