"""The table job's real things, all scans from the YCB set: weight, grip, support, tines, room on the mat and both ends of each place."""
import unittest

import mujoco
import numpy as np

from . import props, run as R
from .brains.camera import faces
from .tasks.table import FLAT, PLATE, PRODUCT, SURFACE, USE

CUTLERY = ("fork", "knife")


class RealCutlery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        config = R.clean(dict(body="panda", brain="watch", task="table", seed=0, settings=dict(shift=0)))
        cls.task, cls.model, _ = R.build(config)

    def test_weight_size_and_rest(self):
        m = self.model
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        for key, grams, length in (("fork", 34, 197.6), ("knife", 31, 214.8)):
            body = m.body(key)
            self.assertAlmostEqual(body.mass[0] * 1000, grams, places=4)
            a = props.shape(PRODUCT[key])
            seen = np.vstack([a["handle_v"], a["head_v"]])
            self.assertAlmostEqual(np.ptp(seen[:, 0]) * 1000, length, delta=0.5)
            np.testing.assert_allclose([seen[:, 0].min(), seen[:, 0].max()], USE[key]["ends"], atol=0.0005)
            self.assertAlmostEqual(self.task.height(m, d, key), 0, delta=0.1)
            self.assertTrue(a["handle_v"][:, 0].min() < 0 < a["handle_v"][:, 0].max())
            self.assertAlmostEqual(body.ipos[0] * 1000, 23.74 if key == "fork" else 19.08, delta=0.05)
        mujoco.mj_step(m, d, nstep=500)
        self.assertAlmostEqual(m.body("mug").mass[0] * 1000, 118, places=3)
        for key in PRODUCT:
            np.testing.assert_allclose(d.body(key).xpos, self.task.usual()[key], atol=0.001)
            self.assertAlmostEqual(self.task.height(m, d, key), 0, delta=0.25)
            self.assertLess(self.task.speed(d, key), 1)

    def test_separate_tine_tips(self):
        a = props.shape(PRODUCT["fork"])
        # Count disjoint intervals through the four tines. A curved tine
        # may take several convex pieces to preserve its cross-section.
        from scipy.spatial import ConvexHull
        intervals = []
        for i in range(len(a["touch_names"])):
            p = a[f"touch_{i}"]
            if p[:, 0].min() < 0.116 < p[:, 0].max():
                faces = p[ConvexHull(p).simplices]
                start, end = faces.reshape(-1, 3), np.roll(faces, 1, axis=1).reshape(-1, 3)
                crosses = (start[:, 0] < 0.116) != (end[:, 0] < 0.116)
                x, y, _ = start[crosses].T
                dx, dy, _ = (end[crosses] - start[crosses]).T
                width = y + (0.116 - x) * dy / dx
                intervals.append((width.min(), width.max()))
        tines, edge = 0, -np.inf
        for low, high in sorted(intervals):
            tines += int(low > edge + 1e-5)
            edge = max(edge, high)
        self.assertEqual(tines, 4)

    def test_the_laid_things_have_room(self):
        """Seen from above, on their places: nothing touches anything else, the plate is not hidden under fork or knife, and all of it lies on the mat."""
        m, d = self.model, mujoco.MjData(self.model)
        mujoco.mj_forward(m, d)
        mat = [g for g in range(m.ngeom) if m.geom_bodyid[g] == m.body("mat").id][0]
        middle, half = d.geom_xpos[mat][:2], m.geom_size[mat][:2]
        seen = {n: SURFACE[n][:, :2] + self.task.PLACES[n] for n in PRODUCT}
        rim = FLAT["radius"]
        for n, points in seen.items():
            self.assertGreater(np.linalg.norm(points - self.task.MIDDLE, axis=1).min(), rim + 0.004, n)
            self.assertTrue((abs(points - middle) < half).all(), n)
        self.assertTrue((abs(self.task.MIDDLE - middle) + rim < half).all())
        self.assertGreater(seen["mug"][:, 0].min(), seen["knife"][:, 0].max())
        self.assertEqual(self.task.PRODUCTS[-1], PLATE)

    def test_fork_and_knife_lie_a_little_off_their_spots(self):
        """Every start of its own, the same for the same seed, and never into the mug."""
        def start(seed, **s):
            c = R.clean(dict(body="panda", brain="watch", task="table", seed=seed, settings=dict(shift=0, **s)))
            task, m, _ = R.build(c)
            d = mujoco.MjData(m)
            mujoco.mj_forward(m, d)
            R.put_in_place(m, d, task, c["settings"], seed=c["seed"])
            return {n: d.joint(n).qpos[:3] - task.usual()[n] for n in task.usual()}
        first, again, other = start(3), start(3), start(4)
        for n in CUTLERY:
            self.assertAlmostEqual(np.linalg.norm(first[n]) * 1000, 5, places=6)
            np.testing.assert_array_equal(first[n], again[n])
            self.assertGreater(np.linalg.norm(first[n] - other[n]), 0.0005)
            self.assertAlmostEqual(np.linalg.norm(start(3, stray=0)[n]), 0, places=9)
        self.assertGreater(np.linalg.norm(first["fork"] - first["knife"]), 0.0005)
        np.testing.assert_allclose(first["mug"], 0, atol=1e-12)
        most = next(f[4] for f in self.task.FIELDS if f[0] == "stray")
        spots = self.task.usual()
        self.assertGreater((spots["mug"][0] + SURFACE["mug"][:, 0].min() - spots["knife"][0] - USE["knife"]["ends"][1]) * 1000, most)

    def test_the_duo_stands_where_its_right_hand_gets_to_the_knife(self):
        """From its usual place that hand was 100 mm off when it went down, and a finger came down on the blade: 0 of 20."""
        r = R.run(R.clean(dict(body="duo", brain="watch", task="table", seed=0, settings=dict(shift=0))), False)
        began = {name: t for t, name in r["steps"][8:10]}
        self.assertLess(began["Go down"] - began["Reach over the knife"], 1.5)
        self.assertTrue(r["passed"], r["why"])
        self.assertEqual(r["stands"], "60 mm further back than for the other jobs")
        for body, task in (("duo", "tray"), ("panda", "table")):      # only the Duo, and only for this job
            self.assertNotIn("stands", R.build(R.clean(dict(body=body, brain="watch", task=task)))[2])

    def test_camera_can_find_both_handles_in_its_design(self):
        regions = faces(self.task)
        self.assertEqual(set(regions), set(self.task.usual()))
        self.assertEqual(regions["knife"], regions["fork"])
        self.assertEqual(regions["fork"].colour, "blue")
        self.assertAlmostEqual(regions["knife"].width, 0.102, delta=0.002)

    def test_grip_changes_what_the_hand_takes_and_not_the_plate(self):
        for value in (None, 0.3, 0.8):
            settings = {} if value is None else {"grip": value}
            c = R.clean(dict(body="panda", brain="watch", task="table", seed=0, settings=settings))
            task, model, _ = R.build(c)
            for product in task.PRODUCTS:
                self.assertEqual(props.product(product)["use"]["friction"], 0.5)
                geoms = [g for g in range(model.ngeom) if model.geom(g).name.startswith(product + "_")]
                self.assertTrue(geoms)
                np.testing.assert_allclose(model.geom_friction[geoms, 0], 0.5 if value is None or product == PLATE else value, err_msg=product)

    def test_cutlery_surfaces(self):
        from scipy.spatial import ConvexHull, cKDTree
        from .props._gaps import outside, sample

        for product in (PRODUCT[key] for key in CUTLERY):
            s = props.shape(product)
            visible = np.vstack([s[k + "_v"][s[k + "_f"]] for k in ("handle", "head")])
            p = [s[f"touch_{i}"].astype(float) * 1000 for i in range(len(s["touch_names"]))]
            hulls = [ConvexHull(points) for points in p]
            bounds = [(v.min(0) - 1e-4, v.max(0) + 1e-4, h.equations) for v, h in zip(p, hulls)]
            exposed = [outside(bounds, i, sample(v[h.simplices], 0.35)) for i, (v, h) in enumerate(zip(p, hulls))]
            union = cKDTree(np.vstack(exposed))
            for name, t in (("scan", s["scan_v"][s["scan_f"]]), ("visible", visible)):
                triangles = t.astype(float) * 1000
                seen = sample(triangles, 0.30)
                tree = cKDTree(seen)
                # From the visual surface to the outside of the assembled pieces.
                gap, _ = union.query(seen)
                self.assertLess(gap.max(), 1, (product, name, seen[gap.argmax()]))
                # From each piece back. A cut passing through solid material
                # cannot put a finger in contact with empty space.
                for i, points in enumerate(exposed):
                    dist, _ = tree.query(points)
                    far = points[dist >= 1]
                    if len(far):
                        self.assertTrue(inside_solid(triangles, far).all(), (product, name, i, far[0]))


def inside_solid(triangles, points):
    """Odd number of crossings along +z. Cull triangles outside the strip first."""
    lower, upper = points.min(0), points.max(0)
    keep = ((triangles[:, :, :2].max(1) >= lower[:2]) & (triangles[:, :, :2].min(1) <= upper[:2])).all(1)
    a, b, c = triangles[keep].transpose(1, 0, 2)
    b, c = b - a, c - a
    det = b[:, 0] * c[:, 1] - b[:, 1] * c[:, 0]
    x, y, z = (points[:, k, None] - a[:, k] for k in range(3))
    with np.errstate(divide="ignore", invalid="ignore"):
        u = (x * c[:, 1] - y * c[:, 0]) / det
        v = (y * b[:, 0] - x * b[:, 1]) / det
        hit = (u > 0) & (v > 0) & (u + v < 1) & (u * b[:, 2] + v * c[:, 2] > z)
    return np.count_nonzero(hit, axis=1) % 2


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
