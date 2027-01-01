"""Named values: every one has a source, fits its button, lies inside what the engine takes, and is never one the engine refuses."""
import unittest

from . import presets
from .bodies import grip_force
from .run import BODIES, TASKS, clean, fields, lacks

able = lambda task: [b for b in BODIES if task not in lacks(b) and BODIES[b].get("hands", 1) >= TASKS[task].HANDS]


class TestNamedValues(unittest.TestCase):
    def test_every_value_says_where_it_comes_from(self):
        raw = presets.RAW
        rows = list(raw["force"]) + list(raw["parts"]) + [r for values in (*raw["common"].values(), *raw["lists"].values()) for r in values]
        for named in raw["settings"].values():       # and what a single setting adds to its lists
            for spec in named.values():
                for part in spec if isinstance(spec, list) else [spec]:
                    if isinstance(part, str):
                        self.assertIn(part, raw["lists"])
                    elif "ends" in part:
                        self.assertEqual(len(part["ends"]), 3)
                        self.assertTrue(all(len(label) <= presets.LONGEST for label in part["ends"]))
                    else:
                        rows.append(part)
        self.assertGreater(len(rows), 80)
        for r in rows:
            self.assertLessEqual(len(r["label"]), presets.LONGEST, r["label"])
            self.assertTrue(r["source"].strip(), r["label"])
            self.assertEqual(bool(r.get("ours")), r["source"].startswith("our choice"), r["label"])       # nothing of ours passes for a looked-up figure
            if "range" in r:        # where a source gives a range, the value is its middle
                low, high = r["range"]
                self.assertAlmostEqual(r["exact"], (low + high) / 2, delta=0.06 * max(high - low, 1e-9) + 0.05, msg=r["label"])

    def test_every_task_has_three_to_six_for_each_setting_with_a_number(self):
        every = presets.named()
        self.assertEqual(sorted(every), sorted(["force", *TASKS]))
        for task in TASKS:
            named = every[task]
            for key, label, default, low, high, step, unit in fields(task):
                if key in presets.PLAIN or key in TASKS[task].CHOICES or ("part" in named and key in presets.SIDES):        # a choice of two or a count; or named as a whole thing
                    self.assertNotIn(key, named)
                    continue
                if task not in presets.RAW["settings"] and key not in presets.RAW["common"]:
                    continue        # a task that came later and has no names of its own yet: its settings simply have no buttons
                if TASKS[task].SHOWN and key not in TASKS[task].SHOWN and key not in presets.RAW["common"]:
                    continue        # it stands under "More settings", as a plain number
                self.assertIn(key, named, (task, label))
                self.assertTrue(3 <= len(named[key]) <= presets.MOST, (task, label, len(named[key])))
                for v in named[key]:
                    self.assertEqual(set(v) - {"ours", "not_for"}, {"name", "value", "about"}, (task, label, v))      # the shape the page reads
                    self.assertTrue(low <= v["value"] <= high, (task, label, v))
                    self.assertLessEqual(len(v["name"]), presets.LONGEST)
                self.assertEqual([v["value"] for v in named[key]], sorted({v["value"] for v in named[key]}), (task, label))
                self.assertEqual(len({v["name"] for v in named[key]}), len(named[key]), (task, label))
        self.assertEqual([(v["name"], v["value"]) for v in every["tray"]["mass"]],
                         [("AA battery", 23), ("Large egg", 56.7), ("Apple", 182), ("Football", 430), ("Litre of water", 998), ("Brick", 2175)])
        self.assertNotIn("Brick", [v["name"] for v in every["stack"]["mass"]])      # the stack takes 1 kg at most

    def test_when_there_are_too_many_the_usual_value_stays(self):
        rows = [dict(label=str(n), exact=n, source="x") for n in (10, 11, 12, 13, 14, 15, 16, 40)]
        left = presets._entries(rows, 0, 100, 1, "mm", 11)
        self.assertEqual(len(left), presets.MOST)
        self.assertIn(11, [v["value"] for v in left])
        self.assertIn(40, [v["value"] for v in left])

    def test_the_engine_takes_every_value_offered(self):
        every = presets.named()
        for task in TASKS:
            for key, values in every[task].items():
                for v in values:
                    if "why_not" in v:      # an object that does not fit this task comes along with the reason, for the page to grey out
                        continue
                    settings = v["values"] if key == "part" else {key: v["value"]}
                    for body in able(task):
                        clean(dict(body=body, brain="watch", task=task, settings=settings))       # raises if the engine would not take it
                        if not presets.refused(body, task, {}):     # the usual job is one the engine starts for this robot: then so is every value not marked
                            self.assertEqual(presets.refused(body, task, settings), body in v.get("not_for", ()), (task, key, v["name"], body))

    def test_whole_things_for_a_task_that_has_a_part(self):
        every = presets.named()
        self.assertLessEqual({"tray", "stack", "push", "sort"}, {t for t in TASKS if "part" in every[t]})      # and any later task with a part
        tray = {v["name"]: v for v in every["tray"]["part"]}
        self.assertEqual(tray["Drinks can"]["values"], dict(shape=1, size=66, height=122.22))
        self.assertIn("koch", tray["Puzzle cube"]["not_for"])        # 57 mm, and its hand opens 48
        self.assertNotIn("panda", tray["Drinks can"].get("not_for", ()))
        limits = {f[0]: f for f in fields("sort")}
        for v in every["sort"]["part"]:       # sorting takes parts up to 70 mm wide
            if "why_not" not in v:
                self.assertTrue(all(limits[k][3] <= x <= limits[k][4] for k, x in v["values"].items()), v)
            for low, high in v.get("range", {}).values():
                self.assertLessEqual(low, high, v)

    def test_a_job_file_takes_the_whole_object(self):
        from . import job
        spec = job.read("body: ur5e\nbrain: watch\ntask: tray\nobject: stepper_17\n")
        self.assertEqual(spec.problems, [])
        self.assertEqual({k: spec.settings[k] for k in ("shape", "size", "depth", "height", "mass", "grip")}, dict(shape=0, size=42.3, depth=42.3, height=48, mass=365, grip=0.8))
        self.assertEqual(spec.config()["object"], "Stepper, 42 mm")         # the name goes with the run
        self.assertEqual(clean(spec.config())["object"], "Stepper, 42 mm")
        self.assertEqual(spec.survive["height"], (47, 48))
        self.assertEqual(job.read("body: ur5e\nbrain: watch\ntask: tray\nobject: sugar_box\n").problems, [])      # 175 mm tall fits the tray's 220
        tall = job.read("body: ur5e\nbrain: watch\ntask: push\nobject: sugar_box\n")
        self.assertEqual(tall.outside["height"][1:4], (175, 0, 160))          # said, not shrunk, where a task stops at 160

    def test_a_grip_force_only_inside_what_the_maker_allows(self):
        every = presets.named()["force"]
        for body in BODIES:
            grip = grip_force(body)
            if not grip or "low" not in grip:
                self.assertNotIn(body, every, body)     # this gripper can't be set, so nothing is offered
                continue
            values = every[body]
            least = 2 if grip["now"] in (grip["low"], grip["high"]) else 3       # where the usual force is already one end of the range
            self.assertTrue(least <= len(values) <= presets.MOST, (body, len(values)))
            for v in values:
                self.assertTrue(grip["low"] <= v["value"] <= grip["high"], (body, v))
                clean(dict(body=body, brain="watch", task="tray", settings={}, force=v["value"]))
        self.assertEqual([v["name"] for v in every["panda"]], ["Gentlest setting", "Cracks an egg", "Usual", "Fingertip pinch", "Strongest setting"])
        self.assertNotIn("Whole-hand grip", [v["name"] for v in every["ur5e"]])        # a person's full grip is beyond every gripper here


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
