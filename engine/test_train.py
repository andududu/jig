"""Training from the page: python -m unittest engine.test_train. Two short trainings in the simulator, about 20 seconds."""
import json
import os
import tempfile
import threading
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import numpy as np

from . import train
from .brains import BRAINS, EVERY, KINDS, trained
from .learn import fit as old_fit, pairs
from .record import episode
from .run import clean, fields, run
from .starts import TRAIN, config

NAME = "20261230-010203-abcd"
KEY = f"trained-{NAME}"


def passed(shift, brain="watch", task="tray"):
    return dict(config=clean(dict(body="panda", brain=brain, task=task, settings=dict(shift=shift))), passed=True)


class Rules(unittest.TestCase):
    """What is said about a test list, on made-up numbers."""

    def test_gaps_and_halves(self):
        runs = [dict(settings=dict(shift=s)) for s in (-10, 0, 10)]
        cases = [("", dict(settings=dict(shift=s)), None) for s in (-10.5, 4, 9, 30)]
        self.assertEqual(train.gaps(runs, cases), [0.5, 4, 1, 20])
        self.assertEqual(train.halves([2, 0, 1, 0], [0.5, 4, 1, 20]), ([2, 2], [0, 2]))
        self.assertEqual(train.halves([1, 1, 0, 0], [3, 3, 3, 3]), ([2, 2], [0, 2]))        # equally far: still two halves

    def test_practice_starts_are_never_test_starts(self):
        from . import train_again
        for task, body in (("tray", "panda"), ("stack", "panda"), ("button", "panda"), ("drawer", "panda"), ("peg", "panda"), ("tray", "ur5e")):
            tests, practice = train.lists(task, body), train_again.practice(task, body)
            self.assertEqual([len(g["cases"]) for g in practice], [20, 100] if len(tests) == 2 else [20], (task, body))
            for g in practice:
                for _, c, _ in g["cases"]:
                    self.assertFalse(train.same_start(dict(c, brain="watch"), tests), (task, body, c["settings"]["shift"]))
        self.assertEqual((len(set(train_again.SIDEWAYS)), {x % 1 for x in train_again.SIDEWAYS}), (20, {0.25}))

    def test_a_round_is_better_only_by_five_more_gains_than_losses(self):
        row = lambda who, results: dict(who=who, done=len(results), total=len(results), passed=sum(x > 0 for x in results), results=results)
        def table(new, old):
            shown = dict(cases=[""] * len(new), rows=[row("new", new), row("before", old)])
            train.said(shown)
            return [shown]
        self.assertEqual(train.versus(table([2, 1, 0, 0], [0, 1, 2, 0])), dict(gains=1, losses=1, of=4, better=False))
        self.assertEqual(train.versus(table([1] * 6 + [0], [0] * 6 + [1])), dict(gains=6, losses=1, of=7, better=True))
        self.assertEqual(train.versus(table([1] * 5 + [0], [0] * 5 + [1]))["better"], False)       # four more is not five
        self.assertIsNone(train.versus([dict(cases=[""], rows=[row("new", [1])])]))

    def test_memory_needs_a_clear_margin(self):
        row = lambda who, near, far: dict(who=who, done=50, total=50, passed=near + far, near=[near, 25], far=[far, 25])
        for near, far, said in ((24, 22, False), (25, 22, True), (10, 20, False)):
            shown = dict(cases=[""] * 50, only_place=True, rows=[row("new", near, far)])
            train.said(shown)
            self.assertEqual(shown["memory"], said)
        hard = dict(cases=[""] * 50, only_place=False, rows=[row("new", 25, 5)])       # other things differ too: nothing is said
        train.said(hard)
        self.assertNotIn("memory", hard)
        # Inside the trained range is not the same as alike: runs at 80 and 120 g against cases at 100 g differ in more than place.
        runs = lambda *masses: [dict(settings=dict(shift=s, mass=m, look=0)) for s, m in zip((-100, -10, 10, 100), masses)]
        cases = [("", dict(settings=dict(shift=s, mass=100, look=1)), None) for s in (-50, 50)]
        self.assertTrue(train.only_place(runs(100, 100, 100, 100), cases))
        self.assertFalse(train.only_place(runs(80, 80, 120, 120), cases))
        self.assertEqual(train.outside("tray", runs(80, 80, 120, 120), cases)["cases"], 0)

    def test_outside_names_what_training_never_had(self):
        runs = [dict(settings=dict(shift=s, mass=100, look=0, knock=0, knock_at=0.6)) for s in (-50, 50)]
        cases = [("", dict(settings=dict(shift=0, mass=100, look=1, knock=0, knock_at=2)), None),      # light and an idle knock time don't count
                 ("", dict(settings=dict(shift=80, mass=900, look=0, knock=0, knock_at=0.6)), None)]
        found = train.outside("tray", runs, cases)
        self.assertEqual((found["cases"], sorted(found["keys"]), len(found["settings"])), (1, ["mass", "shift"], 2))

    def test_kept_script_counts_belong_to_one_job_and_one_list(self):
        git = lambda *a, **k: SimpleNamespace(stdout="" if a[0][3] == "status" else "abc1234\n")
        with patch.object(train.subprocess, "run", git):
            home, names = Path("/x"), set()
            for task, body in (("tray", "panda"), ("stack", "panda"), ("tray", "ur5e")):
                for t in train.lists(task, body):
                    names.add(train.kept(home, t, "watch").name)
            self.assertEqual(len(names), 5)       # two lists each for the Panda's tray and stack, one for the UR5e: no two share a file
            tray = train.lists("tray", "panda")[0]
            self.assertEqual(train.kept(home, tray, "watch"), train.kept(home, train.lists("tray", "panda")[0], "watch"))
            self.assertNotEqual(train.kept(home, tray, "watch"), train.kept(home, dict(tray, cases=tray["cases"][::-1]), "watch"))
            self.assertNotEqual(train.kept(home, tray, "watch"), train.kept(home, tray, "routine"))
            here = train.kept(home, tray, "watch")
            with patch.object(train, "version", lambda name: "0.0.1"):      # the same commit on another MuJoCo is another count
                self.assertNotEqual(train.kept(home, tray, "watch"), here)

    def test_the_camera_plan_gives_a_time_or_says_it_has_none(self):
        tray = train.camera("tray", "panda")
        self.assertEqual(tray["plans"][0]["name"], "Diffusion Policy")
        self.assertEqual(tray["plans"][0]["lines"][1:], ["Train on a graphics card like the A100: about 55 min.", "Rough figures from our own runs, yours will differ."])
        self.assertIn("X-VLA", tray["unknown"])
        self.assertEqual(train.camera("peg", "panda")["plans"], [])
        self.assertIn("no time to give", train.camera("peg", "panda")["unknown"])

    def test_lists_are_fixed_and_apart_from_what_the_page_draws(self):
        usual, hard = train.lists("tray", "panda")
        self.assertEqual((len(usual["cases"]), len(hard["cases"])), (50, 100))
        self.assertTrue(all("brain" not in c for _, c, _ in usual["cases"] + hard["cases"]))
        self.assertFalse(train.same_start(clean(dict(body="panda", brain="watch", task="tray", settings=dict(shift=37))), [usual, hard]))
        self.assertTrue(train.same_start(dict(usual["cases"][0][1], brain="watch"), [usual, hard]))
        self.assertTrue(train.same_start(clean(dict(body="panda", brain="watch", task="tray", settings=dict(shift=-30))), [usual, hard]))       # the list has -30.02 mm
        # Every job has the frozen sideways starts, on half millimetres, so a start picked on the page is never one of them.
        self.assertEqual((len(train.SIDEWAYS), len(set(train.SIDEWAYS)), {x % 1 for x in train.SIDEWAYS}), (50, 50, {0.5}))
        self.assertEqual([c["settings"]["shift"] for _, c, _ in train.lists("peg", "ur5e")[0]["cases"]], list(train.SIDEWAYS))
        self.assertEqual([(t["key"], len(t["cases"])) for t in train.lists("stack", "panda")], [("usual", 50), ("hard", 100)])
        self.assertEqual([t["key"] for t in train.lists("stack", "ur5e")], ["usual"])       # the hard lists are files for the Panda
        # Every job offered for training can still read its lists: one that can't would take the whole Training tab down.
        self.assertTrue(all(train.lists(*pair.split("-", 1)) for pair in train.WORKS))


class Folder(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name) / "trained"
        for module in (train, trained):
            p = patch.object(module, "HOME", self.home)
            p.start()
            self.addCleanup(p.stop)
        self.addCleanup(self.tmp.cleanup)
        self.addCleanup(trained._kept.clear)
        self.server = SimpleNamespace(lock=__import__("threading").Lock(), catalog=dict(brains=dict(BRAINS)), catalog_tag="",
                                      batches=SimpleNamespace(load=self.batch), store=None)
        self.runs = [passed(s) for s in (-61, -31, 1, 31, 61)]

    def batch(self, name):
        if name != "b1":
            raise FileNotFoundError(name)
        return dict(id="b1", kind="many", config=self.runs[0]["config"], runs=self.runs)


class Refusals(Folder):
    """What can't be trained is refused in words before anything starts."""

    def refused(self, words):
        with patch.object(train, "launch") as started:
            with self.assertRaisesRegex(ValueError, words):
                train.start(dict(batch="b1"), self.server)
        started.assert_not_called()

    def test_a_batch_that_is_still_going(self):
        self.batch = lambda name: dict(id="b1", kind="many", state="running", config=self.runs[0]["config"], runs=self.runs)
        self.server.batches.load = self.batch
        self.refused("still going")

    def test_the_same_run_picked_four_times_is_one_run(self):
        self.server.store = SimpleNamespace(load=lambda name: dict(self.runs[0], id=name))
        with patch.object(train, "launch") as started:
            with self.assertRaisesRegex(ValueError, "There is 1 here"):
                train.start(dict(runs=["a", "a", "a", "a"]), self.server)
            with self.assertRaisesRegex(ValueError, "There is 1 here"):      # four saved runs of one and the same start
                train.start(dict(runs=["a", "b", "c", "d"]), self.server)
        started.assert_not_called()

    def test_too_few_passed_runs(self):
        self.runs = self.runs[:3] + [dict(self.runs[3], passed=False)]
        self.refused("at least 4 runs that passed")

    def test_two_jobs(self):
        self.runs[1] = passed(0, task="stack")
        self.refused("one job, one robot and one brain")

    def test_a_job_the_network_was_tried_on_and_failed(self):
        self.runs = [passed(s, task="cap") for s in (-20, -10, 0, 10)]
        self.refused("passed 0 of 20 new starts where the script passed 20")

    def test_a_job_a_recording_can_t_carry(self):
        self.assertIn("needs a wrist tilt", train.why_not("pour-panda"))
        self.assertIn("hasn't been tried", train.why_not("stack-ur5e"))

    def test_a_job_that_falls_in_one_training_is_not_offered(self):
        row = train.SURVEY["stack-panda"]
        fell = dict(row, more=[dict(holds=True, seed=4973), dict(holds=False, seed=4974)])
        self.assertEqual(train.trainings(fell), (3, 4))
        with patch.dict(train.SURVEY, {"stack-panda": fell}):
            self.assertIn("worked 3 of 4 times", train.why_not("stack-panda"))
        self.assertEqual(train.trainings(dict(row, more=None)), (2, 2))
        ur5e = train.SURVEY["tray-ur5e"]
        self.assertEqual(train.trainings(ur5e), (2, 2))
        self.assertEqual(train.trainings(dict(ur5e, second=dict(network=20, script=20, works=True))), (1, 1))        # the same starts counted again are no second training
        for pair in train.WORKS:
            self.assertTrue(all(m["holds"] for m in train.SURVEY[pair].get("more") or []), pair)

    def test_what_never_moves_is_said_and_matches_the_tasks(self):
        from .run import TASKS
        targets = dict(stack="base", peg="hole", pour="bowl", battery="holder", clamp="board", cups="blue", key="lock", mug="rack", plug="socket", push="mark")
        self.assertEqual({t: TASKS[t].MOVES for t in train.TAKES_FROM_ONE_SPOT}, targets)       # the shift moves the target there; if a task changes, so must the sentence
        self.assertEqual((TASKS["sort"].MOVES, TASKS["table"].MOVES, TASKS["tray"].MOVES), ("block1", "mug", "block"))
        self.assertIn("The thing it takes always lies in the same spot", train.still("stack"))
        self.assertIn("The thing it pushes always", train.still("push"))
        self.assertIn("The place it goes to always stays the same", train.still("tray"))
        self.assertEqual(train.still("button"), "")
        # Runs with the thing moved as well: then it did not always lie in the same spot, and the page mustn't say so.
        self.assertEqual(train.still("key", [dict(settings=dict(shift=5, taken=0))] * 3), train.still("key"))
        self.assertIn("In 1 of the 3 runs it learned from, the thing it takes lay somewhere else too.", train.still("key", [dict(settings=dict(taken=t)) for t in (0, 0, 30)]))
        self.assertEqual({t: TASKS[t].MOVES for t in train.GOES_TO_ONE_SPOT}, dict(tray="block", lid="lid", rack="plate", cap="cap", wipe="sponge"))
        self.assertEqual([train.moved(t) for t in ("stack", "tray", "table", "drawer")], ["Only the target", "Only what it takes", "Only the mug", "The whole thing"])
        self.assertFalse(set(train.GOES_TO_ONE_SPOT) & set(train.TAKES_FROM_ONE_SPOT))
        rows = {r["pair"]: r for r in train.offered()}
        self.assertEqual(sorted(p for p in train.WORKS if rows[p]["still"]), [f"{t}-panda" for t in ("clamp", "cups", "key", "mug", "peg", "plug", "push", "stack")])

    def test_a_start_of_the_list_can_be_run_again(self):
        case = train.lists("tray", "panda")[1]["cases"]
        labels = [c[0] for c in case]
        t = dict(id=NAME, key=KEY, task="tray", body="panda", teacher_key="watch", tests=[dict(list="hard", cases=labels, rows=[dict(who="new", results=[0, 2]), dict(who="teacher", results=[1])])])
        with patch.object(train, "one", lambda name: t):
            first, second = train.start_of(NAME, "hard", 0), train.start_of(NAME, "hard", 1)
            self.assertEqual((first["label"], first["own"]), (labels[0], case[0][2]))
            self.assertEqual([r["config"] for r in first["runs"]], [dict(case[0][1], brain=KEY), dict(case[0][1], brain="watch")])
            self.assertEqual([[r["passed"] for r in s["runs"]] for s in (first, second)], [[False, True], [True, None]])      # the second one of the script isn't counted yet
            for key, number in (("hard", len(labels)), ("other", 0)):
                with self.assertRaises(FileNotFoundError):
                    train.start_of(NAME, key, number)
            t["tests"][0]["cases"] = ["something else", *labels[1:]]
            with self.assertRaisesRegex(ValueError, "has changed since the count"):
                train.start_of(NAME, "hard", 0)
            with patch.object(train, "menu"):
                code, said = train.answer(f"/api/trainings/{NAME}/hard/0", None)
            self.assertEqual((code, list(said)), (409, ["error"]))      # a sentence for the page, not a crash

    def test_a_brain_that_can_t_be_done_again(self):
        other = next(k for k in BRAINS if k not in EVERY)
        self.runs = [dict(r, config=dict(r["config"], brain=other)) for r in self.runs]
        self.refused("nothing to copy")

    def test_a_test_start_is_not_learned_from(self):
        usual = train.lists("tray", "panda")[0]
        self.runs.append(dict(config=dict(usual["cases"][0][1], brain="watch"), passed=True))
        with patch.object(train, "launch") as started:
            started.return_value.pid, started.return_value.poll.return_value = 1, None
            t = train.start(dict(batch="b1"), self.server)
        self.addCleanup(train._started.clear)
        self.assertEqual((t["count"], t["same_as_test"], t["state"], t["name"]), (5, 1, "waiting", "Panda tray, from 5 runs"))
        self.assertEqual(train.fresh("Panda tray, from 5 runs"), "Panda tray, from 5 runs 2")
        self.assertEqual(t["runs"], [r["config"] for r in self.runs[:5]])        # the runs themselves are kept with the brain
        self.assertNotIn("/", t["id"])


class Places(unittest.TestCase):
    """A training takes a place on the shared computer for one part at a time and says so while it waits."""

    def test_held(self):
        from contextlib import contextmanager
        from . import share
        said, order = [], []
        say = SimpleNamespace(say=lambda **k: said.append(k))

        @contextmanager
        def turn():
            order.append("in")
            yield
            order.append("out")
        with patch.object(share, "SLOTS", "slot.py"), patch.object(share, "turn", turn):
            for part in ("record", "row"):
                with train.held(say):
                    order.append(part)
        self.assertEqual(order, ["in", "record", "out", "in", "row", "out"])        # given back between the parts
        self.assertEqual(said, [dict(resting=True), dict(resting=False)] * 2)
        with patch.object(share, "SLOTS", None):
            with train.held(say):
                pass
        self.assertEqual(len(said), 4)

    def test_from_the_page_it_goes_on_without_a_place_and_only_one_does(self):
        from contextlib import contextmanager
        from . import share
        free, given, tight = [False], [], [False]

        @contextmanager
        def turn():
            while not free[0]:
                time.sleep(0.01)
            given.append("in")
            try:
                yield
            finally:
                given.append("out")
        say, lock = SimpleNamespace(say=lambda **k: None), Path(tempfile.mkdtemp()) / "pass"
        self.addCleanup(lambda: setattr(train, "_pass", None))
        fake = SimpleNamespace(_tight=lambda: tight[0])
        with patch.object(share, "SLOTS", "slot.py"), patch.object(share, "turn", turn), patch.object(share, "tight", lambda: False), patch.object(share, "_sharing", lambda: fake), \
                patch.object(train, "PASS", lock), patch.object(train.os, "setpriority") as low, patch.dict(os.environ, ENGINE_PATIENCE="0.1"):
            with train.held(say):
                self.assertEqual((given, low.call_count), ([], 1))       # no place, lowest priority
            self.assertIsNotNone(train._pass)        # kept between the parts, so that no other one starts in the gap
            # Another training finds the pass taken: it waits until there is a place.
            mine, train._pass = train._pass, None
            began = time.time()
            threading.Timer(0.5, lambda: free.__setitem__(0, True)).start()
            with train.held(say):
                self.assertGreater(time.time() - began, 0.45)
                self.assertEqual(given, ["in"])
            self.assertEqual(given, ["in", "out"])
            # The first one gets a place later: it gives the pass back.
            train._pass = mine
            with train.held(say):
                self.assertIsNone(train._pass)
            self.assertTrue(mine.closed)
            # While memory is short nobody goes without.
            free[0], tight[0], began = False, True, time.time()
            threading.Timer(0.5, lambda: free.__setitem__(0, True)).start()
            with train.held(say):
                self.assertGreater(time.time() - began, 0.45)
                self.assertIsNone(train._pass)
            # One that nobody started from the page has no patience to lose: it waits like everything else.
            free[0], began = False, time.time()
            tight[0] = False
            os.environ.pop("ENGINE_PATIENCE")
            threading.Timer(0.5, lambda: free.__setitem__(0, True)).start()
            with train.held(say):
                self.assertGreater(time.time() - began, 0.45)

    def test_only_the_page_makes_a_training_impatient(self):
        with patch.object(train.subprocess, "Popen") as started:
            train.launch(Path(tempfile.mkdtemp()))
        self.assertEqual(started.call_args.kwargs["env"]["ENGINE_PATIENCE"], "60")
        self.assertNotIn("ENGINE_PATIENCE", os.environ)

    def test_a_training_asks_for_a_short_place_and_never_keeps_it_long(self):
        from contextlib import contextmanager
        from . import share
        clock, asked, kept = [0.0], [], []

        @contextmanager
        def turn():
            asked.append(os.environ.get("SLOT_SHORT"))
            began = clock[0]
            try:
                yield
            finally:
                kept.append(clock[0] - began)
        say = SimpleNamespace(say=lambda **k: None)
        with patch.dict(os.environ), patch.object(share, "SLOTS", "slot.py"), patch.object(share, "turn", turn), patch.object(train.time, "time", lambda: clock[0]):
            os.environ.pop("SLOT_SHORT", None)
            with train.held(say) as breathe:
                for _ in range(100):        # the longest list with the slowest run seen: 25 minutes in one piece
                    clock[0] += 15
                    breathe()
            self.assertEqual((sum(kept), set(asked)), (1500, {"1"}))
            self.assertLess(max(kept), 600)
            self.assertEqual(len(asked), len(kept))      # every place was given back
            # Stopped while it waits to get a place again: it ends, and holds none.
            before = len(kept)
            with self.assertRaises(train.Stopped), train.held(say) as breathe:
                clock[0] += train.TURN + 1
                with patch.object(share, "turn", side_effect=train.Stopped):
                    breathe()
            self.assertEqual(len(kept), before + 1)


class Life(Folder):
    """A training whose process is gone says so; one that is stopped while it waits says that."""

    def waiting(self, pid):
        folder = self.home / NAME
        folder.mkdir(parents=True)
        train.write(folder / "about.json", dict(id=NAME, key=KEY, runs=[], name="Tray, 5 runs", task="tray", body="panda"))
        train.write(folder / "state.json", dict(state="waiting"))
        train.write(folder / "pid", pid)

    def test_gone_without_a_word(self):
        self.waiting(None)
        t = train.one(NAME)
        self.assertEqual(t["state"], "broken")
        self.assertIn("its process is gone", t["why"])
        self.assertEqual(train.one(NAME)["state"], "broken")

    def test_stopped_while_waiting(self):
        self.waiting(None)
        train._started[NAME] = SimpleNamespace(poll=lambda: None)
        self.addCleanup(train._started.clear)
        with patch.object(train.os, "killpg"), patch.object(train.time, "sleep", side_effect=lambda s: train._started.update({NAME: SimpleNamespace(poll=lambda: 0)})):
            t = train.stop(NAME)
        self.assertEqual((t["state"], t["why"]), ("stopped", "Stopped before it was done. Nothing of it is used."))

    def test_a_request_that_is_not_an_object(self):
        with self.assertRaisesRegex(ValueError, "a batch or a list of runs"):
            train.request("/api/train", ["b1"], self.server)

    def test_names_that_are_not_trainings(self):
        for name in ("../x", "deleted", "lists", ""):
            with self.assertRaises(FileNotFoundError):
                train.one(name)
            self.assertEqual(train.request("/api/trainings/delete", dict(id=name), self.server)[0], 404)


class Whole(Folder):
    """A training from start to finish in the simulator, with the lists cut short."""

    def test_trains_a_brain_that_runs_and_refuses_other_jobs(self):
        starts = TRAIN[:6]
        folder = self.home / NAME
        folder.mkdir(parents=True)
        about = dict(id=NAME, key=KEY, at=0, name="Tray, 6 runs", task="tray", job="Put the block in the tray", body="panda", robot="Franka Panda",
                     teacher="Script, live tracking", teacher_key="watch", source=dict(batch="b1"), own=None, runs=[clean(config("watch", s)) for s in starts],
                     half=3, same_as_test=0, made_with=dict(jig="test", mujoco="3"), steps=train.STEPS)
        train.write(folder / "about.json", about)
        train.write(folder / "state.json", dict(state="waiting"))
        short = [dict(t, cases=t["cases"][:2]) for t in train.lists("tray", "panda")]
        with patch.object(train, "lists", lambda task, body: short), patch.object(train, "kept", lambda *a: None), patch.object(train.signal, "signal"):
            train.main(folder)
        t = train.one(NAME)
        self.assertEqual((t["state"], t["ready"], t["learned"], t["changed"]), ("done", True, 6, []))
        self.assertEqual([[r["who"] for r in x["rows"]] for x in t["tests"]], [["new", "draw", "half", "teacher", "blind"]] * 2)
        self.assertTrue(all(r["done"] == 2 and len(r["results"]) == 2 for x in t["tests"] for r in x["rows"]))
        self.assertEqual((t["tests"][0]["outside"]["cases"], t["tests"][0]["outside"]["keys"]), (2, ["shift"]))       # six starts close together: the test starts lie further out
        self.assertEqual(t["tests"][1]["outside"]["cases"], 2)
        self.assertGreater(t["curve"][0][1], 50)        # millimetres from the script's aim before it has learned anything
        self.assertLess(t["curve"][-1][1], 5)

        # The same weights as engine.learn.fit gives from the same recordings.
        examples = [pairs(episode(c)) for c in about["runs"]]
        old_fit(examples, folder / "old")
        with np.load(folder / "old" / "learned6.npz") as old, np.load(folder / f"{KEY}.npz") as new:
            self.assertEqual(sorted(old), sorted(new))
            for k in old:
                np.testing.assert_array_equal(old[k], new[k])

        # Made again from its record alone, the weights are the same.
        self.assertTrue(train.again(folder))

        # It is found by its key without being in the lists other tools walk through, and the menu gets it.
        self.assertIn(KEY, BRAINS)
        self.assertNotIn(KEY, list(BRAINS))
        self.assertEqual((KINDS[KEY].JOBS, BRAINS[KEY]["group"], BRAINS[KEY]["card"]["recordings"]), (("tray",), "Small network", 6))
        self.assertIn("Passed 2 of 2 on the test list", BRAINS[KEY]["about"])
        self.assertEqual(BRAINS[f"{KEY}-half"]["card"]["recordings"], 3)
        self.assertEqual((t["halved"], t["tests"][0]["rows"][2]["name"]), ("second", "Trained on every second one of these runs (3)"))
        self.assertIn("luck", t["tests"][0])
        with np.load(folder / f"{KEY}.npz") as one, np.load(folder / f"{KEY}-draw.npz") as two:
            self.assertFalse(np.array_equal(one["w0"], two["w0"]))      # another draw is another network
        self.assertEqual((BRAINS[f"{KEY}-draw"]["card"]["recordings"], BRAINS[f"{KEY}-draw"]["name"]), (6, t["name"] + ", another draw"))
        # A record from before the half was every second run keeps its own words and its own choice of runs.
        old = dict(train.read(folder / "state.json"))
        old.pop("halved")
        train.write(folder / "state.json", dict(old, half=2))
        self.assertEqual(trained.find(f"{KEY}-half").CARD["recordings"], 2)
        train.write(folder / "state.json", dict(old, halved="second"))
        self.assertEqual(trained.listed(), [KEY])
        # Trained when the job had other things, or before that was written down for a job that has real ones now: kept, and offered for nothing.
        train.write(folder / "about.json", dict(about, products=["something_else"]))
        self.assertEqual((trained.listed(), trained.find(KEY).JOBS, trained.find(KEY).JOB_NAME), ([], (), "Put the block in the tray"))
        changed = run(dict(body="panda", brain=KEY, task="tray"), record=False)       # from its training's page it can still be asked to
        self.assertIn("This job has changed since this brain was trained.", changed["why"])
        train.write(folder / "about.json", about)
        train.menu(self.server)
        self.assertIn(KEY, self.server.catalog["brains"])
        self.assertNotIn(f"{KEY}-half", self.server.catalog["brains"])
        from .run import catalog
        self.assertEqual({k: v for k, v in self.server.catalog["brains"].items() if k != KEY}, catalog()["brains"])        # the other brains exactly as the engine lists them
        self.assertEqual((self.server.catalog["brains"][KEY]["positions"], self.server.catalog["brains"][KEY]["cameras"]), (True, []))
        json.dumps(self.server.catalog)

        # It does its job, and says in words that it doesn't know another one.
        self.assertTrue(run(dict(body="panda", brain=KEY, task="tray", settings=dict(shift=12.5)), record=False)["passed"])
        other = run(dict(body="panda", brain=KEY, task="stack"), record=False)
        self.assertFalse(other["passed"])
        self.assertIn("only learned one job: put the block in the tray", other["why"])

        # A second round: the same runs plus the script at the practice starts the first brain fails, with the first round as a row.
        from . import train_again
        far = [("far", {k: v for k, v in clean(config("watch", 77.3)).items() if k != "brain"}, None), ("near", {k: v for k, v in clean(config("watch", starts[0] + 0.3)).items() if k != "brain"}, None)]
        found = dict(runs=[dict(far[0][1], brain="watch")], tried=2, failed=1, shown=1, rows=[])
        with patch.object(train_again, "practice", lambda task, body: [dict(key="usual", cases=far)]), patch.object(train, "launch") as started:
            started.return_value.pid, started.return_value.poll.return_value = 1, None
            self.assertTrue(train.one(NAME)["can_round"])
            second = train.another(NAME, self.server)
        self.addCleanup(train._started.clear)
        self.assertEqual((second["name"], second["round"], second["before"], second["count"], second["source"]), ("Tidy tray?, round 2".replace("Tidy tray?", t["name"]), 2, NAME, 6, dict(round=NAME, title=t["name"])))
        with patch.object(train, "lists", lambda task, body: short), patch.object(train, "kept", lambda *a: None), patch.object(train.signal, "signal"), patch.object(train, "stamp", lambda: "abc1234"), \
                patch.object(train_again, "practice", lambda task, body: [dict(key="usual", cases=far)]), patch.object(train_again, "more", lambda folder, progress=None: [progress(), progress(), found][-1]):
            train.main(self.home / second["id"])
        two = train.one(second["id"])
        self.assertFalse(two["tests"][0]["rows"][1].get("kept"))        # the first round's record has no stamp of its code, so its row is counted again
        self.assertEqual((two["state"], two["count"], two["added"], two["practice"], two["learned"]), ("done", 7, 1, dict(tried=2, failed=1, shown=1), 7))
        self.assertEqual([r["who"] for r in two["tests"][0]["rows"]], ["new", "before", "draw", "half", "teacher", "blind"])
        self.assertEqual(two["tests"][0]["rows"][1]["name"], f"Round 1: {t['name']}")
        self.assertEqual(two["tests"][0]["rows"][1]["results"], t["tests"][0]["rows"][0]["results"])       # the first round's own row, taken over or counted again
        self.assertEqual(set(two["versus"]), {"gains", "losses", "of", "better"})
        self.assertEqual(two["versus"]["of"], 4)
        self.assertEqual(two["runs"][-1]["settings"]["shift"], 77.3)        # what was added is in the record
        train.move(second["id"])

        # A training that was stopped before its brain had a score leaves no brain behind, even with its weights on disk.
        was = train.read(folder / "state.json")
        train.write(folder / "state.json", dict(was, state="stopped", ready=False))
        self.assertNotIn(KEY, BRAINS)
        with self.assertRaisesRegex(ValueError, "unknown brain"):
            run(dict(body="panda", brain=KEY, task="tray"), record=False)
        train.write(folder / "state.json", was)
        self.assertIn(KEY, BRAINS)

        # Deleted, it leaves the menu; brought back, it is there again.
        self.assertEqual(train.request("/api/trainings/delete", dict(id=NAME), self.server), (200, [NAME]))
        self.assertNotIn(KEY, self.server.catalog["brains"])
        self.assertNotIn(KEY, BRAINS)
        train.request("/api/trainings/restore", dict(id=NAME), self.server)
        self.assertIn(KEY, self.server.catalog["brains"])
        self.assertEqual(train.request("/api/trainings/name", dict(id=NAME, name=" Tidy tray "), self.server)[1]["name"], "Tidy tray")
        time.sleep(0.01)
        self.assertEqual(BRAINS[KEY]["name"], "Tidy tray")


from .needs import needs  # noqa: E402

setUpModule = needs("torch", robots=True)




if __name__ == "__main__":
    unittest.main()
