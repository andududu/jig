# A learned controller on the same connection

The [plug-in guide](../engine/README.md#plug-in-your-own-brain) covers the two small tray controllers.
Here the hand commands come from LeRobot's Action Chunking Transformer (ACT).

## Try ACT

Use the engine environment with LeRobot and PyTorch. The test used LeRobot 0.7.0 and PyTorch 2.9.1.
Set `ENGINE_MODELS` as usual and pick a fresh folder outside the repository for data and weights.
From the repository root, run these in order. The server uses the same port as the small HTTP example,
so stop that example before starting this server.

    python -m examples.act train ../tray-data
    python -m examples.act serve ../tray-data

On the engine page pick **Franka Panda**, **Your own brain** and **Put the block in the tray**.
Set the address to `http://127.0.0.1:4975/model`, leave photos empty and press **Run**.
The verdict should include a note headed **LeRobot ACT**. Change the path to `/act` to run the timer example.
With the model server running, score all the test positions in a separate terminal.

    python -m examples.act test ../tray-data

**Result in simulation.** ACT passed 20 of 20 previously unseen starts over HTTP.
The largest measured offset along either table axis during the final check was 4.8 mm.
Only the starting position across the table changed. All other tray settings stayed at their defaults,
including zero sensor error. This tests interpolation with accurate positions. It says nothing about
finding the block in an image, recovering from a knock or working on a real robot.

[Training code](act.py) records 21 successful demonstrations by **Script, live tracking** with
`engine.record.episode`. Training shifts run from −100 to +100 mm in steps of 10.
Development used −75, −35, +35 and +75 mm. Test shifts run from −97 to +93 mm in steps of 10.
The model trained for 2,000 updates on one CPU thread.

The model gets time in seconds, hand xyz, block xyz and tray xyz in metres at 10 Hz.
It predicts five commands and uses the first before asking again. Each command has target xyz,
yaw, grip and speed. The server rounds grip at 0.5, limits speed to nonnegative values and
ends the attempt after 8 simulated seconds. There is no image encoder or pretrained ACT weight.
To read the equivalent inputs from a LeRobot tray export, use `timestamp`, the first three
`observation.state` values and `observation.environment_state` in block then tray order.

## What a pretrained SmolVLA still needs

ALOHA cube-transfer weights expect an overhead RGB image,
task text and 14 state values for two arms. They normally produce 14 joint and gripper targets per step.
[This offline probe](smol_step.py) loads the checkpoint and its matching local SmolVLM processor.
It uses the simulator's top image (320 × 240), the tray job name, the ten ACT inputs above
and the same six hand outputs. The network pads those vectors internally.

    HF_HUB_OFFLINE=1 python -m examples.smol_step ../smol-weights ../processor

I measured one prediction of 50 commands in 3.8 seconds on a single CPU thread on a shared Mac.
That exceeds the HTTP deadline of 2 seconds. A serving process would need faster inference or
a longer bounded first call and a queue that serves one command per request while preparing the next group.

Four training updates on a single example took 9.7–13.0 seconds each. At that rate 1,000 updates
would take roughly three hours. This is a timing estimate only. The probe freezes the vision and language
backbone and updates the action expert and projections. It discards the changes. For a tray controller,
fit normalization on the whole training split, fine-tune on varied successful demonstrations,
and evaluate the resulting controller on separate starts. SmolVLA has no tray score here.
