# Carry the tray with both hands (`carry`)

Take a handle in each hand. Lift the tray and set it on the green mat without losing the ball.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the Franka FR3 Duo before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["tray"]` | Centre of the tray base | `(0.5, -0.115, 0.005)` |
| `now.seen["mat"]` | Centre of the green mat | `(0.5, 0.155, 0.001)` |

`shift` moves `tray` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Centre `tray` over `mat` and lower both ends together. There is no separate reading for the ball.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Carried with both hands at least 60 mm up (`carried`) | At least 100 mm | Last 0.5 s |
| Ball stayed inside (`outside_tray`) | At most 0 mm outside the sides or below the centre of the base | Whole run |
| Tray is on the mat (`overhang`) | At most 0 mm beyond the mat | Last 0.5 s |
| Tray is down (`base_centre_z`) | At most 10 mm above the table at the centre of the base | Last 0.5 s |
| Tray has stopped (`speed`) | At most 10 mm/s | Last 0.5 s |
| Both hands let go (`touch`) | At most 0 contacts | Last 0.5 s |

## Copy this job

Franka FR3 Duo. Two arms on one stand, each with a Panda gripper. Omitted settings keep their defaults.

```text
job: carry
body: duo
brain: watch
task: carry
settings:
  mass: 240 g
  grip: 0.9
  rim: 14 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `mass` | Tray weight | g | 240 | 100 to 1800 | 20 | Yes |
| `grip` | Handle friction | — | 0.9 | 0.05 to 1.5 | 0.05 | Yes |
| `rim` | Rim height | mm | 14 | 2 to 30 | 2 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/carry.py) · [Page generator](../task_pages.py)
