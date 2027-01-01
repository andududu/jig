# Finding parts from an overhead picture

Choose **Franka Panda**, **Script with camera** and **Sort by colour**. Press **Run**. The simulated arm moves aside for a clear view, then puts each block in the matching tray. Under the verdict, crosses show the four blocks and both trays it found.

![The arm moves aside so the camera can see the blocks and trays](sort.png)

## How the arm finds things

The brain builds a separate copy of the job's parts with no arm. It reads the paint, dimensions and distances between shapes **within** each part. The brain uses the names from the usual layout and ignores the coordinates. The copy has no information about where a part moved during the attempt.

In the overhead photo, the brain looks for patches of the right colour, size and shape. A blue cross or a tray rim fills much less of its bounding box than a solid blue block. A second, empty copy of the camera rig gives the viewing angle. The brain traces a line through each patch centre to the expected height of the visible surface. For the cup it includes the shaded sides and aims halfway up.

A few rules still depend on the job.

- Identical blocks of each colour keep their left-to-right order in the picture. The fork starts above the knife. Swapping those starting places could swap the labels.
- A cross on a tool marks the visible handle. For the fork and knife, the brain uses the distance from the handle centre to the pickup point.
- The drawer handle and the button's cap sit on moving assemblies. Both use the sizes in the real product's own file. The black handle has no colour to go by, so the brain looks for its shape: a bracket of the right length on the dark strip along the drawer's front. It infers the closed cabinet position from the handle.
- The colour rules cover orange, blue, yellow and wood in this lighting, and the button's light blue cap in changed light too (below). New colours, hidden parts or parts touching in the image can prevent a match.

The arm waits for a steady view and can catch a knock during that time. Once it reaches in, it follows the job's steps from memory. It cannot correct for a later knock or a slipping grip. The camera error sliders affect only the separate position readings.
