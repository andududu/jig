# Push down and turn the cap (`pushturn`)

Press the orange cap to engage the teeth. Keep pressing as you turn the blue disc to the green mark, then release.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["bottle"]` | Fixed centre of the cap before pressing | `(0.46, 0, 0.105)` |

`shift` moves `bottle` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Press down at `bottle` and turn the inner disc from +x to +y. There is no reading for the disc angle.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Inner disc turned in one held press (`pressed_turn`) | At least 80 degrees | Last 0.5 s |
| Disc points at the mark (`error`) | At most 10 degrees off | Last 0.5 s |
| Spring returned (`returned`) | At most 0.5 mm | Last 0.5 s |
| Disc stopped with the hand clear (`clear`) | At least 1 disc | Last 0.5 s |
| Peak spring force (`force`) | At most 20 N (depends on `most`) | Whole run |
| Kept clear of the bottom stop (`travel`) | At most 8.5 mm | Whole run |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: pushturn
body: ur5e
brain: watch
task: pushturn
settings:
  engage: 5 N
  drag: 0.1 N m
  stroke: 6 mm
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `engage` | Push to engage the teeth | N | 5 | 1 to 35 | 1 | Yes |
| `drag` | Resistance to turning | N m | 0.1 | 0.02 to 1.5 | 0.01 | Yes |
| `stroke` | How far to press down | mm | 6 | 0 to 8 | 0.5 | Yes |
| `most` | Most force on the return spring | N | 20 | 1 to 60 | 1 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/pushturn.py) · [Page generator](../task_pages.py)
