"""A shape's kind comes out of the model as a plain number. Since MuJoCo 4 the test `number in (mjGEOM_CYLINDER, ...)` is
always False and gives no error; `int(number) in (...)` works in every version. Run python -B -m unittest engine.sims.test_kinds."""
import ast
import unittest
from importlib.util import find_spec
from pathlib import Path

import mujoco


class KindsTest(unittest.TestCase):
    @unittest.skipUnless(find_spec("pydrake"), "needs Drake")
    def test_drake_sees_a_round_shape(self):
        from .drake import _resolution
        m = mujoco.MjModel.from_xml_string("""
          <mujoco><worldbody>
            <geom type="cylinder" size=".02 .3"/><geom type="capsule" size=".02 .3"/><geom type="box" size=".02 .02 .3"/>
          </worldbody></mujoco>""")
        for g, edge in enumerate((.005, .005, .075)):       # a quarter of the radius, however long the shape is
            self.assertAlmostEqual(_resolution(m, g), edge)

    def test_no_bare_number_is_looked_for_among_kinds(self):
        for file in Path(__file__).parents[1].rglob("*.py"):
            for x in ast.walk(ast.parse(file.read_text())):
                if isinstance(x, ast.Compare) and any(isinstance(o, (ast.In, ast.NotIn)) for o in x.ops):
                    names = {y.attr for c in x.comparators for y in ast.walk(c) if isinstance(y, ast.Attribute)}
                    if any(n.startswith("mj") and n[2:3].isupper() for n in names):
                        whole = isinstance(x.left, ast.Call) and getattr(x.left.func, "id", "") == "int"
                        self.assertTrue(whole, f"{file.parent.name}/{file.name}:{x.lineno}: write int(...) in (...)")

if __name__ == "__main__":
    unittest.main()
