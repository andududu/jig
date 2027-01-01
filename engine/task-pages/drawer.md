# Open the drawer (`drawer`)

Pull on the handle. The runners stop at 150 mm. The robot may press on the cabinet and the drawer's front with 30 N at most, a limit we chose.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["drawer"]` | Fixed point at table level under the closed drawer front | `(0.62, 0, 0)` |
| `now.seen["handle"]` | Middle of the handle's bar | `(0.577, 0, 0.09)` |
| `now.seen["slider"]` | Point under the moving front at table level | `(0.62, 0, 0)` |

`shift` moves `drawer` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Pull towards −x. Measure opening in metres with `now.seen["drawer"][0] - now.seen["slider"][0]`.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Drawer is open far enough (`open`) | At least 120 mm (depends on `open`) | Last 0.5 s |
| Drawer speed at the end (`speed`) | At most 5 mm/s | Last 0.5 s |
| Drawer stays open with the hand clear (`pulled`) | At least 1 drawer | Last 0.5 s |
| Force on the cabinet and the drawer's front (`press`) | At most 30 N | Whole run |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: drawer
body: ur5e
brain: watch
task: drawer
settings:
  open: 120 mm
  drag: 4 N
  load: 500 g
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `open` | Open it by | mm | 120 | 40 to 160 | 10 | Yes |
| `drag` | Drag with the drawer empty | N | 4 | 0 to 40 | 1 | Yes |
| `load` | Weight inside | g | 500 | 0 to 5000 | 100 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/drawer.py) · [Page generator](../task_pages.py)
