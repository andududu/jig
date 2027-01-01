"""Sensors from the catalogue: the data, the mount, what they report and the brain that uses them."""
import unittest

import mujoco
import numpy as np

from . import job as jobfile
from . import sensors
from .run import BODIES, build, catalog, clean, run

KNOCKED = dict(shift=0, knock=40, knock_high=100)      # the part is pushed 40 mm aside when the hand is already 100 mm above it


class TestTheCatalogue(unittest.TestCase):
    def test_every_number_the_simulation_uses_was_read_at_a_maker(self):
        shown = sensors.describe()
        self.assertGreaterEqual(len(shown), 8)
        self.assertAlmostEqual(shown["bota_sensone_t15"]["jig"]["noise"][2], 0.07 / 6, places=5)      # the maker's six standard deviations
        self.assertIn("Depth from 70 mm", shown["realsense_d405"]["about"])
        self.assertIn("100 readings a second", shown["robotiq_ft300s"]["about"])
        for key, row in shown.items():
            for name, where in row["sources"].items():
                self.assertTrue(str(where["source"]).startswith("https://"), (key, name))
                self.assertTrue(where["quote"], (key, name))

    def test_the_page_is_told_which_robot_can_carry_what(self):
        told = catalog()["sensors"]
        self.assertIn("robotiq_ft300s", told["fits"]["ur5e"])
        self.assertNotIn("robotiq_ft300s", told["fits"]["panda"])      # its hand is part of the arm's model
        self.assertIn("realsense_d405", told["fits"]["panda"])
        self.assertIn("ur5e_flange", told["fits"]["ur5e_franka"])      # the UR5e's own flange sensor, whatever gripper it wears
        self.assertNotIn("ur5e_flange", told["fits"]["gen3"])

    def test_a_wrong_choice_is_refused_in_plain_words(self):
        ask = lambda **more: clean({**dict(body="ur5e", brain="watch", task="tray"), **more})
        self.assertEqual(ask(sensors=["robotiq_ft300s", "realsense_d405"])["sensors"], ["realsense_d405", "robotiq_ft300s"])
        self.assertNotIn("sensors", ask())
        for bad, words in ((dict(sensors=["nope"]), "no sensor called nope"), (dict(sensors=["robotiq_ft300s", "ati_mini45"]), "One force sensor"),
                           (dict(sensors=["robotiq_ft300s"], body="panda"), "cannot put one there")):
            with self.assertRaises(ValueError) as said:
                ask(**bad)
            self.assertIn(words, str(said.exception))
        self.assertIn("MuJoCo only", sensors.problem("ur5e", "drake", ["realsense_d405"], BODIES))     # the others hand out positions, not loads

    def test_a_job_file_carries_the_line(self):
        config = clean(dict(body="ur5e", brain="watch", task="tray", sensors=["robotiq_ft300s"]))
        text = jobfile.write(config)
        self.assertIn("sensors: robotiq_ft300s", text)
        back = jobfile.read(text)
        self.assertEqual(back.config()["sensors"], ["robotiq_ft300s"])
        self.assertEqual(back.puck, "robotiq_ft300s")       # the tool is longer, so the measured checks are not applied
        from .check_job import check
        said = [p for p in check(config) if p["kind"] == "unknown"]
        self.assertEqual(said[0]["short"], "No grip check with a sensor between hand and arm: it makes the tool 37.5 mm longer.")

    def test_a_run_with_the_camera_brain_is_found_again_by_its_title(self):
        from .titles import title
        config = clean(dict(body="ur5e", brain="wristcam", task="tray", settings=dict(knock=40, knock_high=100), sensors=["realsense_d435i"]))
        self.assertEqual(title(config), "UR5e tray, depth camera, knocked")
        self.assertIn("tray and the sort job only", catalog()["brains"]["wristcam"]["about"])


class TestTheForceSensor(unittest.TestCase):
    def test_the_arms_own_flange_sensor_adds_nothing_to_the_arm(self):
        mass = lambda carries: build(clean(dict(body="ur5e", brain="watch", task="tray", **(dict(sensors=carries) if carries else {}))))[1].body_mass.sum()
        self.assertAlmostEqual(mass(["ur5e_flange"]), mass([]), places=6)
        self.assertAlmostEqual(mass(["robotiq_ft300s"]) - mass([]), 0.442, places=4)
        self.assertIsNone(jobfile.read(jobfile.write(clean(dict(body="ur5e", brain="watch", task="tray", sensors=["ur5e_flange"])))).puck)

    def test_it_makes_the_tool_as_much_longer_as_the_maker_says(self):
        def reach(carries):
            _, m, info = build(clean(dict(body="ur5e", brain="watch", task="tray", **(dict(sensors=carries) if carries else {}))))
            d = mujoco.MjData(m)
            mujoco.mj_forward(m, d)
            return np.linalg.norm(d.site(info["site"]).xpos - d.site("r_attachment_site").xpos)
        self.assertAlmostEqual(reach(["robotiq_ft300s"]) - reach([]), 0.0375, places=4)

    def test_it_reads_the_weight_of_what_the_hand_carries(self):
        out = run(clean(dict(body="ur5e", brain="watch", task="tray", sensors=["robotiq_ft300s"])), True)
        self.assertTrue(out["passed"])
        w = out["wrench"]
        self.assertEqual((w["sensor"], w["hz"], w["columns"][:4]), ("robotiq_ft300s", 100, ["t", "fx", "fy", "fz"]))
        rows = np.array(w["rows"])
        carry = next(t for t, label in out["steps"] if label.startswith("Carry"))
        lower = next(t for t, label in out["steps"] if label.startswith("Lower"))
        held = rows[(rows[:, 0] > carry + 0.6) & (rows[:, 0] < lower), 3].mean()        # pulling on the tool is +z
        self.assertTrue(0.6 < held < 1.4, held)       # a 100 g block: 0.98 N
        self.assertLess(abs(rows[:20, 1:4]).max(), 1.5)     # zeroed at the start
        self.assertNotIn("wrench", run(clean(dict(body="ur5e", brain="watch", task="tray")), False))

    def test_resolution_and_range(self):
        _, m, info = build(clean(dict(body="ur5e", brain="watch", task="tray", sensors=["ati_mini45"])))
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        w = sensors.Wrench(m, d, info["carries"]["force"], 0, 0.0005)
        self.assertEqual(w.hz, 2000)        # the maker's box gives up to 7,000 a second; the simulation steps 2,000 times
        w.zero = w.raw() - [0.1, 0, 200, 0, 0, 0]
        w.step(0.0005)
        self.assertEqual(w.now[0], 0.125)       # in steps of 1/16 N
        self.assertEqual(w.now[2], 200.0)
        w.zero = w.raw() - [0, 0, 400, 0, 0, 0]
        w.step(0.001)
        self.assertEqual(w.now[2], 290.0)       # held at the measuring range
        self.assertTrue(w.beyond)


class TestTheDepthCamera(unittest.TestCase):
    def test_no_answer_nearer_than_the_product_sees_and_more_error_further_away(self):
        for key, nearest in (("realsense_d405", 0.07), ("realsense_d435i", 0.195)):
            see = sensors.Depth(sensors.CATALOGUE[key], 0)
            self.assertEqual(see(np.full((4, 4), nearest - 0.005)).max(), 0)
            self.assertGreater(see(np.full((4, 4), nearest + 0.005)).min(), 0)
            self.assertEqual(see(np.full((4, 4), 20.0)).max(), 0)
        see = sensors.Depth(sensors.CATALOGUE["realsense_d405"], 0)
        spread = lambda z: (see(np.full((200, 200), z)) - z).std()
        self.assertAlmostEqual(spread(0.5), 0.005, delta=0.0005)        # the maker's 1 % at the maker's 0.5 m
        self.assertAlmostEqual(spread(0.25), 0.00125, delta=0.0002)     # a quarter of that at half the distance: our rule

    def test_its_pictures_have_the_products_size_and_rate(self):
        out = run(clean(dict(body="ur5e", brain="watch", task="tray", sensors=["realsense_d405"])), True)
        p = out["pictures"]
        self.assertEqual((p["sensor"], p["columns"], p["rows"], p["fps"]), ("realsense_d405", 848, 480, 30))
        self.assertTrue(8 <= len(p["frames"]) <= 24)
        self.assertTrue(all(f["colour"].startswith("data:image/png") and f["depth"].startswith("data:image/png") for f in p["frames"]))
        self.assertNotIn("pictures", run(clean(dict(body="ur5e", brain="watch", task="tray")), True))


class TestTheBrainThatUsesThem(unittest.TestCase):
    def go(self, carries, settings):
        return run(clean(dict(body="ur5e", brain="wristcam", task="tray", settings=settings, sensors=carries)), False)

    def test_it_finds_a_part_that_stands_somewhere_else(self):
        out = self.go(["realsense_d405"], dict(shift=60))
        self.assertTrue(out["passed"], out["why"])
        self.assertLess(out["miss_mm"], 4)

    def test_what_the_camera_can_see_up_close_decides_a_late_knock(self):
        self.assertTrue(self.go(["realsense_d405"], KNOCKED)["passed"])          # answers from 70 mm
        self.assertFalse(self.go(["realsense_d435i"], KNOCKED)["passed"])        # answers from 195 mm: it never sees the knock

    def test_the_same_camera_at_a_smaller_picture_sees_it(self):
        shown = sensors.describe()
        self.assertEqual((shown["realsense_d435i"]["name"], shown["realsense_d435i_small"]["name"]),
                         ("Intel RealSense D435i, 848 by 480", "Intel RealSense D435i, 424 by 240"))
        self.assertEqual(shown["realsense_d435i_small"]["jig"]["nearest_mm"], 105)
        self.assertTrue(self.go(["realsense_d435i_small"], KNOCKED)["passed"])       # answers from 105 mm: no force sensor needed

    def test_with_a_force_sensor_it_notices_the_empty_hand_and_tries_again(self):
        out = self.go(["realsense_d435i", "robotiq_ft300s"], KNOCKED)
        self.assertTrue(out["passed"], out["why"])
        self.assertTrue(any("came down on something" in label and "Try 2" in label for _, label in out["steps"]))
        self.assertLess(out["wrench"]["most"]["force"], 80)      # it stops the hand; without the stop the arm pushed on with over 100 N for a second

    def test_a_sensor_too_coarse_for_the_part_is_not_used_to_weigh_it(self):
        out = self.go(["realsense_d435i", "ur5e_flange"], KNOCKED)     # precision 3.5 N, block 1 N
        self.assertTrue(out["passed"], out["why"])
        titles = [title for title, _ in out["notes"]]
        self.assertIn("Too coarse to weigh", titles)
        self.assertNotIn("Weighed in the hand", titles)
        self.assertTrue(any("came down on something" in label for _, label in out["steps"]))

    def test_it_is_offered_for_the_job_it_was_made_for(self):
        self.assertEqual(catalog()["brains"]["wristcam"]["jobs"], ["tray", "sort"])        # the menu offers it there only

    def test_it_sorts_by_what_it_sees(self):
        out = run(clean(dict(body="ur5e", brain="wristcam", task="sort", settings=dict(shift=60), sensors=["realsense_d405"])), False)
        self.assertTrue(out["passed"], out["why"])

    def test_a_block_seen_in_part_is_placed_by_its_known_size(self):
        out = self.go(["realsense_d405"], KNOCKED)       # after the knock a finger hides part of the block's top
        self.assertTrue(out["passed"], out["why"])
        self.assertLess(out["miss_mm"], 1.5)

    def test_without_a_camera_it_says_what_it_needs(self):
        out = run(clean(dict(body="ur5e", brain="wristcam", task="tray")), False)
        self.assertFalse(out["passed"])
        self.assertIn("needs a depth camera", out["why"])


class Looks(unittest.TestCase):
    """A look is drawn from the run's seed. A camera from the catalogue must not move the other draws, or every start on
    record with a look would come out in other colours."""

    def test_a_look_is_the_same_with_and_without_a_carried_camera(self):
        from .eyes import CARRIED, Eye
        _, m, _ = build(clean(dict(body="ur5e", task="tray", brain="camera")))
        d, camera = mujoco.MjData(m), next(row for row in sensors.CATALOGUE.values() if row["sort"] != "force")
        without, carrying = Eye(m, d, 7).look, Eye(m, d, 7, carried=camera).look
        self.assertNotIn(CARRIED, without.mounts)
        self.assertEqual(without.brightness, carrying.brightness)
        for i, colour in without.colours.items():
            np.testing.assert_array_equal(colour, carrying.colours[i])
        for name, mount in without.mounts.items():
            np.testing.assert_array_equal(mount, carrying.mounts[name])
        self.assertLessEqual(np.linalg.norm(carrying.mounts[CARRIED][0]), 0.0051)      # on the hand it is close to its target


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
