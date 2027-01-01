"""Runs that wait their turn, for a computer that other jobs use too.

Set ENGINE_SLOTS to a slot.py that shares the computer out. Without it, runs just go at low priority.
"""
import importlib.util
import os
import threading
import time
from concurrent.futures import ProcessPoolExecutor

SLOTS = os.environ.get("ENGINE_SLOTS")
_slots = None


def _sharing():
    global _slots
    if _slots is None:
        spec = importlib.util.spec_from_file_location("slot", SLOTS)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        _slots = module         # only once it is complete: two batches may ask at the same moment
    return _slots


def turn():
    """A free place on the shared computer, given back at the end of the with block."""
    return _sharing().slot()


def tight():
    """True in the hours when the computer is kept clear for other work."""
    return bool(SLOTS) and _sharing().cap() <= 2


def queued(config, **how):
    from .run import run
    if not SLOTS:
        return run(config, False, **how)
    with turn():
        return run(config, False, **how)


def worker(nice=0):
    """Set up a worker process: its priority, and that it stops when the program that started it is gone."""
    parent = os.getppid()

    def watch():
        while os.getppid() == parent:
            time.sleep(2)
        os._exit(0)
    try:
        os.nice(nice)
    except PermissionError:
        pass        # already at the lowest priority, as when the whole server was started in the background: that is no reason to die
    threading.Thread(target=watch, daemon=True).start()


def pool(workers=None):
    """ENGINE_WORKERS says how many runs may go at once."""
    return ProcessPoolExecutor(workers or int(os.environ.get("ENGINE_WORKERS", 4)), initializer=worker, initargs=(15,))
