# Wind the crank one full turn (`crank`)

Keep hold of the orange handle all the way round. Stop at the green mark and lift clear.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["stand"]` | Shaft axis at the height of the handle centre | `(0.45, 0, 0.078)` |

`shift` moves `stand` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** The handle starts and finishes `radius` mm along +x from `stand`. Turn towards +y.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Turn in one continuous grip (`carried`) | At least 360 degrees | Last 0.5 s |
| Back at the mark after one turn (`error`) | At most 8 degrees off | Last 0.5 s |
| Shaft stopped (`speed`) | At most 2 degrees/s | Last 0.5 s |
| Hand clear (`clear`) | At least 1 release | Last 0.5 s |
| Sliding at either finger (`slip`) | At most 5 mm | Whole run |
| Peak side load on shaft (`side`) | At most 30 N (depends on `most`) | Whole run |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: crank
body: ur5e
brain: watch
task: crank
settings:
  radius: 80 mm
  diameter: 18 mm
  drag: 0.2 N m
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `radius` | Shaft to handle | mm | 80 | 63 to 160 | 1 | Yes |
| `diameter` | Handle diameter | mm | 18 | 16 to 32 | 1 | Yes |
| `drag` | Shaft resistance | N m | 0.2 | 0.02 to 3 | 0.01 | Yes |
| `pin` | Handle pin resistance | N m | 0.005 | 0 to 0.5 | 0.005 | Yes |
| `swivel` | Handle travel each way on pin | degrees | 450 | 0 to 720 | 15 | Yes |
| `grip` | Handle friction | — | 0.8 | 0.05 to 1.5 | 0.05 | Yes |
| `most` | Side load limit on shaft | N | 30 | 1 to 150 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/crank.py) · [Page generator](../task_pages.py)
