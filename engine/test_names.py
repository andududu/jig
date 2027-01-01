"""Every name a function uses has to exist. Python only notices a missing import when that line runs, and a button that
nobody presses in a test can stay broken on the page for a night (28 December 2026: the comparison of all arms and brains)."""
import builtins
import dis
import importlib
import re
import shutil
import subprocess
import types
import unittest
from pathlib import Path

HERE = Path(__file__).parent


def used(code):
    """The global names this code reads, and the code inside it."""
    for step in dis.get_instructions(code):
        if step.opname in ("LOAD_GLOBAL", "LOAD_NAME"):
            yield step.argval, step.positions.lineno
    for inner in code.co_consts:
        if isinstance(inner, types.CodeType):
            yield from used(inner)


def stored(code):
    for step in dis.get_instructions(code):
        if step.opname in ("STORE_NAME", "STORE_GLOBAL"):
            yield step.argval
    for inner in code.co_consts:
        if isinstance(inner, types.CodeType) and inner.co_flags & 2:       # a function that sets a global
            yield from (step.argval for step in dis.get_instructions(inner) if step.opname == "STORE_GLOBAL")


class Names(unittest.TestCase):
    def test_every_name_exists(self):
        looked, missing = 0, []
        for file in sorted(HERE.rglob("*.py")):
            name = ".".join((HERE.name, *file.relative_to(HERE).with_suffix("").parts)).removesuffix(".__init__")
            try:
                module = importlib.import_module(name)
            except (ImportError, SystemExit):       # needs a package this computer doesn't have
                continue
            looked += 1
            whole = compile(file.read_text(), str(file), "exec")
            # Names the file sets anywhere, also only when it is started as a program, are known; the rest has to come from an import.
            known = set(vars(module)) | set(dir(builtins)) | set(stored(whole))
            for step in whole.co_consts:
                if isinstance(step, types.CodeType):
                    inside = set(step.co_names) if step.co_flags & 2 == 0 else set()      # a class body: its own names
                    missing += [f"{file.name}:{line} {n}" for n, line in used(step) if n not in known and n not in inside]
        self.assertGreater(looked, 30)
        self.assertEqual(missing, [])


class PageNames(unittest.TestCase):
    """One name twice in one file and the browser starts nothing at all: a join without a conflict left two functions called tell
    in batch.js, and every other test was green (31 December 2026)."""
    FILES = sorted((HERE / "web").glob("*.js"))
    KIND = r"(?:async )?(?:function\*?|class|const|let|var) +([\w$]+)"

    def test_what_a_file_imports_exists_and_is_there_once(self):
        text, looked = {f.name: f.read_text() for f in self.FILES}, 0
        for name, t in text.items():
            here = re.findall(rf"^(?:export )?(?:default )?{self.KIND}", t, re.M)
            for group, source in re.findall(r"^import \{([^}]*)\} from \"\./([\w.-]+)\"", t, re.M):
                for theirs, _, ours in (x.strip().partition(" as ") for x in group.split(",") if x.strip()):
                    here.append(ours or theirs)
                    looked += 1
                    self.assertRegex(text[source], rf"(?m)^export .*(?<![\w$]){re.escape(theirs)}(?![\w$])", f"{name} asks {source} for {theirs}")
            self.assertEqual({n for n in here if here.count(n) > 1}, set(), f"{name} has these names twice")
        self.assertGreater(looked, 50)

    @unittest.skipUnless(shutil.which("node"), "node reads the files as the browser does")
    def test_every_file_can_be_read(self):
        for f in self.FILES:
            done = subprocess.run(["node", "--input-type=module", "--check"], input=f.read_text(), capture_output=True, text=True)
            self.assertEqual(done.returncode, 0, f"{f.name}: {done.stderr[-600:]}")
