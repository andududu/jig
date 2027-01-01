# AgileX PiPER on the bench

## Hardware and model

Use the standard arm and small two-finger gripper. Keep the entire [Menagerie folder](https://github.com/google-deepmind/mujoco_menagerie/tree/0b8773ab17a2472e819ac366cd9f73d4df352435/agilex_piper) under `ENGINE_MODELS`, including its MIT licence. Jig offers PiPER only with the model installed.

| Quantity | AgileX figure | Source |
| --- | --- | --- |
| Reach | 626 mm | [Standard PiPER specifications](https://global.agilex.ai/products/piper-6-dof-robotic-arm) |
| Payload | 1.5 kg | [Standard PiPER specifications](https://global.agilex.ai/products/piper-6-dof-robotic-arm) |
| Joint travel, base to wrist, degrees | ±154, 0 to 195, −175 to 0, −100 to 112, ±75, ±170 | [AgileX joint table](https://www.agilex.ai/page/690abe7b5e78cfa260412c92?mi=1&rn=PIPER) |
| Maximum speeds, degrees per second | 180, 195, 180, 225, 225, 225 | [AgileX joint table](https://www.agilex.ai/page/690abe7b5e78cfa260412c92?mi=1&rn=PIPER) |
| Opening | 0–70 mm | [Quick manual, two-finger gripper][manual] |
| Force | 40 N rated, 50 N maximum | [Quick manual, two-finger gripper][manual] |
| Closing speed | No linear speed found in the [manual][manual]. We assume 50 mm/s per finger, as on the Panda. | Estimated 0.7 s for the stroke |

[manual]: https://new.agilex.ai/raw/upload/20241017/%EF%BC%88%E5%B7%B2%E5%8E%8B%E7%BC%A9%EF%BC%89%E6%AD%A3-PiPER%E4%BD%BF%E7%94%A8%E6%89%8B%E5%86%8C_%E4%B8%AD%E6%96%87%E7%89%880925_52071.pdf#page=11

The older manual gives different wrist travel. We used the current joint table, keeping narrower model stops. Jig limits joint targets to 1.2 rad/s and carries the arm's own weight. It does not enforce rated payload. We kept the model's 100 Nm caps and chose stiffer position servos. These are simulation assumptions. The manual does not specify force per finger. We assumed 40 N per side, limited the shared drive to 80 N and stiffened its coupling and pad contacts. With a 40 mm, 100 g block shifted 13.75 mm for practice, the simulated median per side during carry was 40.0 N.

The model's contact boxes extend 60 mm back from the fingertips. The grip point sits 15 mm behind the tips. With the base mounted directly on the table the wrist hit its stop above the tray. We used a 160 mm riser with the arm axis 160 mm forward of the origin. The [mounting drawing, §2.3][manual] shows an 80 × 95 mm foot with four M5 holes on a 70 mm square. The mesh spans −58.5 to +40 mm along the table and ±40 mm across. The 110 mm square stand sits 10 mm back from the axis to cover it. The foot bottoms out exactly at the top, and the first moving link clears it by 80 mm. The stand is a simulated support without bolts or cables. The hand starts 220 mm up. All one-hand jobs cleared the starting contact check.
