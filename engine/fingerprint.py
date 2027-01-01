"""What a count of a job depends on, in one short number: its own code and its products. A record in never.json belongs to the job as it was when it was counted;
test_fingerprint.py compares the two. python -m engine.fingerprint prints today's for every job, or those of an older commit with its name behind it."""
import ast
import hashlib
import re
import subprocess
import sys
import tomllib
from pathlib import Path

HERE = Path(__file__).parent
SHARED = ("base", "_finish")      # every job uses them: not in here, or every small change would ask for every count again
# What a job is called and how it is looked at, its ready-made settings, its notes, and which robots it is offered to: none of these changes a run of the usual job.
WORDS = {"name", "about", "VIEW", "START", "ORDER", "PRESETS", "MODEL_LIMIT", "NOTES", "NOT_FOR", "WHY_NOT", "ROBOTS", "DRAFT"}
LOOKS = (".md", ".png", ".jpg", ".webp", ".txt", ".html")       # read by people only


def read(path, commit=None):
    """A file's bytes, as it is here or as it was; None if it isn't there."""
    if commit is None:
        return (HERE.parent / path).read_bytes() if (HERE.parent / path).is_file() else None
    r = subprocess.run(["git", "show", f"{commit}:{path}"], cwd=HERE.parent, capture_output=True)
    return r.stdout if r.returncode == 0 else None


def bare(text):
    """The code without comments, spacing, descriptions and sentences. A string with a space in it is a sentence for a person: it changes no run."""
    tree = ast.parse(text)
    for node in ast.walk(tree):
        if isinstance(node, (ast.Module, ast.ClassDef, ast.FunctionDef)):       # a string standing alone is a description, however short
            node.body = [b for b in node.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant) and isinstance(b.value.value, str))] or [ast.Pass()]
        if isinstance(node, (ast.Module, ast.ClassDef)):
            node.body = [b for b in node.body if not (isinstance(b, ast.Assign) and {t.id for a in b.targets for t in ast.walk(a) if isinstance(t, ast.Name)} <= WORDS and not any(isinstance(t, ast.Attribute) for a in b.targets for t in ast.walk(a)))] or [ast.Pass()]
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and " " in node.value:
            node.value = " "
    return ast.unparse(tree)


def plain(path, data):
    """A product's file as a run reads it: of product.toml the numbers and names, not the sentences about where they come from."""
    def strip(x):
        return {k: strip(v) for k, v in x.items() if k not in ("name", "thing", "here", "source", "maker", "licence")} if isinstance(x, dict) else [strip(v) for v in x] if isinstance(x, list) else " " if isinstance(x, str) and (" " in x or "://" in x) else x
    return repr(strip(tomllib.loads(data.decode()))).encode() if path.endswith(".toml") else data


def modules(task, commit=None, seen=None):
    """The job's file and the files of engine/tasks it builds on, other jobs included (the loose jar is a jar), but for the SHARED ones."""
    seen = {} if seen is None else seen
    source = None if task in seen or task in SHARED else read(f"engine/tasks/{task}.py", commit)
    if source is not None:
        seen[task] = bare(source.decode())
        for node in ast.walk(ast.parse(source)):
            if isinstance(node, ast.ImportFrom) and node.level == 1:
                for name in [node.module] if node.module else [a.name for a in node.names]:
                    modules(name.split(".")[0], commit, seen)
    return seen


def product_files(names, commit=None):
    """Every file of these products that a run can read: shape, weight, friction, limits."""
    for name in sorted(names):
        folder = f"engine/props/{name}"
        if commit is None:
            found = [str(p.relative_to(HERE.parent)) for p in (HERE.parent / folder).rglob("*") if p.is_file() and not p.name.startswith(".") and "__pycache__" not in p.parts]
        else:
            found = subprocess.run(["git", "ls-tree", "-r", "--name-only", commit, folder + "/"], cwd=HERE.parent, capture_output=True, text=True).stdout.split("\n")
        yield from sorted(p for p in found if p and not p.lower().endswith(LOOKS))


def of(task, commit=None):
    """dict(code=..., products=...): eight characters each, "" without a product."""
    code = modules(task, commit)
    known = {p.name for p in (HERE / "props").iterdir() if p.is_dir()}
    names = {n for text in code.values() for n in re.findall(r"""['"]([a-z0-9_]+)['"]""", text) if n in known}
    short = lambda parts: hashlib.sha256("\0".join(parts).encode()).hexdigest()[:8]
    files = [f"{p} {hashlib.sha256(plain(p, read(p, commit))).hexdigest()}" for p in product_files(names, commit)]
    return dict(code=short([f"{n}\n{t}" for n, t in sorted(code.items())]), products=short(files) if files else "")


if __name__ == "__main__":
    at = sys.argv[1] if len(sys.argv) > 1 else None
    for path in sorted((HERE / "tasks").glob("[a-z]*.py")):
        if path.stem not in SHARED and read(f"engine/tasks/{path.name}", at):
            print(path.stem, *of(path.stem, at).values())
