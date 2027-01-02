# Task reference

Choose a task for a copyable job, the positions a controller can read, where to aim and what counts as a pass. The example robot shows which gripper the job uses. Results depend on the robot and its settings.

See [how to plug in a controller](../OWN-BRAIN.md) or [how to write a job](../jobs/README.md).

Five example jobs were run as written in MuJoCo. All passed — [jar](jar.md), [button](button.md), [peg](peg.md), [tray](tray.md) and [handover](handover.md).

Readings count the names in `now.seen` at the default settings. The destination column names the reading or task field to aim for. “No” means the job is done in place.

| Task | What to do | Readings | Destination |
| --- | --- | ---: | --- |
| [Fit a battery into its holder](battery.md) (`battery`) | Push the flat end against the spring, lower the button end, let go and press the battery home. | 2 | `holder` |
| [Slide the bolt](bolt.md) (`bolt`) | Grip the orange knob and slide the door bolt into the loop on the other plate. | 1 | No |
| [Press the button](button.md) (`button`) | Push the button in, hold it, and don't press too hard. | 1 | No |
| [Put the cap on the bottle](cap.md) (`cap`) | Fit the cap over the loose bottle’s neck. Press the seal down without tipping the bottle or pressing too hard. | 2 | `bottle` |
| [Carry the tray with both hands](carry.md) (`carry`) | Take a handle in each hand. Lift the tray and set it on the green mat without losing the ball. | 2 | `mat` |
| [Clip a clamp onto a board](clamp.md) (`clamp`) | Squeeze the clamp's handles, push its open jaws over the board's edge and let go. The board is fixed to the table. | 2 | `board` |
| [Wind the crank one full turn](crank.md) (`crank`) | Keep hold of the orange handle all the way round. Stop at the green mark and lift clear. | 1 | No |
| [Stack the cups](cups.md) (`cups`) | Nest the orange cup inside the blue one, then put the green cup inside the orange one. | 3 | `blue` |
| [Close the cupboard door](door.md) (`door`) | Push the orange knob until the door clicks shut, then lift the hand off and back away. | 1 | No |
| [Open the drawer](drawer.md) (`drawer`) | Pull on the handle. The runners stop at 150 mm. | 3 | No |
| [Pass the block from one hand to the other](handover.md) (`handover`) | Take one end, let the other hand grip the free end in midair, then set the block on the green mark. Needs two arms. | 2 | `mark` |
| [Unscrew the jar lid](jar.md) (`jar`) | The jar is clamped to the table. Unscrew the orange lid and set it down beside the jar. | 1 | `self.task.SPOT` |
| [Turn the key](key.md) (`key`) | Lift the key from its stand, push it into the lock and turn the barrel a quarter turn. The slot drives the barrel. | 2 | `lock` |
| [Turn the knob](knob.md) (`knob`) | Turn the control knob until its white arrow points at the green mark. | 1 | No |
| [Pull the lever](lever.md) (`lever`) | Reach behind the black ball and pull it towards the green mark. Let the spring click it into place. | 1 | No |
| [Put the lid on the pot](lid.md) (`lid`) | Pick up the lid by its orange knob and fit the lip inside the rim of the pot. | 2 | `pot` |
| [Hold the jar and unscrew the lid](loosejar.md) (`loosejar`) | The jar stands loose on the table. Hold it steady with one hand while the other takes off the lid. | 1 | `self.task.SPOT` |
| [Hang the mug](mug.md) (`mug`) | Slide the handle over the peg and let go. The mug has to stay hanging. | 2 | `rack` |
| [Thread a nut onto a bolt](nut.md) (`nut`) | Set the nut on the end of the bolt, turn it clockwise once and let go. Each turn takes it 2.5 mm further down. | 2 | `bolt` |
| [Put the peg in the hole](peg.md) (`peg`) | Pick up the square peg and slide it into a slightly bigger hole. | 2 | `hole` |
| [Plug it in](plug.md) (`plug`) | Lift the plug from its stand, turn it to match the socket and push both pins home. | 3 | `socket` |
| [Pour from the jug](pour.md) (`pour`) | Pick up the jug by its handle, pour the blue beads into the green bowl and put the jug back. The beads stand in for liquid. | 2 | `bowl` |
| [Push the block to the mark](push.md) (`push`) | Slide the orange block onto the blue cross and leave it there. | 2 | `mark` |
| [Push down and turn the cap](pushturn.md) (`pushturn`) | Press the orange cap to engage the teeth. Keep pressing as you turn the blue disc to the green mark, then release. | 1 | No |
| [Put the plate in the rack](rack.md) (`rack`) | Take the plate by its top rim and stand it between the green prongs. It starts upright in a small stand. | 2 | `rack` |
| [Scoop the beads](scoop.md) (`scoop`) | Scoop beads from the tub and tip them into the green bowl. The beads stand in for powder. | 3 | `bowl` |
| [Press the buttons in order](sequence.md) (`sequence`) | Press blue, then green, then red. Release each one before the next. | 1 | No |
| [Sort by colour](sort.md) (`sort`) | Put each orange block in the orange tray and each blue block in the blue tray. | 6 | `orange` and `blue` |
| [Stack two blocks](stack.md) (`stack`) | Put the orange block on top of the blue one and leave it standing. | 2 | `base` |
| [Flip the switch](switch.md) (`switch`) | Press the green end of the rocker until it clicks over, then lift away. | 1 | No |
| [Set the table](table.md) (`table`) | Put the fork to the left of the plate, the knife to the right and the mug above the knife. | 3 | `self.task.PLACES` |
| [Put the block in the tray](tray.md) (`tray`) | Pick up the block, carry it over and let go of it inside the tray. | 2 | `tray` |
| [Wipe the surface](wipe.md) (`wipe`) | Pick up the sponge and sweep every crumb out of the blue rectangle. | 2 | `patch` |
| **Draft tasks** | **Set `ENGINE_DRAFTS=1` to use these.** | | |
| [Sweep the crumbs into the dustpan](dustpan.md) (`dustpan`) | Hold the dustpan flat with one hand. Sweep the round crumbs over its lip with the other and put the brush down. | 2 | `pan` |
| [Put the book on the shelf](shelf.md) (`shelf`) | Pick up a pocket book lying flat, turn it upright and stand it between two shorter books. | 2 | `shelf` |

## Updating these pages

Run `python -m engine.task_pages` from the repository root. The [generator](../task_pages.py) reads the tasks directly. When adding a new reading or changing what it represents, update its description in the generator too.
