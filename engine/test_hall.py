"""The hall's camera puts a point of the room where the page thinks it is, so pictures side by side make one room.

    python -B -m engine.test_hall
"""
import json
import os
import re
import tempfile
import unittest
from contextlib import ExitStack
from pathlib import Path
from unittest.mock import patch

import numpy as np

from . import hall
from .hall import SIDES, SIZE, VIEW, Bench, benches, job

POINTS = [(0, 0, 0.6), (1, 0, 0.6), (0, 1, 0.6), (1, 1, 0.6), (0, 0, 0.0), (0.5, 0.5, 1.2)]


def spot(p, side=0):
    v = VIEW["sides"][str(side)]
    return np.array(v["zero"]) + p[0] * np.array(v["x"]) + p[1] * np.array(v["y"]) + p[2] * np.array(v["z"])


def test_camera():
    with ExitStack() as stack:
        b = Bench(None, stack)
        m = b.m
        marks = ["hall_pull0", "hall_pull1", "hall_pull2", "hall_front0", "hall_front1", "hall_front2"]
        m.geom_group[:] = 5
        m.geom_group[b.ground] = 0
        for name, p in zip(marks, POINTS):
            g = m.geom(name).id
            m.geom_pos[g], m.geom_size[g], m.geom_group[g], m.geom_rbound[g] = p, (0.012,) * 3, 0, 2
        b.moved()
        r = b.renderer
        r.enable_segmentation_rendering()
        for side in SIDES:
            b.seen_from(side)
            r.update_scene(b.d, b.camera, b.look)
            ids, found = r.render()[..., 0], 0
            for name, p in zip(marks, POINTS):
                x, y = spot(p, side)
                ys, xs = np.where(ids == m.geom(name).id)
                if not len(xs) and side and not (6 < x < SIZE[0] - 6 and 6 < y < SIZE[1] - 6):
                    continue                # from the other sides a corner of the room can lie outside the picture
                assert len(xs), f"{name} at {p} isn't in the picture from side {side}"
                off = np.abs(np.array([xs.mean(), ys.mean()]) - (x, y)).max()
                assert off < 2.5, f"from side {side} a point at {p} is drawn {off:.1f} pixels from where the page expects it"
                found += 1
            assert found >= 3


def test_colours():
    """Seen from as far away as the hall's camera stands, a bench still has its own colours and throws a shadow."""
    with ExitStack() as stack:
        a = np.asarray(Bench(None, stack).draw()).astype(int)
    solid = a[..., 3] == 255
    assert solid.sum() > 5000, "the bench isn't in the picture"
    wood = a[solid][:, :3]
    assert (wood[:, 0] - wood[:, 2] > 40).mean() > 0.2, "the wooden top has lost its colour"
    shadow = (a[..., 3] > 40) & ~solid
    assert shadow.sum() > 2000, "no shadow on the floor"
    assert (a[..., 3] == 0).mean() > 0.4, "the floor isn't see-through"


def test_four_sides():
    """A bench is drawn from every side at once; the page's questions find each picture."""
    name = "20261229-120000-abcd"
    with tempfile.TemporaryDirectory() as folder, patch.object(hall, "RUNS", Path(folder)), patch.object(hall, "catch_up") as later:
        config = dict(body="panda", brain="watch", task="tray", settings={}, seed=0)
        (Path(folder) / f"{name}.hall.json").write_text(json.dumps(config))
        hall._noted.pop(name, None)
        assert hall.noted(name) == {}, "nothing is promised before it is drawn"
        hall.keep(name)
        about = hall.noted(name)
        assert about["floor"] == -hall.HEIGHT
        seen = {hall.answer(f"/api/hall/{name}{end}.webp")[1] for end in ("", ".90", ".180", ".270")}
        assert len(seen) == 4 and all(isinstance(s, bytes) for s in seen), "four different pictures"
        assert hall.answer(f"/api/hall/{name}.45.webp")[0] == 404
        (Path(folder) / f"{name}.json.gz").touch()
        assert hall.answer(f"/api/hall/{name}.90.loop.webp")[0] == 202
        later.assert_called_once_with([name], True, 90)
        hall._noted.pop(name, None)


def test_same_bench():
    a = dict(body="panda", brain="watch", task="tray", settings=dict(shift=30), seed=1)
    assert job(a) == job(dict(a, seed=7)), "another start is the same bench"
    assert job(a) == job(dict(a, settings=dict(shift=40))), "another setting is the same bench"
    assert job(a) != job(dict(a, sim="drake")), "another simulator is another bench"
    rows = [dict(id="2", config=dict(a, seed=2), passed=False, why="The gripper closed on nothing. More."), dict(id="1", config=dict(a, settings={}), passed=True, why="")]
    (b,) = benches(rows)
    assert (b["id"], b["runs"], b["passes"], b["passed"], b["why"], b["ids"]) == ("2", 2, 1, False, "The gripper closed on nothing", ["2", "1"])
    assert b["changed"] == [["Moved from its usual spot", 30, "mm"]], "the card tells the settings of the run it shows"


def test_two_grip_forces_are_two_tables():
    """A visitor's 19 of 20 stood hidden behind a 17 of 20 at a lower grip force; of the same job twice the card says it's the newest."""
    config = dict(body="gen3", brain="watch", task="tray", settings={})
    row = lambda i, c, n: dict(id=i, config=c, state="done", total=20, passed=n, at=int(i))
    found = benches([], [row("3", dict(config, force=50), 17), row("2", config, 19), row("1", config, 18)])
    assert [(b["id"], b["passes"], b.get("older")) for b in found] == [("3", 17, None), ("2", 19, 1)], found


def test_a_range_is_no_single_value():
    """On 30 December a visitor read "Block friction 0.375" on a batch that had tried 0.1 to 0.8, and never 0.375."""
    config = dict(body="gen3", brain="watch", task="tray", settings=dict(grip=0.375, shape=1), survive=dict(grip=[0.1, 0.8]))
    (b,) = benches([], [dict(id="b", config=config, state="done", total=20, passed=17, at=1)])
    assert ["Block friction", "0.1 to 0.8", ""] in b["changed"] and ["Shape", "Cylinder", ""] in b["changed"], b["changed"]
    assert len(b["changed"]) == 2


def test_order():
    """Newest first, but never three of the same task in a row while another is left; batches stand among the runs."""
    run = lambda i, task, body="panda": dict(id=str(i), at=100 - i, config=dict(body=body, brain="watch", task=task, settings={}), passed=True, why="")
    rows = [run(0, "tray"), run(1, "tray", "ur5e"), run(2, "tray", "gen3"), run(3, "tray", "iiwa"), run(4, "drawer"), run(5, "stack")]
    assert [b["task"] for b in benches(rows)] == ["tray", "tray", "drawer", "tray", "tray", "stack"]
    batch = dict(id="b", at=99.5, kind="many", state="done", total=20, done=20, passed=18, config=dict(body="panda", brain="watch", task="peg", settings={}))
    found = benches(rows, [batch])
    assert [b["id"] for b in found][:2] == ["0", "b"] and found[1]["link"] == "#/batch/b" and (found[1]["passes"], found[1]["runs"]) == (18, 20)
    assert benches(rows, [dict(batch, at=1, state="running", done=3, passed=3)])[0]["going"], "what is running stands first"
    again = benches(rows, [batch, dict(batch, id="older", at=50, passed=2), dict(batch, id="now", state="running", done=1, passed=1)])
    assert sorted(b["id"] for b in again if "batch" in b) == ["b", "now"] or [b["id"] for b in again if "batch" in b] == ["now"], "the same batch run again is no second bench"


def test_today():
    """Everything of the last day and what is running, however much it is; a quiet day is filled up with the newest before it."""
    from .hall import KEEPS, today
    now, bench = 1_000_000, lambda i, at, **more: dict(id=str(i), at=at, **more)
    busy = [bench(i, now - i * 600) for i in range(KEEPS + 30)] + [bench("before", now - 2 * 86400)]
    kept, older = today(busy, now)
    assert len(kept) == KEEPS + 30 and older == 1, "nothing of the last day is left out"
    quiet = [bench("new", now - 60), bench("long", now - 5 * 86400, going=True), bench("oldest", now - 99 * 86400)] + [bench(i, now - (i + 2) * 86400) for i in range(KEEPS)]
    kept, older = today(quiet, now)
    assert len(kept) == KEEPS and older == 3 and [b["id"] for b in kept][:2] == ["new", "long"] and "oldest" not in [b["id"] for b in kept], "the newest stay, in the order of the list"
    assert today(quiet, now + 400 * 86400) == (sorted_as(quiet, today(quiet, now + 400 * 86400)[0]), 3), "a year without a run and it is still full"
    assert today([], now) == ([], 0) and len(today(quiet[:5], now)[0]) == 5


def sorted_as(found, kept):
    """The kept ones in the order they had in the list."""
    return [b for b in found if b in kept]


class TestHall(unittest.TestCase):
    """So that `python -m unittest` and the release check find them."""
    def test_the_first_jobs_fit_the_camera(self):
        """An empty hall shows jobs to start with. Their pictures were drawn with one camera: after a change to it they have to be drawn again (keep(), then into web/first)."""
        web = Path(hall.__file__).parent / "web"
        first = re.search(r'const FIRST = \{ view: (\[[^\]]+\]), .*?tasks: \[([^\]]+)\]', (web / "hall.js").read_text())
        self.assertEqual(json.loads(first[1]), [*SIZE, VIEW["scale"], *VIEW["middle"], *VIEW["zero"]])
        for task in re.findall(r'"(\w+)"', first[2]):
            for side in SIDES:
                self.assertTrue((web / "first" / f"{task}.{side}.webp").is_file(), f"{task} from side {side}")

    test_camera, test_colours = staticmethod(test_camera), staticmethod(test_colours)
    test_four_sides = staticmethod(test_four_sides)
    test_same_bench, test_order, test_today = staticmethod(test_same_bench), staticmethod(test_order), staticmethod(test_today)


if __name__ == "__main__":
    unittest.main()
