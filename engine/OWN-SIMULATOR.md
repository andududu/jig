# Add a simulator to Jig

This is work for a programmer. Jig builds the scene in MuJoCo. Your simulator takes over the physics.

1. Copy `engine/sims/drake.py` to `engine/sims/mine.py`. The filename gives Jig the key `mine`.
2. In `Sim(m, d)`, read the model `m` and starting positions and speeds from `d`.
3. Rebuild the shapes, joints and motors. Match masses, friction and which parts can touch.
4. In `step()`, apply the motor targets in `d.ctrl` for one `m.opt.timestep`.
5. Advance `d.time`, write back `d.qpos` and `d.qvel`, then refresh the hand and camera positions.
6. Return each contact from `contacts()` with both MuJoCo shape numbers and the force pressing them together in newtons.
7. In `engine/sims/__init__.py`, add `mine` to `EVERY`. Start with `arms=("panda",)` and `jobs=("tray",)`.
8. Set the package name in `PACKAGES`. If the import name differs from the key, map it in `SIMS`. Restart Jig.
9. Leave `mine` out of `PUSHES` until you can apply and test forces from `d.xfrc_applied`.
10. Compare identical starts with `python -m engine.sims.compare panda tray --sims mine --output trial.json`. Agreement only tells you how the simulations compare.
