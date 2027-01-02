# What comes from others

Jig's own code is under the [MIT licence](LICENSE). That licence covers neither the files below nor any maker's name or mark. The full texts are in `licenses/` or beside the files.

## Files in this repository

| What | Whose | Licence | Changed |
| --- | --- | --- | --- |
| `engine/props/clamp_ycb_050`, `fork_ycb_030`, `knife_ycb_032`, `mug_ycb_025`, `plate_ycb_029` | YCB Object and Model Set, Calli et al. | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). They stay under it | Simplified and cut into convex pieces; each folder's `LICENSE.txt` says how |
| `engine/props/button_adafruit_471`, `_473`, `_475`, `_476` | Adafruit Industries, 2016 | MIT, text in each folder | Converted from Adafruit's CAD file |
| `engine/web/vendor/three.module.min.js`, `OrbitControls.js` (r170) | three.js authors | MIT, `engine/web/vendor/THREE-LICENSE` | No |
| `engine/objects/square_plate.toml` | Google Scanned Objects, 2020 | [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/) | Only its size is used |
| `engine/scans/ycb.json` | Sizes and weights of YCB objects and Google's scans of them | Credit with each entry | Numbers only |

The other props are our own models, built from sizes in the makers' catalogues and data sheets. No file of theirs is in them. They are under this repository's MIT licence.

## Pictures of robots

`engine/web/bodies/`, `engine/web/tasks/`, `engine/web/first/`, `engine/camera/` and `docs/hall.jpg` are pictures we rendered from the models below. Jobs with a mug, plate, fork, knife or clamp also show the YCB objects, the button jobs the Adafruit button.

| Robot | Whose | Licence |
| --- | --- | --- |
| Franka Panda and Hand, FR3 Duo | Copyright 2023 Franka Robotics GmbH; parts of the FR3 file: Willow Garage | Apache 2.0, BSD: `licenses/franka_emika_panda.txt`, `licenses/franka_fr3_duo.txt` |
| UR5e | 2018 ROS Industrial Consortium | BSD 3-Clause: `licenses/universal_robots_ur5e.txt` |
| Robotiq 2F-85 | 2013 ROS-Industrial | BSD 2-Clause: `licenses/robotiq_2f85.txt` |
| xArm 7 | 2018 UFACTORY Inc. | BSD 3-Clause: `licenses/ufactory_xarm7.txt` |
| Kinova Gen3 | 2018 Kinova inc. | BSD 3-Clause: `licenses/kinova_gen3.txt` |
| KUKA iiwa 14 | 2012-2022 Robot Locomotion Group @ CSAIL (Drake) | BSD 3-Clause: `licenses/kuka_iiwa_14.txt` |
| SO-ARM100, SO-101 | The Robot Studio | Apache 2.0: `licenses/trs_so_arm100.txt`, `licenses/robotstudio_so101.txt` |
| Koch low-cost arm | Alexander Koch, LeRobot | Apache 2.0: `licenses/low_cost_robot_arm.txt` |
| Allegro Hand | 2016 SimLab | BSD 2-Clause: `licenses/wonik_allegro.txt` |
| LEAP Hand | 2023 Ananye Agarwal | MIT: `licenses/leap_hand.txt` |
| ALOHA | 2023 Trossen Robotics | BSD 3-Clause: `licenses/aloha.txt` |
| RB-Y1 | 2024 Rainbow Robotics | Apache 2.0: `licenses/rainbow_robotics_rby1.txt` |
| Unitree G1 | 2016-2023 HangZhou YuShu Technology Co., Ltd. | BSD 3-Clause: `licenses/unitree_g1.txt` |
| TALOS | PAL Robotics | Apache 2.0: `licenses/pal_talos.txt` |
| PiPER | 2024 RosenYin (AgileX) | MIT: `licenses/agilex_piper.txt` |
| DG-5F-M | 2026 Tesollo | BSD 3-Clause: `licenses/dg5f.txt` |

The models themselves aren't here; `python -m engine.get_models` fetches them, each with its licence.
