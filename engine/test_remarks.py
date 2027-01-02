"""Every reason the check knows reaches the page, or stands in the list of what is left out (."""
import re
import unittest
from pathlib import Path

from . import remarks
from .check_job import HANGS_ON_MUJOCO, check
from .run import TASKS, clean

HERE = Path(__file__).parent


def said(body, task, brain="watch", **settings):
    return check(clean(dict(body=body, task=task, brain=brain, seed=0, settings=settings)))


def why(body, task, brain="watch", **settings):
    found = remarks.line(said(body, task, brain, **settings))
    return remarks.reason(found) if found else ""


class Remarks(unittest.TestCase):
    def test_every_kind_is_shown_or_left_out_on_purpose(self):
        kinds = set(re.findall(r'complain\("note", "(\w+)"', (HERE / "check_job.py").read_text()))
        self.assertGreater(len(kinds), 4)
        self.assertEqual(kinds - set(remarks.LINE) - set(remarks.BESIDE) - set(remarks.NOT_SHOWN), set())

    def test_a_sentence_nobody_listed_is_sent(self):
        self.assertEqual(remarks.reason(dict(short="18 of 20 passed.", text="With the usual settings the UR5e passed this job from 18 of 20 starts. Its elbow shakes. Run it to find out.")), "Its elbow shakes.")

    def test_what_the_starts_did_not_move_is_said(self):
        made_up = "With the usual settings the UR5e passed this job from at least 19 of 20 starts. That is from runs, not from a rule: nothing else was checked."
        for more in ("The thing it takes stood in the same spot every time.", "It misses from about 40 mm to the right.", "The knob is just as wide as this hand's fingers close, 20 mm: a narrower one slips through."):
            self.assertEqual(remarks.reason(dict(short="at least 19 of 20 passed.", text=f"{made_up} {more}")), more)
        self.assertEqual(why("panda", "sort"), "Only the first orange block moves from start to start. The other blocks always lie in the same spot.")

    def test_why_it_was_not_checked(self):
        """Four that were missed in the first version."""
        text = "This job changed since its rules were measured. So these settings were not checked{}. Run it to find out."
        self.assertEqual(remarks.reason(dict(short="Not checked: these settings.", text=text.format(", though with the usual ones this robot passes the job"))),
                         "This job changed since its rules were measured. So these settings were not checked, though with the usual ones this robot passes the job.")
        self.assertEqual(remarks.reason(dict(short="Not checked: these settings.", text=text.format(""))), "")
        self.assertRegex(why("panda", "button", blur=8), r"^The Franka Panda still presses the button with its hand up to \d+ mm beside it in this direction\.$")
        self.assertRegex(why("panda", "button", knock=40, knock_at=1.2), r"knocks count from about .+ to .+ s\.$")
        self.assertRegex(why("panda", "tray", knock=40, knock_at=1.2) or why("allegro", "tray", knock=40, knock_at=1.2), r"every knock measured so far came at 0\.6 s")
        self.assertIn("Settings changed together were not tried.", why("g1", "tray", blur=8))
        origin = dict(level="note", kind="general", short="From about 50 trial runs.", text="From about 50 trial runs.")
        self.assertIs(remarks.line([origin]), origin)
        self.assertIsNone(remarks.line([origin, dict(level="warning", kind="squeeze", text="It may slip.")]))      # something speaks against it and isn't shown: then the server says so

    def test_tried_but_too_close_to_call_is_not_called_unchecked(self):
        """the SO-ARM100's switch with the hand 25 mm off said "Not checked", with 46 trial runs behind it."""
        found = said("so100", "switch", blur=25)
        self.assertEqual([p["kind"] for p in found if p["level"] != "note"], ["aim"])       # held back for this arm
        self.assertRegex(remarks.line(found)["short"], r"^\d+ trial runs don't settle this one\.$")
        self.assertIsNone(remarks.line(said("so100", "peg", shake=5)))      # its warning says what was seen, so the server takes that
        self.assertRegex(remarks.seen(said("so100", "peg", shake=5), []), r"^Failed with the hole \d+ mm")
        self.assertRegex(remarks.seen(said("allegro", "tray", mass=300, size=60), []), r"^(Block weight|Width or diameter): passed at \d+ (g|mm) when tried, failed at \d+ \2\.$")      # not the vaguer "Settings tried one at a time" that comes before it
        heavy = said("g1", "tray", mass=300)
        self.assertIsNone(remarks.line(heavy))
        self.assertRegex(remarks.seen(heavy, []), r"^Passed at \d+ g when tried, failed at \d+ g\.$")

    def test_a_knock_that_will_not_come_stands_beside_the_count(self):
        line, = remarks.beside(said("panda", "door", knock=40, knock_high=60))
        self.assertEqual(line["short"], "This knock will not come.")
        self.assertRegex(line["why"], r"the knock first comes at \d+ mm\. .+ Set it to \d+ mm or more\.$")

    def test_no_line_twice(self):
        self.assertEqual(why("panda", "button"), "")       # its count, and nothing to add


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
