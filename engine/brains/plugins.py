"""Load trusted Python files chosen by the operator, never by a page request."""
import os
import sys
from importlib.util import module_from_spec, spec_from_file_location
from pathlib import Path

from .base import Brain


def discover(found):
    folder = os.getenv("ENGINE_BRAINS")
    if not folder:
        return
    root = Path(folder).expanduser()
    if not root.is_dir():
        raise ValueError("ENGINE_BRAINS must point to a folder of Python files.")
    for file in sorted(root.glob("*.py")):
        if file.name.startswith("_"):
            continue
        spec = spec_from_file_location(f"engine_plugin.{file.stem}", file)
        module = module_from_spec(spec)
        sys.modules[spec.name] = module
        spec.loader.exec_module(module)
        for cls in vars(module).values():
            if isinstance(cls, type) and issubclass(cls, Brain) and cls.__module__ == spec.name and cls.name:
                key = cls.key or file.stem
                if key in found:
                    raise ValueError(f"Brain name already in use: {key}")
                found[key] = cls
