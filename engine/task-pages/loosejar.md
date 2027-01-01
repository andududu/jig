# Hold the jar and unscrew the lid (`loosejar`)

The jar stands loose on the table. Hold it steady with one hand while the other takes off the lid.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the Franka FR3 Duo before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["jar"]` | Point on the jar axis where the lid starts. It follows the jar even after the lid comes off | `(0.44, -0.08, 0.16)` |

`shift` moves `jar` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Set the lid down at **(x, y) = `(0.43, -0.3)` m** on the table. In Python use `x, y = self.task.SPOT`. The spot stays fixed when the jar moves. `now.seen` gives neither the lid position nor a signal that it has come free.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Lid is off the thread (`angle`) | At least 180 degrees (depends on `turns`) | Last 0.5 s |
| Lifted clear of the jar (`lift`) | At least 40 mm | Last 0.5 s |
| Lid is beside the jar (`off`) | At most 40 mm from the spot | Last 0.5 s |
| Lid is down beside the jar (`from_place`) | At most 3 mm from its resting place | Last 0.5 s |
| Lid rests in place after release (`placed`) | At least 1 lid | Last 0.5 s |
| Held the jar while turning and left it upright (`held_turn_upright`) | At least 171 degrees turned (depends on `turns`) | Last 0.5 s |

The angle is the turn reached on the thread. The lift is the greatest height reached above the jar once the lid is free. Set the lid down, let it settle and move clear of both parts. The lift still counts after you put the lid down.

## Copy this job

Franka FR3 Duo. Two arms on one stand, each with a Panda gripper. Omitted settings keep their defaults.

```text
job: loosejar
body: duo
brain: watch
task: loosejar
settings:
  tight: 0.1 N m
  turns: 0.5 turns
  grip: 0.9
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `tight` | How tight the lid is | N m | 0.1 | 0.02 to 2 | 0.02 | Yes |
| `turns` | Turns to come free | turns | 0.5 | 0.25 to 0.65 | 0.05 | Yes |
| `grip` | Lid friction | — | 0.9 | 0.05 to 1.5 | 0.05 | Yes |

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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/loosejar.py) · [Page generator](../task_pages.py)
