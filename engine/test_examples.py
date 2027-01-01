"""The example job files in engine/jobs still say what they are there to say."""
import unittest
from pathlib import Path

from .check_job import check_text

JOBS = Path(__file__).parent / "jobs"
WRONG = {       # file: a few words of the one thing that is wrong with it
    "coffee-can": "Can't start", "drawer-too-far": "150 mm",
    "heavy-slippery": "Grip too weak", "knocked": "Hand lands 40 mm off", "never-looks": "Hand lands 60 mm off", "soft-arm": "the job asks for 2.2",
    "stiff-button": "the job allows 5 N", "sugar-box": "does not fit this job", "tight-hole": "at most 0.5 mm", "too-wide-a-range": "Fails at the end of a range", "typos": "no body called pand",
    "weight-outside": "off centre"}


def errors(path):
    return [p["short"] for p in check_text(path.read_text())["problems"] if p["level"] == "error"]


class Examples(unittest.TestCase):
    def test_the_good_ones_have_no_error(self):
        for path in sorted(JOBS.glob("*.job")):
            self.assertEqual(errors(path), [], path.name)

    def test_the_wrong_ones_are_wrong_for_the_reason_they_give(self):
        self.assertEqual({p.stem for p in (JOBS / "wrong").glob("*.job")}, set(WRONG))
        for name, words in WRONG.items():
            found = errors(JOBS / "wrong" / f"{name}.job")
            self.assertEqual(len(found), 3 if name == "typos" else 1, (name, found))       # one mistake each; typos.job is about several
            self.assertIn(words, " ".join(found), name)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
