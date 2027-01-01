"""Simple shapes with known contacts, all dimensions in metres."""

import unittest

import numpy as np

from .scan_grip import find


def prism(outline, height):
    """Only the vertical sides matter for these level rays."""
    xy = np.array(outline)
    n = len(xy)
    v = np.column_stack((np.tile(xy, (2, 1)), np.repeat([0, height], n)))
    a = np.arange(n)
    b = (a + 1) % n
    return v, np.vstack((np.c_[a, b, b+n], np.c_[a, b+n, a+n]))


def box(width, depth, height, angle=0):
    x, y = width/2, depth/2
    c, s = np.cos(angle), np.sin(angle)
    u, v = np.array([[-x, -y], [x, -y], [x, y], [-x, y]]).T
    return prism(np.c_[c*u - s*v, s*u + c*v], height)


def turned(profile, n=64):
    """Spin a list of (height, radius) measurements around the vertical."""
    angle = np.arange(n) * 2*np.pi/n
    v = np.vstack([np.c_[r*np.cos(angle), r*np.sin(angle), np.full(n, z)]
                   for z, r in profile])
    a = np.arange(len(v) - n)
    b = np.where(a % n == n-1, a + 1 - n, a + 1)
    return v, np.vstack((np.c_[a, b, b+n], np.c_[a, b+n, a+n]))


class ScanGrip(unittest.TestCase):
    def grip(self, mesh, opening=.08, centre=(0, 0, .05), **hand):
        result = find(*mesh, centre, opening, **hand)
        self.assertTrue(result["ok"], result["why"])
        return result

    def refused(self, mesh, reason, opening=.08, **hand):
        result = find(*mesh, (0, 0, .05), opening, **hand)
        self.assertFalse(result["ok"], result)
        self.assertIn(reason, result["why"])
        return result["why"]

    def test_box(self):
        for angle in (0, np.pi/2, .37):
            r = self.grip(box(.046, .076, .100, angle))
            self.assertAlmostEqual(np.sin(r["yaw"] - angle), 0)
            self.assertAlmostEqual(r["width"], .046)
            self.assertAlmostEqual(r["z"], .05)
            self.assertAlmostEqual(r["lean"], 0)
            self.assertAlmostEqual(r["off"], 0)
            np.testing.assert_allclose(r["at"], [0, 0], atol=1e-9)

    def test_reach(self):
        r = self.grip(box(.04, .11, .21), reach=.078)
        self.assertAlmostEqual(r["z"], .132)
        self.refused(box(.04, .11, .21), "reach", reach=.005)

    def test_offset_mass(self):
        r = self.grip(box(.05, .12, .09), centre=(.01, .023, .045))
        np.testing.assert_allclose(r["at"], [0, .023], atol=1e-9)
        self.assertAlmostEqual(r["off"], 0)

    def test_closing_limit(self):
        r = self.grip(box(.025, .045, .07), least=.035)
        self.assertAlmostEqual(r["width"], .045)
        self.refused(box(.024, .025, .07), "close", least=.035)

    def test_cylinder(self):
        r = self.grip(turned([(0, .03), (.12, .03)]))
        self.assertAlmostEqual(r["width"], .06, delta=.0001)
        self.assertAlmostEqual(r["z"], .06)
        self.assertAlmostEqual(r["off"], 0)

    def test_bottle(self):
        bottle = turned([(0, .055), (.1, .055), (.12, .02), (.18, .02)])
        r = self.grip(bottle)
        self.assertGreaterEqual(r["z"], .129 - 1e-9)
        self.assertAlmostEqual(r["width"], .04, delta=.0001)

    def test_waisted_bottle(self):
        # The shoulders pass through the open hand before it closes at the waist.
        v, f = turned([(0, .032), (.06, .025), (.12, .025), (.145, .031),
                       (.16, .015), (.18, .015)])
        v[:, 1] *= 1.8
        r = self.grip((v, f), reach=.078)
        self.assertAlmostEqual(r["width"], .05, delta=.0001)
        self.assertAlmostEqual(r["z"], .102)
        self.assertAlmostEqual(np.sin(r["yaw"]), 0, delta=.01)

    def test_bulging_box(self):
        # Both sides bow out by 3 mm near the top, above the pad.
        layers = [(0, .030), (.075, .030), (.109, .033), (.12, .033)]
        vertices, faces = [], []
        for (lo, x), (hi, y) in zip(layers, layers[1:]):
            v, f = box(2*x, .11, hi - lo)
            v[4:, 0] *= y/x
            vertices.append(v + [0, 0, lo])
            faces.append(f + 8*len(faces))
        mesh = np.vstack(vertices), np.vstack(faces)
        r = self.grip(mesh)
        self.assertAlmostEqual(r["z"], .06)
        self.assertAlmostEqual(r["width"], .06)
        why = self.refused(mesh, "wider above", opening=.064)
        self.assertIn("68.0 mm", why)
        self.assertIn("64 mm", why)

    def test_ball(self):
        ball = turned([(.06*(1 - np.cos(a)), .06*np.sin(a))
                       for a in np.linspace(0, np.pi, 41)])
        why = self.refused(ball, "open")
        self.assertIn("80 mm", why)

    def test_elbow(self):
        elbow = prism([(0, 0), (.12, 0), (.12, .03), (.03, .03), (.03, .12), (0, .12)], .06)
        r = self.grip(elbow, centre=(.041, .041, .03))
        self.assertAlmostEqual(r["width"], .03)
        np.testing.assert_allclose(sorted(r["at"]), [.015, .041], atol=1e-9)

    def test_cone(self):
        self.refused(turned([(0, .055), (.055, 0)]), "slanted", friction=.4)
        cone = turned([(0, .035), (.2, 0)])
        r = self.grip(cone)
        self.assertAlmostEqual(r["lean"], 2*np.degrees(np.arctan(.175)), delta=.1)
        self.refused(cone, "slanted", friction=.1)

    def test_pad(self):
        self.refused(box(.04, .06, .014), "pads")
        self.refused(box(.04, .04, .06), "pads", pad=(.07, .018))

    def test_wide_rim(self):
        rim = turned([(0, .025), (.1, .025), (.1, .06), (.104, .06)])
        self.refused(rim, "wider above")

    def test_thin_collar_between_samples(self):
        collar = turned([(0, .025), (.097, .025), (.097, .06), (.098, .06),
                         (.098, .025), (.102, .025)])
        self.refused(collar, "wider above")

    def test_spare_opening(self):
        self.refused(box(.079, .095, .080), "spare")
        r = self.grip(box(.079, .095, .080), room=0)
        self.assertAlmostEqual(r["width"], .079)
