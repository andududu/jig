"""Every real product in engine/props is complete: who makes it, where that stands, what is guessed, and a shape that fits its weights."""
import unittest

import numpy as np

from . import props

NEEDED = ("thing", "maker", "product", "part_number", "page", "mass_g", "source", "source_url", "date", "built", "licence", "credit", "may_be_shared")
BUILT = ("the maker's own file", "the maker's own file for the clear one", "a scan of the real object", "built from the maker's catalogue")


class Products(unittest.TestCase):
    def test_each_is_complete(self):
        for folder in sorted(p.parent for p in props.HERE.glob("*/product.toml")):
            with self.subTest(folder.name):
                p, a = props.product(folder.name), props.shape(folder.name)
                self.assertEqual([k for k in NEEDED if k not in p], [])
                self.assertIs(p["may_be_shared"], True)
                self.assertIn(p["built"], BUILT)
                self.assertRegex(p["page"], r"^https://")
                self.assertTrue(p["part_number"] or "number" in str(p["basis"]), "no part number: say so under [basis]")
                self.assertAlmostEqual(sum(x["mass"] for x in p["part"]) * 1000, p["mass_g"], delta=0.01 * p["mass_g"])
                kinds = a["touch_names"].tolist() if "touch_names" in a else []       # none: the job builds a round thing itself, from [use]
                self.assertEqual(len(kinds), len(a.get("touch_volumes", ())))
                self.assertEqual({k for x in p["part"] for k in x.get("touch", ())}, set(kinds))
                seen = np.vstack([a[x["name"] + "_v"] for x in p["part"]])
                self.assertLess(sum(len(a[x["name"] + "_f"]) for x in p["part"]), 10000)
                self.assertLess(np.ptp(seen, axis=0).max(), 1, "metres, not millimetres")
                for i in range(len(kinds)):        # a piece never sticks out of what is seen by more than 1 mm
                    self.assertTrue((a[f"touch_{i}"] >= seen.min(0) - 0.001).all() and (a[f"touch_{i}"] <= seen.max(0) + 0.001).all(), i)
                self.assertEqual(props.card(folder.name)["maker"], p["maker"])
                self.assertEqual(props.card(folder.name)["name"], folder.name)      # a run names its products, so the page finds the card


    def test_a_run_names_its_products_and_an_older_one_none(self):
        """Or every old run of a job would claim the product that came into it later (30 December 2026)."""
        from .run import TASKS, catalog, run
        jobs = catalog()["tasks"]
        for key, kind in TASKS.items():
            self.assertEqual([p["maker"] for p in jobs[key].get("products", [])], [props.card(n)["maker"] for n in kind.PRODUCTS], key)
        with_one = [k for k, t in TASKS.items() if t.PRODUCTS]
        plain = run(dict(body="panda", brain="watch", task="switch"), record=False)
        self.assertEqual(plain.get("products"), list(TASKS["switch"].PRODUCTS) or None)
        for key in with_one[:1]:
            self.assertEqual(run(dict(body="panda", brain="watch", task=key), record=False)["products"], list(TASKS[key].PRODUCTS))

    def test_a_changed_look_keeps_a_products_colour(self):
        """Its colour sits in the material. Read from the shape alone it is MuJoCo's grey, and the light blue cap was drawn grey (30 December 2026)."""
        from .appearance import Appearance
        from .run import build, clean
        m = build(clean(dict(body="panda", brain="watch", task="button", seed=3, settings=dict(look=1))))[1]
        cap = [i for i in range(m.ngeom) if m.body(m.geom_bodyid[i]).name == "cap" and m.geom_matid[i] >= 0]
        self.assertTrue(cap)
        for i in cap:
            own, drawn = m.mat_rgba[m.geom_matid[i], :3], Appearance(m, 3, dict(top=0.8)).colours[i]
            self.assertGreater(np.ptp(own), 0.2)
            self.assertAlmostEqual(np.ptp(drawn) / max(drawn), np.ptp(own) / max(own), 2)       # as strong a colour as before

if __name__ == "__main__":
    unittest.main()
