"""Check portable readings against their saved source values."""
import unittest


class TestRunDownload(unittest.TestCase):
    def test_readings_keep_settings_separate_and_preserve_the_old_columns(self):
        from . import downloads
        from .run import spreadsheet
        import json

        c = dict(task="tray", brain="watch", body="panda", sim="bullet", seed=4, settings=dict(shape=0, size=110, depth=0, height=60))
        run = dict(config=c, made_with=dict(jig="abc", bullet="1", mujoco="2"), passed=False, why="Missed",
                   id="x", checks=[], columns=["height"], units=dict(height="mm"), rows=[[0], [7]])
        old = spreadsheet(run)
        new = downloads.readings(run, old)
        self.assertEqual([r[:len(old[0])] for r in new], old)
        row = dict(zip(new[0], new[-1]))
        self.assertEqual((row["setting_height_mm"], row["measured_height_mm"]), (60, 7))
        self.assertEqual((row["config_json"], row["basis"], row["checks_json"]), ("", "", ""))
        self.assertEqual(row["part_depth_mm"], 110)
        self.assertEqual(downloads.describe(run)["dimensions"], dict(width_mm=110, depth_mm=110, height_mm=60))
        self.assertEqual(downloads.dimensions(dict(settings=dict(shape=1, size=33, depth=10, height=0))),
                         dict(width_mm=33, depth_mm=33, height_mm=33))
        self.assertEqual(json.loads(dict(zip(new[0], new[1]))["config_json"]), c)
        self.assertEqual((row["simulator_version"], row["jig_version"]), ("1", "abc"))
        self.assertEqual(downloads.describe(run)["simulator"], "bullet")
        del run["made_with"]
        self.assertEqual(downloads.readings(run, old)[1][new[0].index("jig_version")], "not recorded")

    def test_versions_survive_each_shortening(self):
        from . import batches, own, server
        from concurrent.futures import Future
        from unittest.mock import patch

        row = dict(config=dict(task="tray"), made_with=dict(jig="abc", mujoco="2"), passed=True,
                   grippers=2, checks=[], seconds=1, tries=1, drops=0, slid=0, why="", cause="", miss_mm=None)
        with patch.object(own, "engine_run", return_value=row), patch.object(own, "judge", return_value=row):
            brief = own.run(row["config"], dict(done=None, never=[["drops", ">", 0]]), False)
        job = Future()
        job.set_result(brief)
        self.assertEqual(batches.Batches._result(job, row["config"])["made_with"], row["made_with"])
        self.assertEqual(server.summary(row)["made_with"], row["made_with"])

    def test_deleted_object_and_file_size(self):
        from . import downloads, server
        from .run import clean, spreadsheet
        from unittest.mock import patch

        c = clean(dict(body="panda", task="tray", brain="watch", object="Old part"))
        run = dict(id="20261230-000000-1234", config=c, checks=[], passed=True, grippers=2,
                   columns="t off from_place height speed placed touch drops slid hand_x hand_y hand_z".split(),
                   units={"height": "mm"}, rows=[[i / 50, 127.56, 2.36, 3.45, 2, 0, 1, 0, 2.58, 481, 220, 42]
                                                for i in range(300)], made_with=dict(jig="0123456789", mujoco="3.8.1"))
        with patch.object(downloads.objects, "saved", return_value=[]):
            self.assertEqual(downloads.sources(c), {})
            run["object_sources"] = {"mass": {"value": 100, "kind": "guessed"}}
            self.assertNotIn("object_sources", server.summary(run))
            original = spreadsheet(run)
            new = downloads.readings(run, original)
            self.assertIn("guessed", new[1][new[0].index("object_sources_json")])
            self.assertLessEqual(len(server.table(new)), 1.5 * len(server.table(original)))

    def test_the_licence_of_a_real_product_goes_along(self):
        """A run with a real product, opened as JSON and as CSV: maker, page, credit and licence are in both, and the CSV's old columns stay where they were."""
        import csv
        import io
        import json

        from . import downloads, props
        from .run import TASKS, run, spreadsheet
        from .server import table

        said = {"button_adafruit_471": ("MIT", "Copyright (c) 2016 Adafruit Industries"), "mug_ycb_025": ("CC BY 4.0", "Calli et al.")}
        jobs = {k: t.PRODUCTS for k, t in TASKS.items() if t.PRODUCTS}
        self.assertIn("button", jobs)
        for task, names in jobs.items():
            r = dict(run(dict(body="panda", brain="watch", task=task)), id="20261231-000000-1234")
            whole = json.loads(json.dumps(downloads.describe(r)))
            text = table(downloads.readings(r, spreadsheet(r)))
            header, first, *rest = csv.reader(io.StringIO(text.decode() if isinstance(text, bytes) else text))
            without = downloads.readings({k: v for k, v in r.items() if k != "products"}, spreadsheet(r))[0]
            self.assertEqual((header, header[-1]), (without, "real_products_json"), task)
            self.assertEqual(json.loads(first[-1]), whole["real_products"], task)
            self.assertEqual({row[-1] for row in rest}, {""}, task)
            self.assertEqual([p["name"] for p in whole["real_products"]], list(names))
            for p in whole["real_products"]:
                self.assertEqual((p["licence"], p["page"]), (props.product(p["name"])["licence"], props.product(p["name"])["page"]))
                for words in said.get(p["name"], ()):
                    self.assertIn(words, json.dumps(whole["real_products"]))
                    self.assertIn(words, first[-1])
        plain = dict(run(dict(body="panda", brain="watch", task="switch")), id="20261231-000000-1235")
        if not TASKS["switch"].PRODUCTS:
            self.assertNotIn("real_products", downloads.describe(plain))
            self.assertEqual(downloads.readings(plain, spreadsheet(plain))[1][-1], "")
