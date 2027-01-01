"""Keep the static copies in sync without requiring a Markdown package to run Jig."""
from importlib.util import find_spec
import re
from types import SimpleNamespace
import unittest

from .guide_pages import GUIDES, HERE, WEB, page, source_note


class GuidePages(unittest.TestCase):
    def test_menu_targets(self):
        home = (WEB / "add-your-own.html").read_text()
        self.assertEqual(re.findall(r'<li><a id="([^"]+)" href="([^"]+)"', home), [
            ("object", "./#/new?add=object"),
            ("brain", "own-brain.html"),
            ("robot", "own-robot.html"),
            ("job", "own-job.html"),
            ("simulator", "own-simulator.html"),
        ])

    def test_guides_name_the_simulator_jig_runs_on(self):
        """The version is decided in environment/jig.in. A guide that still names the old one turns this red."""
        jig = re.search(r"^mujoco==(\S+)", (HERE / "environment/jig.in").read_text(), re.M)[1]
        for guide in ("OWN-ROBOT.md", "OWN-JOB.md", "README.md"):
            said = re.findall(r"\buse python [\d.]+ with[^.]*?mujoco (\d+\.\d+\.\d+)|^needs python [\d.]+, `mujoco` (\d+\.\d+\.\d+)",
                              (HERE / guide).read_text(), re.I | re.M)
            self.assertEqual([a or b for a, b in said], [jig], guide)

    def test_export_guide_names_the_batch_download(self):
        label = "Training data"
        self.assertIn(f'"{label}"', (WEB / "batch.js").read_text())
        self.assertIn(f"<strong>{label}</strong>", (WEB / "export-guide.html").read_text())

    def test_coin_example(self):
        """Run the guide's snippets against the selected arm. Feed contacts without stepping physics."""
        import mujoco
        from .bodies import add_body
        from .tasks.base import CYL, Task, loose

        guide = (HERE / "OWN-JOB.md").read_text()
        build, measure, choose = re.findall(r"```python\n(.*?)```", guide, re.S)
        example = dict(kind=Task, key="coin")
        exec(choose, example)
        self.assertEqual(example["body"], "panda")

        scene = mujoco.MjSpec()
        add_body(scene, example["body"], "coin")
        coin = SimpleNamespace(usual=lambda: {"coin": (0.46, -0.16, 0.014)})
        exec(build, dict(w=scene.worldbody, self=coin, loose=loose, CYL=CYL))
        model = scene.compile()
        disc = model.geom("disc").id
        self.assertEqual(model.geom_bodyid[disc], model.body("coin").id)
        left, right = (model.body("r_" + side + "_finger").geomadr[0] for side in ("left", "right"))

        def guided(inside, *contacts):
            coin.sim = SimpleNamespace(contacts=lambda: contacts)
            exec(measure, dict(self=coin, m=model, inside=inside))
            return coin.inserted

        grip = [(left, disc, 1), (disc, right, 1)]
        self.assertFalse(guided(False, *grip))  # held above the pocket
        self.assertFalse(guided(True))          # dropped
        self.assertFalse(guided(True, grip[0]))
        self.assertTrue(guided(True, *grip))
        self.assertTrue(guided(True))           # released in place
        self.assertFalse(guided(False))         # taken out again

    def test_guides(self):
        home = (WEB / "add-your-own.html").read_text()
        for name, output in GUIDES.items():
            with self.subTest(name=name):
                source = HERE / name
                path = WEB / output
                self.assertIn(f'href="{path.name}"', home)
                html = path.read_text()
                self.assertIn(source_note(source), html, "Run python -m engine.guide_pages")
                if find_spec("markdown_it"):
                    self.assertEqual(html, page(source))
                self.assertIn('href="add-your-own.html"', html)
                for link in re.findall(r'href="([^#"]+)', html):
                    self.assertTrue((WEB / link).exists(), link)
