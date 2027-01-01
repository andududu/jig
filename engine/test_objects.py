"""Somebody's own object: in a job file, saved from the page, and what is refused."""
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from . import job, objects, presets
from .check_job import check, check_text
from .run import clean

FIELDS = dict(size=dict(value=38, low=36, high=40, basis="measured", source="calipers on the bench, 29 Dec"),
              depth=dict(value=60, low="", high="", basis="measured", source="calipers"),      # one reading: a form sends empty ends
              height=dict(value=25, basis="guessed"),
              mass=dict(value=210, low=205, high=215, basis="measured", source="kitchen scale"),
              grip=dict(value=0.5, low=0.3, high=0.8, basis="guessed"))
FILE = """job: bracket

body: ur5e
brain: watch
task: tray
object: Bracket B12
  shape: box
  size: 38 mm, 36 to 40, measured, calipers on the bench, 29 Dec
  depth: 60 mm, measured, calipers
  height: 25 mm, guessed
  mass: 210 g, 205 to 215, measured, kitchen scale
  grip: 0.5, 0.3 to 0.8, guessed
seed: 0
"""


class Saved(unittest.TestCase):
    """Every test gets an empty folder for saved things, never the one beside the real runs."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(objects, "OWN", Path(folder.name) / "objects")
        patch.start()
        self.addCleanup(patch.stop)


class TestWhatIsRefused(unittest.TestCase):
    def errors(self, name="Bracket", shape="box", **changed):
        return objects.own(name, shape, dict(FIELDS, **changed))[1]

    def test_a_whole_thing_is_taken(self):
        whole, errors = objects.own(" Bracket  B12 ", "box", FIELDS)
        self.assertEqual(errors, {})
        self.assertEqual((whole["name"], whole["shape"], whole["yours"]), ("Bracket B12", 0, True))
        self.assertEqual(whole["fields"]["size"], dict(value=38, low=36, high=40, ranged=True, kind="measured", measured=True, source="calipers on the bench, 29 Dec"))
        self.assertEqual(whole["fields"]["depth"], dict(value=60, low=60, high=60, ranged=False, kind="measured", measured=True, source="calipers"))      # one reading, no range
        self.assertFalse(whole["fields"]["height"]["measured"])      # guessed may stand alone

    def test_an_end_on_the_wrong_side_of_the_value(self):
        self.assertEqual(self.errors(size=dict(value=38, low=40, basis="guessed")), dict(size="The low end, 40 mm, is above the value, 38 mm."))
        self.assertEqual(self.errors(grip=dict(value=0.5, high=0.4, basis="guessed")), dict(grip="The high end, 0.4, is below the value, 0.5."))
        self.assertEqual(self.errors(mass=dict(value=210, low=210, high=210, basis="guessed")), {})

    def test_measured_and_published_say_where_from(self):
        self.assertEqual(self.errors(mass=dict(value=210, basis="measured")), dict(mass="A measured weight has to say who measured it, with what or when."))
        self.assertEqual(self.errors(size=dict(value=38, basis="published", source="  ")), dict(size="A published width has to say where it is published."))
        self.assertEqual(self.errors(height=dict(value=25, basis="seen it")), dict(height="Say where the height is from: measured, published or guessed."))

    def test_each_error_has_its_field(self):
        found = objects.own("", "ball", dict(FIELDS, size=dict(value=0, basis="guessed"), mass=None, colour=dict(value=1)))[1]
        self.assertEqual(set(found), {"name", "shape", "size", "mass", "colour"})
        self.assertEqual(found["mass"], "Give its weight.")
        self.assertEqual(objects.own("x" * 41, "box", FIELDS)[1].keys(), {"name"})

    def test_a_cylinder_has_no_depth_and_a_box_has_one(self):
        self.assertEqual(self.errors(shape="cylinder"), dict(depth="A cylinder has a diameter (size) and a height, no depth."))
        self.assertEqual(self.errors(shape="cylinder", depth=None), {})
        self.assertEqual(self.errors(depth=None), dict(depth="Give its depth."))
        self.assertEqual(self.errors(height={}), dict(height="Give its height."))


class TestTheJobFile(Saved):
    def test_a_file_brings_its_own_object(self):
        spec = job.read(FILE)
        self.assertEqual(spec.problems, [])
        self.assertEqual(spec.config()["object"], "Bracket B12")
        self.assertEqual({k: spec.settings[k] for k in ("shape", "size", "depth", "height", "mass", "grip")}, dict(shape=0, size=38, depth=60, height=25, mass=210, grip=0.5))
        self.assertEqual(spec.survive, dict(size=(36, 40), mass=(205, 215), grip=(0.3, 0.8)))      # only what has a low and a high end is varied
        (note,) = [p for p in check_text(FILE)["problems"] if p["kind"] == "source"]
        self.assertEqual(note["short"], "Your object's numbers: 3 of 5 given as measured.")
        self.assertIn("depth 60 mm (measured, one reading, no range)", note["text"])
        self.assertIn("depth and height are run at the one value only", note["text"])
        self.assertNotIn("measured by us", note["text"])

    def test_a_library_thing_by_its_name_or_its_key(self):
        for line in ("object: Stepper, 42 mm", "object: stepper, 42 MM", "object: stepper_17"):
            spec = job.read(FILE.split("object:")[0] + line + "\nseed: 0\n")
            self.assertEqual((spec.problems, spec.object, spec.called), ([], "stepper_17", "Stepper, 42 mm"), line)

    def test_a_name_nobody_knows_is_never_a_library_entry(self):
        spec = job.read(FILE.split("object:")[0] + "object: Stepper 42\nseed: 0\n")
        (p,) = spec.problems
        self.assertEqual((p.level, p.line, p.short), ("error", 6, "No object called `Stepper 42`, and no numbers under it."))
        self.assertIn("Did you mean Stepper, 42 mm?", p.fix)
        self.assertIsNone(spec.object)
        self.assertNotIn("object", spec.config())

    def test_the_librarys_name_with_other_numbers(self):
        (p,) = job.read(FILE.replace("Bracket B12", "sugar box")).problems
        self.assertEqual((p.level, p.line, p.short), ("error", 6, "The library has a `Sugar box` already."))

    def test_the_pages_choice_is_written_by_name_and_reads_back_the_same(self):
        motor = next(t for t in presets.named()["tray"]["part"] if t["name"] == "Stepper, 42 mm")
        config = clean(dict(body="ur5e", brain="watch", task="tray", object="Stepper, 42 mm", settings=dict(motor["values"], shift=30)))
        text = job.write(config)
        self.assertIn("\nobject: Stepper, 42 mm ", text)
        self.assertNotIn("  size:", text)        # the object's own numbers stand in the library, not twice
        self.assertEqual(job.read(text).config(), config)
        changed = clean(dict(config, settings=dict(config["settings"], mass=500)))      # changed after choosing: that one stands under settings
        self.assertIn("  mass: 500 g", job.write(changed))
        self.assertEqual(job.read(job.write(changed)).config(), changed)
        self.assertEqual([p["kind"] for p in check(config)], ["source"])

    def test_a_saved_thing_is_written_with_its_lines(self):
        whole, _ = objects.save("Bracket B12", "box", FIELDS)
        config = clean(dict(body="ur5e", brain="watch", task="tray", object="Bracket B12", settings=dict(shape=0, size=38, depth=60, height=25, mass=210, grip=0.5)))
        text = job.write(config)
        self.assertIn("\n".join(objects.lines(whole)), text)
        self.assertIn("  size: 38 mm, 36 to 40, measured, calipers on the bench, 29 Dec\n  depth: 60 mm, measured, calipers\n", text)
        self.assertEqual(job.read(text).config(), config)
        self.assertEqual(job.read(text).thing["fields"], whole["fields"])

    def test_a_name_that_is_neither_stays_a_remark(self):
        config = clean(dict(body="ur5e", brain="watch", task="tray", object="My thing", settings=dict(size=44)))
        text = job.write(config)
        self.assertIn("# The part is called My thing. It is not in the object library", text)
        back = job.read(text)
        self.assertEqual((back.problems, back.object, back.settings["size"]), ([], None, 44))


class TestSavedThings(Saved):
    def test_saved_listed_deleted_and_brought_back(self):
        whole, errors = objects.save("Bracket B12", "box", FIELDS)
        self.assertEqual(errors, {})
        self.assertRegex(whole["key"], r"^own-bracket-b12-\d{12}$")
        self.assertRegex(whole["saved"], r"^\d{4}-\d\d-\d\d$")
        self.assertEqual([t["name"] for t in objects.saved()], ["Bracket B12"])
        self.assertEqual(objects.move([whole["key"], "../../etc", 7]), [whole["key"]])
        self.assertEqual((objects.saved(), [t["name"] for t in objects.saved(deleted=True)]), ([], ["Bracket B12"]))
        self.assertEqual(objects.move([whole["key"]], back=True), [whole["key"]])
        self.assertEqual([t["name"] for t in objects.saved()], ["Bracket B12"])

    def test_a_name_that_is_taken(self):
        objects.save("Bracket B12", "box", FIELDS)
        self.assertEqual(objects.save("bracket b12", "box", FIELDS)[1], dict(name="There is a saved thing called Bracket B12 already. A saved thing is not changed: pick another name."))
        self.assertEqual(objects.save("Sugar box", "box", FIELDS)[1], dict(name="The library already has a thing called Sugar box. Pick another name."))
        self.assertEqual(objects.save("stepper_17", "box", FIELDS)[1].keys(), {"name"})
        self.assertEqual(len(objects.saved()), 1)

    def test_a_deleted_thing_whose_name_was_taken_again_stays_deleted(self):
        first, _ = objects.save("Bracket B12", "box", FIELDS)
        objects.move([first["key"]])
        with mock.patch.object(objects.datetime, "datetime", wraps=objects.datetime.datetime) as clock:
            clock.now.return_value = objects.datetime.datetime(2027, 1, 2, 3, 4, 5, tzinfo=objects.datetime.timezone.utc)
            second, errors = objects.save("Bracket B12", "box", dict(FIELDS, mass=dict(value=300, basis="guessed")))
        self.assertEqual(errors, {})
        with self.assertRaisesRegex(ValueError, "There is a thing called Bracket B12 again"):
            objects.move([first["key"]], back=True)
        self.assertEqual([t["key"] for t in objects.saved()], [second["key"]])

    def test_the_servers_answers(self):
        code, said = presets.own_request("/api/objects", dict(name="Bracket B12", shape="box", fields=FIELDS))
        self.assertEqual((code, said["thing"]["name"], [t["name"] for t in said["things"]]), (200, "Bracket B12", ["Bracket B12"]))
        code, said = presets.own_request("/api/objects", dict(name="Other", shape="box", fields=dict(FIELDS, size=dict(value=38, high=30, basis="guessed"), mass=dict(value=1, basis="measured"))))
        self.assertEqual((code, set(said["fields"]), said["error"]), (400, {"size", "mass"}, "The high end, 30 mm, is below the value, 38 mm."))
        key = objects.saved()[0]["key"]
        self.assertEqual(presets.own_request("/api/objects/delete", dict(ids=[key])), (200, [key]))
        self.assertEqual(presets.own_things(), dict(things=[], named={}))
        self.assertEqual(presets.own_request("/api/objects/restore", dict(ids=[key])), (200, [key]))
        with self.assertRaises(KeyError):
            presets.own_request("/api/objects/else", {})

    def test_a_file_opened_on_the_page_leaves_its_object_in_the_list(self):
        from .job_server import job_request
        # the page asks at every pause in typing: a name half typed is read, and nothing is saved
        for name in ("Bracket", "Bracket B1"):
            typing = job_request("read", dict(text=FILE.replace("Bracket B12", name), draws=True, grades=True))
            self.assertEqual((typing["ok"], typing["config"]["object"]), (True, name))
        self.assertEqual(objects.saved(), [])
        said = job_request("read", dict(text=FILE, draws=True, grades=True, keep=True))      # opened, or Run pressed
        self.assertTrue(said["ok"], said["problems"])
        self.assertEqual(said["config"]["object"], "Bracket B12")
        self.assertEqual([t["name"] for t in objects.saved()], ["Bracket B12"])
        job_request("read", dict(text=FILE, draws=True, grades=True, keep=True))       # the same again: nothing new, nothing said
        self.assertEqual(len(objects.saved()), 1)
        changed = FILE.replace("210 g, 205 to 215", "300 g, 290 to 310")
        self.assertEqual([p["short"] for p in job_request("read", dict(text=changed, draws=True, grades=True))["problems"] if p["kind"] == "file"], [])      # not while typing
        other = job_request("read", dict(text=changed, draws=True, grades=True, keep=True))
        self.assertEqual([p["short"] for p in other["problems"] if p["kind"] == "file"], ["A saved Bracket B12 has other numbers."])
        self.assertEqual(objects.saved()[0]["fields"]["mass"]["value"], 210)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()


class TestScannedShapes(Saved):
    """A scanned shape (engine/scans.py) is an object of one's own with one line more: `scan: key`."""
    FILE = FILE.replace("  shape: box\n", "  shape: box\n  scan: bracket_b12\n")

    def scans(self, *keys):
        """A folder of its own with these scans kept in it, each a brick of the file's own three sizes (engine/scans.py is
        there now, so no stand-in). Two things to enter, as before."""
        import contextlib
        import tempfile
        from . import scans
        from .test_scans import box_obj
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(scans, "FOLDER", Path(folder.name))
        with patch:
            for key in keys:
                scans.keep(key, key, *scans.prepare(box_obj(0.038, 0.060, 0.025), "brick.obj"), licence="made for the test")
        return patch, contextlib.nullcontext()

    def test_the_mark_is_kept_from_the_page_to_the_file_and_back(self):
        whole, errors = objects.save("Bracket B12", "box", FIELDS, "bracket_b12")
        self.assertEqual((errors, whole["scan"], whole["shape"]), ({}, "bracket_b12", 0))
        self.assertEqual(objects.saved()[0]["scan"], "bracket_b12")
        self.assertIn("  scan: bracket_b12", objects.lines(whole))
        self.assertEqual({e["scan"] for e in presets.own_things()["named"]["tray"]}, {"bracket_b12"})
        a, b = self.scans("bracket_b12")
        with a, b:
            spec = job.read(self.FILE)
            self.assertEqual(spec.problems, [])
            self.assertEqual((spec.thing["scan"], spec.config()["scan"], spec.config()["object"]), ("bracket_b12", "bracket_b12", "Bracket B12"))
            again = job.read(job.write(spec.config()))        # written from the saved thing and read again
            self.assertEqual((again.problems, again.config().get("scan")), ([], "bracket_b12"))
        self.assertNotIn("scan", objects.own("Bracket B13", "box", FIELDS)[0])

    def test_what_is_refused(self):
        self.assertIn("small letters", objects.own("Bracket", "box", FIELDS, "Bracket B12")[1]["scan"])
        self.assertIn("written as a box", objects.own("Can", "cylinder", {k: v for k, v in FIELDS.items() if k != "depth"}, "can")[1]["shape"])
        # a scan that isn't kept here would run as a plain box: the file says so on its own line and runs nothing
        for kept in ((), ("mustard_bottle",)):
            a, b = self.scans(*kept)
            with a, b:
                spec = job.read(self.FILE)
                self.assertEqual([(p.level, p.line) for p in spec.bad()], [("error", self.FILE.splitlines().index("  scan: bracket_b12") + 1)])
                self.assertIn("no scanned shape with the key `bracket_b12`", spec.bad()[0].text)

    def test_a_scan_the_hand_can_t_take_is_said_before_the_run_with_who_can(self):
        """Where the hand takes a scan is worked out from its shape without a run (engine/scans.py grip), so the check says it."""
        import tempfile
        from . import scans
        from .test_scans import box_obj
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        wide = {k: dict(v, value=84) if k in ("size", "depth") else v for k, v in FIELDS.items()}        # 84 mm both ways: too wide for the Panda's 80, inside the xArm's 88.8
        wide["size"] = dict(value=84, low=83, high=85, basis="measured", source="from its scan")
        with mock.patch.object(scans, "FOLDER", Path(folder.name)):
            scans.keep("wide_block", "Wide block", *scans.prepare(box_obj(0.084, 0.084, 0.025), "block.obj"), licence="made for the test")
            whole, errors = objects.save("Wide block", "box", wide, "wide_block")
            self.assertEqual(errors, {})
            text = self.FILE.replace("body: ur5e", "body: panda").replace("object: Bracket B12", "object: Wide block").replace("scan: bracket_b12", "scan: wide_block")
            text = text.replace("size: 38 mm, 36 to 40", "size: 84 mm, 83 to 85").replace("depth: 60 mm", "depth: 84 mm")
            found = [p for p in check_text(text)["problems"] if p["level"] == "error"]
            self.assertEqual(len(found), 1, found)
            self.assertRegex(found[0]["short"], r"^This hand can't take it from above\. The .* can\.$")
            self.assertIn("fingers open only 80 mm", found[0]["text"])
            self.assertEqual(found[0]["fix"], "")      # who can is said already: nothing about laying it on another face, or no robot managing it
            entry = presets.own_things()["named"]["tray"][0]
            self.assertIn("panda", entry["not_for"])
            self.assertNotIn("xarm7", entry.get("not_for", ()))
            fine = [p for p in check_text(text.replace("body: panda", "body: xarm7"))["problems"] if p["level"] == "error"]
            self.assertEqual(fine, [])

    def test_the_check_says_not_measured_and_nothing_from_the_box_tables(self):
        a, b = self.scans("bracket_b12")
        with a, b:
            heavy = self.FILE.replace("mass: 210 g, 205 to 215", "mass: 3900 g, 3800 to 4000").replace("grip: 0.5, 0.3 to 0.8", "grip: 0.1, 0.1 to 0.2")
            for text in (self.FILE, heavy):
                found = check_text(text)["problems"]
                self.assertEqual([(p["level"], p["kind"], p["short"]) for p in found if p["kind"] != "source"], [("note", "unknown", "Not measured yet for scanned shapes.")])
                self.assertIn("measured with boxes and cylinders", found[-1]["text"] if found[-1]["kind"] == "unknown" else [p for p in found if p["kind"] == "unknown"][0]["text"])
            plain = check_text(heavy.replace("  scan: bracket_b12\n", ""))["problems"]       # the same numbers as a plain box: the box tables answer
            self.assertIn("squeeze", {p["kind"] for p in plain})
