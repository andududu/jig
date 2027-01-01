# Bring a table arm to Jig

It took about seven minutes to get PiPER carrying a block, including queue time. Everything here is simulated.

## Get the model

Start with a fixed-base MuJoCo XML arm with position servos and a parallel gripper. Keep the meshes and licence with it. Use the robot XML, without its example floor, lights or objects. Use Python 3.12 with MuJoCo 4.2.0, NumPy and Pillow.

Open your local copy of Jig in the folder containing `engine/`. Start with the model folders listed under **The bodies** in [engine/README.md](README.md#the-bodies). The pairs test checks the other robots too. Put your new folder beside them with its licence. Set `ENGINE_MODELS` to their parent folder. For example, `export ENGINE_MODELS="$HOME/models"` puts the PiPER file at `$HOME/models/agilex_piper/piper.xml`.

Look up reach, payload, joint limits and speed, jaw opening, closing time and force. Record sources and units. Label estimates, including whether force means per finger. [PiPER](PIPER.md) shows what to do when model and manual disagree.

## Connect it

In [bodies.py](bodies.py), copy the optional PiPER entry including its file check. Choose a new lowercase key, display name and description. Add a short name under that key to `ROBOT` in [titles.py](titles.py). Leave `unmeasured=True`. If you practise with PiPER itself, keep its `setup` and `stand`. For another arm, replace the XML path in both the file check and the entry. Remove the PiPER setup and stand, then add what your arm needs.

* `file` is relative to the collection. Jig starts from the first keyframe or zero, then solves for `start` in metres. Tabletop z = 0. Face along +x. Compare the printed grip point with the requested start. Lower it or move the base forward for a short arm. The stand specifies base body, position (forward, sideways, height in metres), rotation (w,x,y,z), footprint centre offset and half sizes.
* Use `site` for a named point between the pads (check it isn’t at the very tips), or `tcp=(body_name, (x,y,z))` in the palm's coordinates. Local +z points out along the fingers, y across the gap. Rotate a new point with `quat` if needed.
* `tip` is how far the fingers extend beyond this point. `opening` gives the widest gap, twice the clearance back to the first obstruction, then optionally the smallest gap. Measure collision shapes at both slide limits. On the Lite 6 wide jaws each inner face starts 11.1 mm off centre and travels 0.01–8.1 mm. Double those sums for the gaps. With 12 mm clearance, enter `opening=(0.0384, 0.024, 0.02222)` in metres.
* `grip` names the gripper actuator. `open` and `close` are its control targets. `closing` is seconds per stroke. `fingers_open` sets initial joint positions, including the linked finger. `pads` can name a shared substring of finger bodies for rubber contacts.
* Set `force=dict(now=5, ours=True, source="Model drive shared equally")` for an estimated 5 N per finger. Omit force if unknown.
* A motor taking force instead of position needs conversion. Use a `setup(scene, arm, row, home)` function like `_piper`. For a direct slide with unit gearing, keep the force cap and use the following example. Its stiffness and damping are estimates.

      drive = arm.actuator(row["grip"])
      drive.biastype = mujoco.mjtBias.mjBIAS_AFFINE
      drive.ctrlrange = sorted((row["open"], row["close"]))
      drive.gainprm[0], drive.biasprm[1:3] = 8000, (-8000, -45)

  Jig reads closure from position, so sending newtons directly gives a false reading.

## Check it

Substitute your key below. `watch` is Script, live tracking. Confirm the key before using `engine.check`, which treats an unknown key as no filter.

    python -m engine.robot_pose piper tray pose.png --size 32 --shift 13.75
    python -m unittest engine.test_titles.TestTitles.test_every_robot_has_a_name engine.test_pairs
    python -c "from engine.run import run; r = run(dict(body='piper', task='tray', brain='watch', settings=dict(size=32, shift=13.75)), False); print(r['passed'], r['why'])"

Choose a practice block inside the working gap. The Lite 6 trial used `size=30, height=22` because its jaws cannot take the default 40 mm block. `python -m engine.check tray piper watch` uses four standard starts with the default block. Save those until after practice if you plan to count them.

Inspect all three views. Look for elbow up, jaws open, wrist straight and fingers pointing down. The command flags overlapping contacts and fixed meshes below the tabletop. Look for `<exclude>` in the XML to see which pairs the model skips.

Restart Jig after adding the arm. Choose your robot, **Script, live tracking** and **Put the block in the tray**. For the PiPER example, set **Width** to 32 mm and **Moved aside** under **Disturbances** to 13.75 mm. Press **Run** and inspect the grip at **Lift** and the reach at **Let go**. To make a clip instead, run `python -m engine.clip tray piper watch size=32 shift=13.75` with imageio-ffmpeg installed. If the grip slides, check pad contacts and motor limits. For a formal count, reserve different starts for practice and commit the test rule first. Never put one script's misses in the list of jobs all scripts failed.
