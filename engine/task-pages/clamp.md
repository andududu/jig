# Clip a clamp onto a board (`clamp`)

Squeeze the clamp's handles, push its open jaws over the board's edge and let go. The board is fixed to the table.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the Franka Panda before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["clamp"]` | Centre of the hinge | `(0.47, -0.14, 0.013)` |
| `now.seen["board"]` | Middle of the edge that faces the robot | `(0.55, 0.07, 0.075)` |

`shift` moves `board` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Push the open jaws over the edge at `board` along +x, one on each side along y.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Both jaws past the edge, one on each side (`depth`) | At least 10 mm | Last 0.5 s |
| Each jaw presses the board (`squeeze`) | At least 1 N | Last 0.5 s |
| Clamp sits level (`lean`) | At most 15 degrees | Last 0.5 s |
| Clamp holds still after release (`fixed`) | At least 1 clamp | Last 0.5 s |

## Copy this job

Franka Panda with Franka Hand. Omitted settings keep their defaults.

```text
job: clamp
body: panda
brain: watch
task: clamp
settings:
  rating: 20 N
  thickness: 12 mm
  grip: 0.4
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `rating` | Spring force at the jaws | N | 20 | 5 to 80 | 1 | Yes |
| `thickness` | Board thickness | mm | 12 | 4 to 25 | 1 | Yes |
| `grip` | Handle friction | — | 0.4 | 0.05 to 1.5 | 0.05 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/clamp.py) · [Page generator](../task_pages.py)
