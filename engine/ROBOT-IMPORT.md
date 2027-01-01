# Add your robot

Start Jig on the Mac holding your models. From the repository root, with `ENGINE_MODELS` already set, choose a private directory outside the repository for trial runs and robots.

```sh
trial=$(mktemp -d "$HOME/jig-trial.XXXXXXXX")
mkdir "$trial/runs" "$trial/robots"
ENGINE_RUNS="$trial/runs" ENGINE_ROBOTS="$trial/robots" python -m engine.server 4989
```

Open [Add your own](http://127.0.0.1:4989/add-your-own.html) and choose **Robot**. The card should say **No code**. The form also opens from **Robot → Yours → Add your robot** in a new tray job. Without `ENGINE_ROBOTS`, the card opens the Python guide. Use a private instance. The form follows Jig’s host allowlist, including names in `ENGINE_HOSTS`. Keep the same folders when restarting to see your saved robots and runs.

* **Files** takes MuJoCo XML and OBJ or binary STL meshes in a folder or zip. Include the licence. Jig puts the model with the most turning joints first. Check that **Robot XML** names the complete arm. For the Menagerie Panda, choose the whole `franka_emika_panda` folder and keep `panda.xml` selected. The file `hand.xml` contains just the gripper. For the Lite 6, use `lite6_gripper_wide.xml`. Its narrow alternative cannot take the practice block. The limit is 80 MB packed and unpacked, including up to 600 files. Only bundled includes are accepted. Keep all paths relative, with no parent references. Jig ignores image textures and OBJ material libraries.
* **Hand** shows the opening and closing direction estimated from contact shapes and the slide joints. Rotate the picture to check it. Tap between the fingers to set the depth of the grip. Jig keeps it midway between the fingers. Where both sides name their pads, the suggested depth is the middle of the overlap of those pads. Otherwise Jig estimates it from the contact shapes. Check the joint limits and motors in the foldout.
* **Limits** records grip force in newtons, whether the figure covers both fingers, speed in mm/s per finger and payload in kg. A published or measured number needs its source. For practice, enter a payload estimate in kg and select **Guessed** if you have no measurement or published rating. Say separately how you know whether the force applies to each finger. An ambiguous force starts as a guess for both fingers combined. The simulator splits that total equally. The payload is a warning, not a physical cutoff.
* **Try it** uses a suggested stand and an overhead starting pose. Compare **Side** and **Front** to check the base, elbow and downward reach of the hand. Jig picks a block that fits the hand. A replay must finish and a person must approve the pose before saving. A missed pickup remains a miss. A saved arm is available for local individual tray runs with MuJoCo and the script brains. The trial is excluded from the run history.

This first version accepts one fixed arm with six or seven position-controlled turning joints, two equal-travel sliding fingers linked by a joint equality and one gripper motor. Jig supports a direct slide or the Panda's equal-split tendon. Wheels, additional fingers, other tendons, remote runs, custom controllers and batches are outside this version. Joint target stiffness, pad contact, stand and the starting grip point are simulation choices. Jig carries the arm's own weight and models a force-only finger motor as a position servo. Nothing here qualifies a physical robot.

The reader requires the macOS sandbox. If the sandbox is missing, imports stop. The reader has no network access and can only write in the robot’s own directory. A third simultaneous upload is turned away before Jig reads its contents. The library holds up to 50 robot directories or 2 GB, including drafts and models retained for replays.

Each new import has its own directory. The model, bundled notices, approved numbers and replay geometry stay beside the runs. Removing a robot from the menu preserves old replays. On the next upload, abandoned drafts older than a day are removed. A single low-priority worker at a time reads files and runs these interactive trials. It stops after 60 seconds. Waiting for another robot is shown separately and logged separately. Counts still use the shared simulation queue.
