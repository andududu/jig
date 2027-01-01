# Slide the bolt (`bolt`)

Grip the orange knob and slide the door bolt into the loop on the other plate.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["plate"]` | Fixed grip point at the knob’s starting position | `(0.42, 0, 0.054)` |

`shift` moves `plate` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Slide the knob along +x from `plate`. The reading stays put as the bolt moves.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Both fingers on the knob as it enters the loop (`travel_held`) | At least 26 mm along | Last 0.5 s |
| Bolt is inside the loop (`depth`) | At least 18 mm | Last 0.5 s |
| Bolt stays in the loop with the hand clear (`latched`) | At least 1 bolt | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: bolt
body: ur5e
brain: watch
task: bolt
settings:
  drag: 8 N
  width: 30 mm
  grip: 0.55
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `drag` | Force to slide the bolt | N | 8 | 1 to 55 | 1 | Yes |
| `width` | Knob width | mm | 30 | 6 to 48 | 2 | Yes |
| `grip` | Knob friction | — | 0.55 | 0.05 to 1.5 | 0.05 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/bolt.py) · [Page generator](../task_pages.py)
