"""Brains, one file each. A brain gets readings 50 times a second and says where the hand should go.

To add one: copy watch.py to a new file and change it. The file name is the brain's key.
The class needs a name, a line about itself and act(now). base.py says what the readings are.
A file with several brains in it gives each class its own key.
"""
from importlib import import_module
from pkgutil import iter_modules

from . import trained
from .base import Brain, Move, Now, Scripted, Step, View
from .plugins import discover

_found = {}
for _m in iter_modules(__path__):
    if _m.name != "base":
        for _c in vars(import_module(f"{__name__}.{_m.name}")).values():
            if isinstance(_c, type) and issubclass(_c, Brain) and _c.name and _c.ready() and _c.__module__.endswith("." + _m.name):
                _found[getattr(_c, "key", None) or _m.name] = _c
discover(_found)


class _Late(dict):
    """Lists the brains that were there at the start, and also finds one trained since (brains/trained.py), by its key."""

    def __init__(self, items, late):
        super().__init__(items)
        self.late = late

    def __missing__(self, key):
        if (found := self.late(key)) is None:
            raise KeyError(key)
        return found

    def __contains__(self, key):
        return super().__contains__(key) or self.late(key) is not None

    def get(self, key, default=None):
        try:
            return self[key]
        except KeyError:
            return default


def row(c):
    """What the page lists about a brain."""
    return dict(name=c.name, about=c.about, ask=c.ASK, jobs=c.JOBS, group=c.GROUP, card=c.CARD, sweep=c.SWEEP,
                **({"help": c.HELP} if hasattr(c, "HELP") else {}),
                **({"ranges": c.RANGES} if hasattr(c, "RANGES") else {}),
                alone=c.ALONE, pace=c.PACE, **({"pairs": c.PAIRS} if hasattr(c, "PAIRS") else {}))


KINDS = _Late(sorted(_found.items(), key=lambda kv: (kv[1].ORDER, kv[0])), trained.find)
BRAINS = _Late({k: row(c) for k, c in KINDS.items()}, lambda key: (c := trained.find(key)) and row(c))     # what the page lists


def knows(kind, task, body=None):
    if body is not None and hasattr(KINDS[kind], "PAIRS"):
        return f"{task}-{body}" in KINDS[kind].PAIRS
    return KINDS[kind].JOBS is None or task in KINDS[kind].JOBS


EVERY = [k for k, c in KINDS.items() if c.SWEEP]        # the ones scored when every brain is tried at once


def make(kind, task, usual, **told):
    """A fresh brain for one attempt at one job."""
    return KINDS[kind](task, usual, **told)


def told(kind, given):
    """The answers to what this brain asks for, checked: short pieces of text, nothing else."""
    out = {}
    for key, label, start in KINDS[kind].ASK:
        value = (given or {}).get(key, start)
        if not isinstance(value, str) or len(value) > 300:
            raise ValueError(f"{label} must be a short piece of text")
        out[key] = value.strip()
    return out
