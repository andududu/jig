# Sweep the crumbs into the dustpan (`dustpan`)

Hold the dustpan flat with one hand. Sweep the round crumbs over its lip with the other and put the brush down.

**Draft.** Set `ENGINE_DRAFTS=1` before starting Jig.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the Franka FR3 Duo before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["brush"]` | Centre of the orange grip | `(0.47, -0.24, 0.055)` |
| `now.seen["pan"]` | Middle of the front edge of the pan floor at its underside | `(0.47, 0.06, 0)` |

`shift` moves `brush` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Sweep along +y past `pan`. Keep the pan flat. There are no individual crumb readings.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Swept in while both hands held their tools (`swept`) | At least 5 crumbs | Last 0.5 s |
| Crumbs resting in the pan (`inside`) | At least 5 crumbs | Last 0.5 s |
| Pan flat and full with both hands clear (`kept`) | At least 1 pan | Last 0.5 s |

## Copy this job

Franka FR3 Duo. Two arms on one stand, each with a Panda gripper. Omitted settings keep their defaults.

```text
job: dustpan
body: duo
brain: watch
task: dustpan
settings:
  width: 128 mm
  size: 16 mm
  lip: 1 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `width` | Brush width | mm | 128 | 40 to 144 | 4 | Yes |
| `size` | Crumb diameter | mm | 16 | 4 to 20 | 2 | Yes |
| `lip` | Height of the lip | mm | 1 | 0.5 to 14 | 0.5 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/dustpan.py) · [Page generator](../task_pages.py)
