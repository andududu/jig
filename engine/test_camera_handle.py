"""Script with camera and the drawer's black handle: it is found by its shape, with the sizes from the maker's file. Nothing here draws with MuJoCo."""
import unittest

import cv2
import numpy as np

from engine.brains.camera import faces, locate
from engine.eyes import SIZE, calibration
from engine.run import TASKS
from engine.tasks.drawer import FRONT, HEIGHT, USE


def pixel(place, lens):
    """Where a point on the table's side lands in the picture, column and row."""
    origin, rotation, focal = lens
    x, y, z = rotation.T @ (np.asarray(place) - origin)
    return SIZE[1] / 2 - focal * x / z, SIZE[0] / 2 + focal * y / z


def picture(handle, lens, light=1.0, bar=True, arm=False):
    """The overhead picture as far as the search looks at it: a pale table, the dark shadow side of the front, and the bracket."""
    big = 8       # drawn eight times larger and made smaller, so an edge can lie inside a pixel
    img = np.full((SIZE[0] * big, SIZE[1] * big), 190.0)
    half, along, up = USE["grip_half_size"]
    top = handle[2] + up
    def box(x0, x1, y0, y1, grey):
        corners = np.array([pixel((x, y, top), lens) for x in (x0, x1) for y in (y0, y1)]) * big
        (u0, v0), (u1, v1) = corners.min(axis=0), corners.max(axis=0)
        img[round(v0):round(v1), round(u0):round(u1)] = grey
    x, y = handle[:2]
    front = x - USE["grip"][0]
    box(front - 0.004, front + 0.004, y - 0.116, y + 0.116, 45)
    if bar:
        box(x - half, x + half, y - along, y + along, 20)
        for side in (-1, 1):
            box(x, front, y + side * along - 0.005, y + side * along + 0.005, 20)
    if arm:
        img[:, :30 * big] = 15        # a dark arm reaching in from the edge
    small = cv2.resize(img, (SIZE[1], SIZE[0]), interpolation=cv2.INTER_AREA) * light
    return np.repeat(small.clip(0, 255).astype("uint8")[:, :, None], 3, axis=2)


class BlackHandle(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.task = TASKS["drawer"]({})
        cls.objects, cls.lens = faces(cls.task), calibration()
        cls.usual = cls.task.usual()

    def test_the_sizes_are_the_makers(self):
        bar = self.objects["handle"]
        self.assertEqual((bar.width, bar.height), (2 * USE["grip_half_size"][0], 2 * USE["grip_half_size"][1]))
        self.assertEqual(bar.centre, HEIGHT)

    def test_found_within_two_millimetres_wherever_it_stands(self):
        for along, across in ((0, 0), (0.0013, -0.0007), (-0.05, 0.06), (0.02, -0.094), (-0.031, 0.0885)):
            handle = self.usual["handle"] + [along, across, 0]
            with self.subTest(moved_mm=(1000 * along, 1000 * across)):
                places, points = locate(picture(handle, self.lens), self.objects, self.lens)
                self.assertLess(1000 * np.linalg.norm(places["handle"] - handle), 2)
                self.assertLess(1000 * np.linalg.norm(places["drawer"] - self.usual["drawer"] - [along, across, 0]), 2)
                self.assertIn("handle", points)

    def test_found_in_dim_and_in_bright_light(self):
        for light in (0.45, 0.7, 1.3):
            with self.subTest(light=light):
                self.assertIn("handle", locate(picture(self.usual["handle"], self.lens, light), self.objects, self.lens)[0])

    def test_nothing_is_reported_without_the_handle(self):
        self.assertEqual(locate(picture(self.usual["handle"], self.lens, bar=False), self.objects, self.lens), ({}, {}))
        self.assertEqual(locate(np.full((*SIZE, 3), 190, "uint8"), self.objects, self.lens), ({}, {}))

    def test_a_dark_arm_at_the_edge_does_not_count(self):
        places, _ = locate(picture(self.usual["handle"], self.lens, arm=True), self.objects, self.lens)
        self.assertLess(1000 * np.linalg.norm(places["handle"] - self.usual["handle"]), 2)


if __name__ == "__main__":
    unittest.main()
