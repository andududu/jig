"""What a test file needs beside the Panda's model and requirements.txt. Where it isn't there, the file's tests are skipped and say why.

    setUpModule = needs("torch", robots=True)
"""
import unittest
from importlib.util import find_spec


def needs(*packages, robots=False):
    def setUpModule():
        from .bodies import AWAY, GET
        if gone := [p for p in packages if not find_spec(p)]:
            raise unittest.SkipTest(f"needs {' and '.join(gone)}, see engine/environment")
        if robots and AWAY:
            raise unittest.SkipTest(f"needs every robot: {GET}")
    return setUpModule
