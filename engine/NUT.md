# One turn onto a bolt

The robot picks up a loose hex nut, lines its hole up with a clamped bolt and lowers it over the smooth tip. It turns the nut clockwise in three strokes. Between strokes it opens the hand and turns the wrist back. It leaves the nut on the seat and lifts away. [Settings and readings](task-pages/nut.md) · [Add a job](OWN-JOB.md)

## What is simulated

The nut is six boxes around a hole. The bolt has a solid pilot and a seat. A moving lip beneath the bore resists a straight push. The dark rings only show the pitch, the distance advanced per turn. MuJoCo couples a slide to a hinge. When the centre comes within 2 mm of the bolt axis, within 3° of upright and within 0.5 mm of the thread entrance, that guide takes hold at the nut's current angle. It centres the nut. One turn lowers it by one pitch. The fingers still have to provide the torque. No thread faces mesh. This cannot predict cross-threading, jams, stripped threads or tightening force.

The guide lets go if the nut backs out past entry by 5°, strays over 3 mm sideways, tilts over 5° or departs from the expected height by more than 1 mm. These are chosen allowances for motion between readings and for the softness of simulated contact. Lost engagement cancels the turn.

## Rule and prediction before counting

Use MuJoCo, Script, live tracking (`watch`), standard settings and every entry of `engine.sims.table.starts("nut")` in order. Seeds are the indices from 0 through 19. Move the nut by the full shift and the bolt half as far the other way. The knocked start repeats the usual starting positions and knocks only the nut. The two positions vary together. Practice used a separate 13.75 mm shift and seed 77.

Count Jig's `passed` once per start. Keep errors separate. No edits to the routine or model after seeing the counted runs. My guess is at least 15 passes each for the Panda and UR5e, fewer for the xArm 7. Its fingers pulled the nut furthest down while closing on the practice run.

Every reading in the last half second must meet all the following limits. That gives a released nut time to move if it was only balanced.

| Reading | Limit and reason |
| --- | --- |
| Net clockwise turn | At least 350° on the same engagement, allowing 10° for grip slip. Use the smaller of actual nut rotation and guide travel. Turning in air earns nothing and reversing subtracts. |
| Centre and tilt | At most 1 mm off axis and 2° from vertical. A 32 mm high nut tilted that far shifts each end about 0.56 mm sideways. Both ends must fit within the 3 mm radial clearance. |
| Centre of lower face | Within 0.2 mm of the seat. At the default 8 mm pitch this rules out stopping even 10° short on an ideal thread. |
| Rest and release | No hand contact with either part. At most 2 mm/s and 5°/s, so even sustained drift over the hold moves the centre at most 1 mm and turns it at most 2.5°. |

## What to measure

All numbers are estimates. Check the 48 mm across flats, 32 mm height, 26 mm opening and 20 mm pilot with calipers. Weigh the assumed 120 g nut. Measure pitch with a thread gauge, running torque (0.05 N m) with a torque transducer and pad friction (0.9) with a pull gauge under known jaw load. With a camera and a tilted fixture, map the offset and tilt where threading starts to fail. To check the 1 mm allowance, hold the nut at a fixed angle and measure its vertical play between gentle upward and downward loads with calipers or a feeler gauge. Replace the assumed acceptance limits with the drawing tolerances and a feeler gauge check at the seat.

## Count on 30 December 2026

All 60 runs completed with MuJoCo 3.8.1. The initial replay frames confirm that both parts moved across the starts. The nut ranged from −224.3 to −58.8 mm along y. The bolt ranged from 74.4 to 157.15 mm. No drops were recorded. All first readings showed zero robot contact with the parts.

| Simulated arm | Passed | Misses |
| --- | --- | --- |
| Franka Panda | 20 of 20 | None |
| UR5e | 20 of 20 | None |
| xArm 7 | 18 of 20 | On starts 4 and 10 the last regrip pushed the nut just over 1 mm below its expected height after 240°, breaking engagement. |

Both misses were within 0.002 mm of the chosen boundary in the recorded readings. The lip still carried the nut nearly to the seat. Losing engagement resets credited rotation to zero. These failures depend on the assumed guide stiffness and release rule. My prediction for the xArm was too pessimistic. Nothing was tuned on these starts.

To repeat, use each arm key in place of `panda` below (`ur5e`, `xarm7`).

    python -m engine.sims.table part panda nut mujoco watch --out results

Jig can check whether the arm reaches its targets before a run. It has no measured rule for threading. The counts above apply only to these settings and this script. The job currently runs in local MuJoCo.
