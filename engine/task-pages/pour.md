# Pour from the jug (`pour`)

Pick up the jug by its handle, pour the blue beads into the green bowl and put the jug back. The beads stand in for liquid.

## What the controller sees

In `act(now)`, positions are (x, y, z) in metres. The table is at z = 0. The last column gives `self.usual` for the UR5e before any shift or sensor error.

| Reading | Point on the object | Usual position (m) |
| --- | --- | --- |
| `now.seen["jug"]` | Grip point on the handle | `(0.425, -0.15, 0.076)` |
| `now.seen["bowl"]` | Centre of the bowl footprint at table level | `(0.46, 0.13, 0)` |

`shift` moves `bowl` along y by 60 mm by default. `blur` and `shake` affect the reported x and y.

**Where to aim.** Pour over `bowl` and return the grip to `self.usual["jug"]`. There are no individual bead readings.

## What passes

Every check must hold at every reading in the stated time, 50 readings per second.

| Check | Required at the defaults | When |
| --- | --- | --- |
| Beads in the bowl (`inside`) | At least 90 % | Last 0.5 s |
| Jug is standing upright (`lean`) | At most 8 degrees | Last 0.5 s |
| Jug is back on the table (`grip_z`) | At most 80 mm above the table at the grip point | Last 0.5 s |
| Jug is back in its place (`off`) | At most 30 mm from the start | Last 0.5 s |
| Gripper has let go (`touch`) | At most 0 contacts | Last 0.5 s |

## Copy this job

UR5e with Robotiq 2F-85. Omitted settings keep their defaults.

```text
job: pour
body: ur5e
brain: watch
task: pour
settings:
  fill: 4
  bowl: 80 mm
  mass: 120 g
```

## Settings

Limits include both ends. The step is for the slider. A dash means no unit. A Python brain can read the values it was given in `self.task.s`.

| Setting | Meaning | Unit | Default | Limits | Step | Between steps? |
| --- | --- | --- | ---: | --- | ---: | --- |
| `fill` | Beads in the jug | — | 4 | 2 to 8 | 1 | Yes, rounded to a whole number |
| `bowl` | Bowl width | mm | 80 | 40 to 180 | 4 | Yes |
| `mass` | Jug weight | g | 120 | 40 to 1500 | 20 | Yes |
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

[All tasks](README.md) · [Job files](../jobs/README.md) · [Task source](../tasks/pour.py) · [Page generator](../task_pages.py)
