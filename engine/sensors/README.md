# Sensors from a catalogue of real products

A robot in Jig can carry a wrist force sensor and a camera on its hand, chosen from a list of products that labs buy. Each product's numbers are its maker's, read on the maker's own pages, and each is kept with the page, the place on it and the maker's words. Where a maker publishes no figure, the simulation adds nothing of its own and says so. This is a simulation: no real sensor was measured for it.

## The products

| Key | Product | What the simulation takes from the maker |
|---|---|---|
| `robotiq_ft300s` | Robotiq FT 300-S force sensor | 37.5 mm from the flange, 442 g, 100 readings a second, range 300 N and 30 N m, signal noise 0.1 N and 0.003 to 0.005 N m |
| `ati_mini45` | ATI Mini45 force sensor, calibration SI-145-5, read through the Net F/T box | 15.7 mm, 91.7 g, range 145 N sideways, 290 N along the axis and 5 N m, readings in steps of 1/16 N and 1/752 or 1/1504 N m |
| `ati_axia80` | ATI Axia80-M20 force sensor, calibration SI-200-8, over Ethernet | 25.4 mm, 300 g, range 200 N sideways, 360 N along the axis and 8 N m, readings in steps of 0.1 N and 0.005 N m (the maker's "typical effective" resolution) |
| `bota_sensone_t15` | Bota Systems SensONE, Gen A, range T15 | 35 mm, about 240 g, range 500 N sideways, 1,200 N along the axis and 12 to 15 N m, noise-free resolution 0.07 to 0.1 N stated as six standard deviations at 100 readings a second |
| `ur5e_flange` | The force sensor built into the UR5e's tool flange | nothing added to the arm, 500 readings a second, range 50 N and 10 N m, precision ± 3.5 N and ± 0.2 N m |
| `realsense_d405` | Intel RealSense D405 depth camera | 848 by 480 at 30 pictures a second, 58° top to bottom, depth from 70 mm in this mode, RMS error at most 1 % at 0.5 m |
| `realsense_d435i` | Intel RealSense D435i depth camera | 848 by 480 at 30 pictures a second, colour 42° and depth 58° top to bottom, depth from 195 mm in this mode, RMS error at most 2 % at 2 m |

| `realsense_d435i_small` | The same D435i at a smaller picture | 424 by 240 at 30 pictures a second, depth from 105 mm in this mode; the rest as above |
| `realsense_d455` | Intel RealSense D455 depth camera | 848 by 480 at 30 pictures a second, colour 65° and depth 58° top to bottom, depth from 350 mm in this mode, RMS error at most 2 % at 4 m |

Collected and not offered yet, because a number the simulation needs is missing or the entry needs work of its own: OnRobot HEX-E QC (the maker's sheet gives no output rate), UFACTORY's AI1500 (no height or diameter), Bota SensONE's smaller range T5, Stereolabs ZED Mini, Luxonis OAK-D Lite, Orbbec Gemini 2, Logitech C920 (colour only), and what the Franka, Kinova, KUKA and xArm arms sense by themselves.

`force.json` and `cameras.json` hold every number that was collected for these products, many more than the simulation uses, each with `source`, `where` and `quote`. A number a maker does not publish is empty there and says what was searched. `jig` in an entry is the handful the simulation uses and `jig.from` says where in the entry each came from.

## Choosing them

In a job file, one line under the body: `sensors: robotiq_ft300s, realsense_d405`. In a run asked of the server, the key `sensors` with a list. At most one force sensor and one camera. MuJoCo only: the other simulators hand out positions, not the load in a joint. Every robot can carry a camera. A force sensor goes on the arms that have a separate gripper: the UR5e, Kinova Gen3 and KUKA iiwa with any of their grippers, and the two fingered hands. `/api/catalog` lists the products and, per robot, which it can carry.

## What the run does with them

**Force sensor.** A cylinder with the product's height, width and weight is bolted between flange and gripper, so the tool is that much longer. The job check says so and does not apply its measured rules, which were measured with the usual tool. Like every part of the arm, its weight is carried by the arm's own controller; it adds to what the wrist has to swing. It reports six numbers at the product's rate (never oftener than the simulation steps, 2,000 times a second): forces in newtons and torques in newton metres along its own axes, z pointing out of the flange. A weight hanging from the tool reads +z; pressing the tool on the table reads −z. It is zeroed at the start of the run, as one zeroes the real sensor with the tool on, so the gripper's own weight does not show while the hand keeps its direction. Noise is the maker's signal noise taken as one standard deviation, where the maker states one (FT 300-S). Where the maker states a resolution and no noise (Mini45), readings come in steps of the resolution and no noise is added. A load beyond the measuring range is held at the range and the result says it happened. Bota states a noise-free resolution as six standard deviations at 100 readings a second; Jig takes a sixth of it as one standard deviation and runs that sensor at 100 readings a second, though it samples up to 3,800. The UR5e's maker states a precision as a band either way (± 3.5 N); Jig takes the band as two standard deviations of noise, and that reading is ours.

**Camera.** It sits where Jig's own wrist camera sits, 55 mm beside the palm and 70 mm back from the grip point, looking past the fingers. That place is ours; no maker's bracket was modelled, and the camera has no body or weight in the simulation. It sees as wide top to bottom as the maker says; side to side follows from the picture's shape (89° for the D405 where the maker says 84 to 87°). It gives a new picture only as often as the product does. Depth is the distance along the view in metres and 0 where the camera has no answer: nearer than the product's nearest distance in this mode, or nothing within 10 m.

Depth noise is the one place where a rule of ours stands between the maker's figure and the simulation. The maker gives one figure, the RMS error as a share of the distance at one tested distance. A stereo pair's error grows with the square of the distance, so Jig takes the maker's figure at the maker's distance and scales it that way: the D405's 1 % at 0.5 m is 5 mm there and 0.8 mm at 0.2 m. Each point of the picture gets its own error.

Not simulated: lens distortion, exposure, motion blur, the projected pattern, holes at edges and on shiny or dark surfaces, the cameras' IMU; the force sensors' own stiffness, drift with temperature and cross-talk; cables.

## In the result

- `wrench`: `sensor`, `hz`, `zeroed`, `noise`, `steps`, `beyond_range`, `most` (largest force and torque), and for a recorded run `columns`, `rows` and `units`.
- `pictures`: `sensor`, `columns`, `rows`, `fps`, and `frames`, one every half second at half size, each with `t`, `colour` and `depth`. In the depth picture near is light, 0.6 m and beyond is dark, and red is no answer.

## For a brain

`now.wrench` is the force sensor's latest reading, six numbers, or `None`. `now.photo("carried")` is the camera's colour picture, `now.depth()` its depth, `now.camera()` where the camera is and its focal length in pixels, as a robot knows them from its joints and the mount. A program connected over HTTP gets `wrench` in its readings when the robot carries a force sensor.

**Script, depth camera on the hand** (`wristcam`) is a brain of ours that uses both. It is told nothing about where things are. It starts where the objects usually are and corrects the place of the block it is about to take from the depth picture, while the hand is open and on its way to it. It takes the block's top for what stands out of the table at the height the block should have. Where a finger or the camera's nearest distance hides part of that top, it works out the middle from the block's known size and the edges it can see. It assumes the block lies square to the table's edges.

With a force sensor as well it does three more things:
- It lowers the last 60 mm slowly and stops when the wrist feels a push of 10 N: something is under the hand. Without that stop the arm pushed on with over 100 N for about a second in our runs; with it the push ends at 30 to 60 N within a few hundredths of a second. A real arm's own protective stop would come later than this one.
- It zeroes the sensor as the fingers begin to close and weighs what it holds after the lift, each only once the arm has come to rest: an arm still slowing down reads half a newton of its own, as much as a small block weighs. Where it got no clean zero it does not weigh.
- When the hand came down on something or came up empty, it goes back up, looks again and tries again, three times at most.

It knows its sensor's noise: where the part weighs less than the sensor can tell apart (a 100 g block on the UR5e's own flange sensor) it does not weigh. A hand that only rested on the part as it closed, as the LEAP's fingertips do with about 8 N, took no clean zero and is not weighed either.

It is offered for two jobs, the tray and the sort, and for a hand that points down. It never looks for anything but the block it is about to take: on the stack job the block to stack on is the one that moves, and it failed there (2 of 20 on the UR5e). Peg, table, mug and push failed on the UR5e as well, six starts each.
