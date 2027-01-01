"""Jobs, one file each. Each builds its objects, lists the steps and says how to check the result.

See engine/OWN-JOB.md for a worked example. The file name is the job's key.
The class needs FIELDS, build, usual, steps, measure and checks.
"""
import os
from importlib import import_module
from pkgutil import iter_modules

from .base import COMMON, SITUATIONS, Task

_found = {}
for _m in iter_modules(__path__):
    if _m.name != "base" and not _m.name.startswith("_"):       # a file that begins with an underscore helps other jobs and is none itself
        for _c in vars(import_module(f"{__name__}.{_m.name}")).values():
            if isinstance(_c, type) and issubclass(_c, Task) and _c is not Task and (os.environ.get("ENGINE_DRAFTS") or not _c.DRAFT):
                _found[_m.name] = _c
TASKS = dict(sorted(_found.items(), key=lambda kv: (kv[1].ORDER, kv[0])))
