"""A lighter copy of a robot's model (engine/light.py) may differ from the maker's only in what is seen."""
import os
import unittest
from unittest.mock import patch

import mujoco

from . import bodies
from .bodies import BODIES, MODELS
from .light import same


def copies():
    files = {f for row in BODIES.values() for f in (row["file"], row.get("gripper"), row.get("hand", {}).get("file")) if isinstance(f, str)}
    return sorted(f for f in files if (MODELS / f).with_name((MODELS / f).stem + "_light.xml").exists())


class Light(unittest.TestCase):
    def test_a_lighter_copy_has_the_makers_physics(self):
        # masses, joints, motors and every shape that touches: equal number for number, the touching outlines to 0.01 mm
        if not copies():
            self.skipTest("no lighter copies in this models folder")
        for file in copies():
            with self.subTest(file):
                light = (MODELS / file).with_name((MODELS / file).stem + "_light.xml")
                old, new = mujoco.MjModel.from_xml_path(str(MODELS / file)), mujoco.MjModel.from_xml_path(str(light))
                same(old, new)
                self.assertLess(new.nmeshface, old.nmeshface, "the copy is not lighter")

    def test_the_makers_own_file_can_still_be_asked_for(self):
        if not copies():
            self.skipTest("no lighter copies in this models folder")
        file = copies()[0]
        light, _ = bodies._load(file)
        with patch.dict(os.environ, {"ENGINE_SHAPES": "maker"}):
            maker, _ = bodies._load(file)
        self.assertLess(light.compile().nmeshface, maker.compile().nmeshface)
