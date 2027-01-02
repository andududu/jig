# One turn onto a bolt

The robot picks up an M20 hex nut, sets it on the end of an upright bolt and turns it clockwise once, in three strokes. Between strokes it opens the hand and turns the wrist back. Then it lets go and lifts away. [Settings and readings](task-pages/nut.md) · [Add a job](OWN-JOB.md)

## What is simulated

The nut is Otto Ganter's DIN 6330-M20-B, the bolt their DIN 787-22-M20-80. Both shapes are built from the sizes in the maker's drawings. The bolt stands in a block with a T-slot.

The nut's wide opening goes over the bolt's chamfered end and rests there. Once it is within 1 mm of the axis, within 3° of level and within 0.6 mm of that height, a guide takes hold at the nut's current angle. From there one clockwise turn takes it 2.5 mm down, the standard coarse thread for M20. The fingers still have to provide the torque, and the guide resists a straight push.

The faces of the two threads do not touch. This cannot predict cross-threading, jams, stripped threads or tightening force.

The guide lets go if the nut backs out by 5°, strays over 2 mm sideways, tilts over 5° or is more than 1 mm from the height its turn gives. These are chosen allowances. Losing the guide cancels the turn.

## What counts as passed

Every reading in the last half second must meet all of these.

| Reading | Limit and reason |
| --- | --- |
| Clockwise turn on the thread | At least 350°, allowing 10° for the nut slipping in the grip. The smaller of the nut's own turn and the guide's. Turning in the air earns nothing and turning back subtracts. |
| Further down the bolt | At least 2.2 mm of the 2.5 mm one turn gives. |
| Centre and level | At most 1 mm off the axis and 2° from level. |
| Released | No hand on the nut, and the nut at rest: at most 2 mm/s and 5°/s. |

## What to measure

How hard the nut turns (0.05 N m) and how much grip blackened steel gives (0.5) are estimates, and both are settings. Measure the first with a torque transducer and the second with a pull gauge under a known jaw load. The weights, 113 g and 327 g, are worked out from the shapes with the density of steel. Ganter's pages give 110 g and 320 g, so weigh both. To check the 1 mm allowance, hold the nut at a fixed angle and measure its play up and down.
