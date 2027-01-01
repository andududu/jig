"""An arm and a gripper chosen separately: a pair of the two is a body with a key of its own."""
import unittest

import mujoco
import numpy as np

from .bodies import ARMS, BODIES, HANDS, MODELS, OWN, grip_force, pairs
from .run import build, catalog, clean


def air(key):
    """The air between an arm's last link and the hand bolted to it, in mm along the tool axis (the mount's z axis),
    from the shapes one sees. Negative where the shapes overlap."""
    _, m, _ = build(clean(dict(body=key, brain="watch", task="tray")))
    d = mujoco.MjData(m)
    mujoco.mj_forward(m, d)
    site = m.site("r_" + BODIES[key]["mount"])
    axis, at = d.site_xmat[site.id].reshape(3, 3)[:, 2], d.site_xpos[site.id]

    def along(g):       # how far each corner of this shape lies along the tool axis
        if m.geom_type[g] == mujoco.mjtGeom.mjGEOM_MESH:
            i = m.geom_dataid[g]
            corners = m.mesh_vert[m.mesh_vertadr[i]:m.mesh_vertadr[i] + m.mesh_vertnum[i]]
        else:
            corners = m.geom_aabb[g, :3] + m.geom_aabb[g, 3:] * np.array([[x, y, z] for x in (-1, 1) for y in (-1, 1) for z in (-1, 1)])
        return (d.geom_xpos[g] + corners @ d.geom_xmat[g].reshape(3, 3).T - at) @ axis

    seen = [g for g in range(m.ngeom) if m.geom_group[g] <= 2 and m.geom_rgba[g, 3] > 0]
    wrist = max(along(g).max() for g in seen if m.geom_bodyid[g] == site.bodyid[0])
    hand = min(along(g).min() for g in seen if m.body(m.geom_bodyid[g]).name.startswith("r_g_"))
    return 1000 * (hand - wrist)


class TestPairs(unittest.TestCase):
    def test_every_pair_is_a_body_made_of_known_parts(self):
        for arm, bodies in pairs().items():
            self.assertIn(arm, ARMS)
            self.assertGreater(len(bodies), 1, arm)                  # one gripper is no choice
            self.assertEqual(BODIES[bodies[0]]["gripper"], OWN[arm])  # the pair the arm is usually shown as comes first
            for body in bodies:
                self.assertEqual(BODIES[body]["arm"], arm)
                self.assertIn(BODIES[body]["gripper"], HANDS)
            self.assertEqual(len({BODIES[b]["gripper"] for b in bodies}), len(bodies), arm)      # each gripper once per arm

    def test_the_same_arm_with_another_hand_is_another_body(self):
        self.assertEqual(pairs()["ur5e"][0], "ur5e")
        self.assertIn("allegro", pairs()["ur5e"])                    # the oldest pair: it was a body long before the word
        self.assertEqual(pairs()["iiwa"][0], "iiwa")                 # though the LEAP hand's row stands before it
        self.assertIn("leap", pairs()["iiwa"])

    def test_the_page_is_told_the_parts_in_words(self):
        c = catalog()
        self.assertEqual((c["bodies"]["ur5e"]["arm"], c["bodies"]["ur5e"]["gripper"]), ("UR5e", "Robotiq 2F-85"))
        self.assertEqual((c["bodies"]["allegro"]["arm"], c["bodies"]["allegro"]["gripper"]), ("UR5e", "Allegro Hand"))
        self.assertNotIn("arm", c["bodies"]["g1"])                   # a robot that comes whole has no parts to choose
        self.assertEqual(c["pairs"]["UR5e"][0], "ur5e")
        for arm, bodies in c["pairs"].items():
            self.assertTrue(all(c["bodies"][b]["arm"] == arm for b in bodies), arm)

    def test_every_body_offered_has_its_model_in_the_models_folder(self):
        """The page offers every body that is not a draft, and a run with a missing model file fails."""
        for key, row in BODIES.items():
            files = [row["file"], row.get("hand", {}).get("file"), row.get("gripper") if "/" in str(row.get("gripper")) else None]
            for file in filter(None, files):
                self.assertTrue((MODELS / file).exists(),
                                f"The {row['name']} is offered, but its model file {file} is not in the models folder {MODELS}. "
                                f"Copy the folder there, or mark the body `{key}` as a draft until it is.")

    def test_no_hand_floats_in_front_of_its_arm(self):
        """A hand put on another arm must sit on the flange as seen, not hover before it: at most 2 mm of air between the
        last link's shapes and the hand's."""
        for key, row in BODIES.items():
            if "hand" in row and "mount" in row:
                gap = air(key)
                self.assertLessEqual(gap, 2, f"The {row['name']}: {gap:.1f} mm of air between wrist and hand. "
                                             "A shape between flange and hand is missing, or the hand is mounted too far out.")

    def test_a_hand_brings_its_own_force_to_another_arm(self):
        if "ur5e_franka" in BODIES:                                   # a draft: only there when drafts are shown
            self.assertEqual(grip_force("ur5e_franka"), grip_force("panda"))

    def test_the_force_under_the_makers_motors_has_a_field_of_its_own(self):
        # measured with `motors: maker`; the page shows it without reading it out of the sentence in source
        force = {k: v["force"] for k, v in catalog()["bodies"].items() if v["force"]}
        self.assertEqual((force["so100"]["maker_motors"], force["so101"]["maker_motors"]), (35, 35.5))
        self.assertIn("about 35.5 N", force["so101"]["source"])
        self.assertNotIn("maker_motors", force["panda"])


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)



if __name__ == "__main__":
    unittest.main()
