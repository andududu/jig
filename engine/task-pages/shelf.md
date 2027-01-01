# Put the book on the shelf (`shelf`)

Pick up a pocket book lying flat, turn it upright and stand it between two shorter books.

**Draft.** Set `ENGINE_DRAFTS=1` before starting Jig.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["book"]` | Centre of the book | `(0.46, -0.24, 0.015)` |
| `now.seen["shelf"]` | Centre of the gap on the shelf surface | `(0.47, 0.11, 0.06)` |

`shift` moves `book` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Centre the upright book over `shelf`, with its thickness along y.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Book fits between its neighbours (`outside_slot`) | At most 1 mm outside the gap | Last 0.5 s |
| Book stands upright (`lean`) | At most 6 degrees | Last 0.5 s |
| Book rests on the shelf (`gap_to_shelf`) | At most 1 mm from the shelf | Last 0.5 s |
| Book stays still with the hand clear (`placed`) | At least 1 book | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: shelf
body: ur5e
brain: watch
task: shelf
settings:
  gap: 48 mm
  thick: 30 mm
  mass: 90 g
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `gap` | Space between books | mm | 48 | 14 to 68 | 2 | Yes |
| `thick` | Book thickness | mm | 30 | 12 to 60 | 2 | Yes |
| `mass` | Book weight | g | 90 | 30 to 900 | 10 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/shelf.py) · [Page generator](../task_pages.py)
