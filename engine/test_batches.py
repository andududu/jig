"""Who waits for whom: slow batches have their own line, except in the hours when the computer is kept clear.

    python -m engine.test_batches

It is a script: unittest finds no tests in it and says so with "Ran 0 tests", which checks nothing. Run it with the line above.
"""
import json
import re
import tempfile
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
from pathlib import Path

from . import batches
from .run import clean, run

quiet = False
batches.tight = lambda: quiet
one, many = ThreadPoolExecutor(1), ThreadPoolExecutor(6)
busy, most = [0, 0], [0, 0]         # batches at work now, and the most at once: ordinary, slow


def play(config):
    time.sleep(config["takes"])
    return dict(config=config, grippers=2, passed=True, why="", checks=[], seconds=1, tries=1)


@contextmanager
def begin(todo):
    slow = todo[0]["slow"]
    busy[slow] += 1
    most[slow] = max(most[slow], busy[slow])
    both.append(sum(busy))
    pool = one if slow or quiet else many
    try:
        yield [pool.submit(play, c) for c in todo]
    finally:
        busy[slow] -= 1


def go(b, slow, runs=3, takes=0.2):
    return b.start("many", {}, [dict(slow=slow, takes=takes)] * runs, begin, 20, slow)


def ends(b, *all):
    """How long until each of these was done, in seconds."""
    began, out = time.time(), {}
    while len(out) < len(all) and time.time() - began < 15:
        for x in all:
            if x["id"] not in out and (b.folder / (x["id"] + ".json")).exists():
                assert x["state"] == "done", x["state"]
                out[x["id"]] = time.time() - began
        time.sleep(0.02)
    assert len(out) == len(all), "somebody never got a turn"
    return [out[x["id"]] for x in all]


if __name__ == "__main__":
    both = []
    b = batches.Batches(Path(tempfile.mkdtemp()), re.compile(".*"))
    slow, first, second = go(b, True, 8), go(b, False), go(b, False)
    s, f, g = ends(b, slow, first, second)
    assert f < s and g < s and most == [1, 1], (s, f, g, most)
    print(f"a slow batch took {s:.1f} s, two ordinary ones next to it were done after {f:.1f} and {g:.1f} s, one at a time")

    quiet, both = True, []
    slow = go(b, True, 5); time.sleep(0.1)
    first = go(b, False)
    s, f = ends(b, slow, first)
    assert max(both) == 1 and f > s, both
    print("in the quiet hours they share one line")

    quiet, both = False, []         # the quiet hours begin while both kinds are at work and more are waiting
    slow = go(b, True, 5); first = go(b, False, 6, 0.6); time.sleep(0.1); second = go(b, False); time.sleep(0.1); quiet = True
    ends(b, slow, first, second)
    assert both[-1] == 1, both
    print("a batch that was waiting when the quiet hours began waits for both kinds")

    quiet = False
    slow = go(b, True, 5); time.sleep(0.1)
    try:
        go(b, True)
        raise SystemExit("a second slow batch was let in")
    except ValueError:
        pass
    with b.line(patience=1) as mine:
        assert mine
        with b.line(patience=0.2) as second:
            assert not second
    ends(b, slow)
    with b.line(patience=1) as mine:
        assert mine
    print("one slow batch at a time, and whoever gives up waiting leaves nothing locked")

    # A running batch is listed before it has been through a file, so a run may only hold plain numbers. One numpy number
    # in it, and the list of all batches could not be sent while the batch was running.
    r = run(clean(dict(body="panda", brain="watch", task="tray")), False)
    b.live["now"] = (dict(id="now", at=0, kind="many", config=r["config"], state="running", runs=[{k: r[k] for k in ("config", "passed", "why", "checks", "seconds", "tries", "drops", "slid")}]), None)
    assert json.loads(json.dumps(b.all()))[0]["clean"] == 1
    del b.live["now"]
    print("a running batch can be listed")
    one.shutdown(); many.shutdown()
