# Close the cupboard door (`door`)

Push the orange knob until the door clicks shut, then lift the hand off and back away.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["cupboard"]` | Hinge axis at table level | `(0.4, 0.108, 0)` |

`shift` moves `cupboard` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Use `cupboard` as the hinge. Swing the knob towards −x until the door runs along −y from the hinge.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Door is past the catch (`angle`) | At most 1 degrees | Last 0.5 s |
| Door stays shut on the catch with the hand clear (`shut`) | At least 1 door | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: door
body: ur5e
brain: watch
task: door
settings:
  open: 45 degrees
  drag: 0.08 N m
  latch: 1 N/mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `open` | Starts open by | degrees | 45 | 15 to 100 | 5 | Yes |
| `drag` | Hinge friction | N m | 0.08 | 0 to 4 | 0.02 | Yes |
| `latch` | Catch spring stiffness | N/mm | 1 | 0.2 to 6 | 0.2 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/door.py) · [Page generator](../task_pages.py)
