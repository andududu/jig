"""Press everything the page can ask its server for, once, on a server of its own with an empty runs folder."""
import gzip
import json
import tempfile
import threading
import time
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from . import server
from .batches import alike, rough

JOB = dict(body="panda", brain="routine", task="tray", seed=0, settings=dict(shift=0))


class DatasetPackages(unittest.TestCase):
    def test_training_data_needs_the_optional_dataset_packages(self):
        for missing in (None, "lerobot", "datasets", "av"):
            with self.subTest(missing=missing), patch.object(server, "find_spec", side_effect=lambda name: name != missing):
                self.assertEqual(server.can_export(), missing is None)


class Buttons(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.folder = tempfile.TemporaryDirectory()
        cls.patch = patch.object(server, "RUNS", Path(cls.folder.name))
        cls.patch.start()
        cls.server = server.Server(0)
        cls.at = f"127.0.0.1:{cls.server.server_address[1]}"
        threading.Thread(target=cls.server.serve_forever, daemon=True).start()

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        for pool in (cls.server.pool, cls.server.crowd, cls.server.alone, cls.server.checks):
            pool.shutdown(cancel_futures=True)
        cls.patch.stop()
        cls.folder.cleanup()

    def ask(self, path, body=None):
        data = None if body is None else json.dumps(body).encode()
        try:
            with urlopen(Request(f"http://{self.at}{path}", data, {"Origin": f"http://{self.at}"}), timeout=80) as r:
                code, kind, back = r.status, r.headers["Content-Type"], r.read()
        except HTTPError as e:
            code, kind, back = e.code, e.headers["Content-Type"], e.read()
        return code, json.loads(back) if kind == "application/json" else back

    def fine(self, path, body=None):
        code, back = self.ask(path, body)
        self.assertEqual(code, 200, (path, back))
        return back

    def finished(self, id):
        until = time.time() + 60
        while (got := self.fine("/api/batches/" + id))["state"] in ("waiting", "running") and time.time() < until:
            time.sleep(.3)
        self.assertNotEqual(got["state"], "broken", "the server printed why, as \"batch failed\"")
        return got

    def test_export_uses_only_completed_runs_and_the_saved_rules(self):
        rules = dict(done=None, never=[["drops", ">", 0]])
        saved = dict(config=JOB, passed=False, final_positions_mm={"hand": [420, 0, 280]})
        batch = dict(kind="many", config=dict(own=rules), state="stopped", runs=[dict(config=JOB), saved])
        with patch.object(self.server.batches, "load", return_value=batch), patch.object(server, "tight", return_value=False), \
                patch.object(self.server.crowd, "submit") as submit:
            submit.return_value.result.return_value = b"archive"
            self.assertEqual(self.fine("/api/export", dict(batch="saved", runs=[], own=None)), b"archive")
            self.assertEqual(submit.call_args.args[1:3], ([saved], rules))
            batch["state"] = "running"
            self.assertEqual(self.ask("/api/export", dict(batch="saved"))[0], 400)
            submit.assert_called_once()
        self.assertEqual(self.ask("/api/export", dict(batch="missing"))[0], 404)

    def test_recording_counts_are_temporary_and_separate(self):
        key = "f" * 32
        url = "/api/export/" + key
        with self.server.recording(None) as old:
            self.assertIsNone(old)
        with self.assertRaises(ValueError):
            with self.server.recording("bad name"):
                pass
        with self.server.recording(key) as marker:
            self.assertEqual(self.fine(url)["done"], 0)
            marker.write_bytes(b"..")
            self.assertEqual(self.fine(url)["done"], 2)
            self.assertIsNone(self.fine("/api/export/" + "a" * 32)["done"])
            with self.assertRaises(ValueError):
                with self.server.recording(key):
                    pass
        self.assertFalse(marker.exists())
        self.assertIsNone(self.fine(url)["done"])

    def test_reading(self):
        for path in ("/", "/app.js", "/api/catalog", "/api/load", "/api/runs", "/api/batches", "/api/mesh/panda.json", "/api/mesh/panda.bin"):
            self.assertTrue(self.fine(path) is not None, path)
        eligible = self.fine("/api/catalog")["replay_brains"]
        self.assertEqual(eligible, server.EVERY)
        self.assertIn("watch", eligible)
        self.assertNotIn("remote", eligible)
        self.assertNotIn("wristcam", eligible)
        self.assertEqual(self.ask("/api/runs/nothing")[0], 404)

    def test_missing_page(self):
        for path, kind in [("/missing/page", "text/html"), ("/api/runs/nothing", "application/json")]:
            with self.assertRaises(HTTPError) as caught:
                urlopen(Request(f"http://{self.at}{path}", headers={"Accept": "text/html"}), timeout=20)
            with caught.exception as error:
                self.assertEqual(error.code, 404)
                self.assertEqual(error.headers.get_content_type(), kind)
                if kind == "text/html":
                    self.assertIn(b'href="/"', error.read())

    def test_what_has_not_changed_is_not_sent_again(self):
        for path, picture in (("/app.js", False), ("/api/catalog", False), ("/bodies/panda.png", True)):
            get = lambda **h: urlopen(Request(f"http://{self.at}{path}", None, h), timeout=20)
            with get(**{"Accept-Encoding": "gzip"}) as first:
                tag, body = first.headers["ETag"], first.read()
                self.assertTrue(tag and body, path)
                self.assertEqual(first.headers["Content-Encoding"], None if picture else "gzip", path)      # a picture is compressed already
                self.assertEqual("max-age" in first.headers["Cache-Control"], picture, path)                 # code is asked for every time, so a release counts at once
            with self.assertRaises(HTTPError) as again:
                get(**{"If-None-Match": tag})
            self.assertEqual((again.exception.code, again.exception.read()), (304, b""), path)
            self.assertEqual(get(**{"If-None-Match": '"older"'}).status, 200)
        self.assertEqual(urlopen(f"http://{self.at}/bodies/panda.png").headers["Content-Type"], "image/png")

    def test_every_robot_in_the_menu_has_its_shapes_and_its_picture(self):
        """"ur5e_franka" was the first name with an underscore: it went live and the page said its shapes didn't load."""
        for key in self.fine("/api/catalog")["bodies"]:
            for path in (f"/api/mesh/{key}.json", f"/api/mesh/{key}.bin", f"/bodies/{key}.png"):
                with urlopen(f"http://{self.at}{path}", timeout=60) as got:
                    self.assertGreater(len(got.read()), 100, path)

    def test_one_run(self):
        self.assertIn("problems", self.fine("/api/check", JOB))
        self.fine("/api/scene", JOB)
        r = self.fine("/api/run", dict(JOB, brain="watch", settings=dict(shift=0, knock=20)))
        self.assertTrue(r["passed"], r["why"])
        brief = self.fine(f"/api/runs/{r['id']}?summary=1")
        self.assertEqual(brief["made_with"], r["made_with"])
        self.assertNotIn("rows", brief)
        self.assertEqual(self.fine(f"/api/runs/{r['id']}.json")["id"], r["id"])
        self.assertIn(b"t", self.fine(f"/api/runs/{r['id']}.csv").splitlines()[0])
        self.fine("/api/runs/delete", dict(ids=[r["id"]]))
        self.fine("/api/runs/restore", dict(ids=[r["id"]]))
        row = next(x for x in self.fine("/api/runs") if x["id"] == r["id"])
        self.assertEqual((row["pressed"], row["knocked"]), (r["pressed"], 0.6))       # what stands beside the verdict is in the list too
        text = self.fine("/api/job/write", JOB)
        self.fine("/api/job/read", dict(text=text.get("text", "")))

    def test_a_count_that_turns_round_in_drake_says_why(self):
        """The form said "in Drake 0 of 20" and nothing on why: the reason never left the server (1 January 2027)."""
        for task in ("sequence", "button"):
            said = self.fine("/api/check", dict(body="aloha", brain="watch", task=task, seed=0, settings={}))
            self.assertRegex(said["note"], r"; in Drake 0 of 20\.")
            self.assertRegex(said["note_why"], r"^It hangs on MuJoCo: .+ in MuJoCo as in Drake\.$")
        self.assertNotIn("hangs", self.fine("/api/check", dict(body="panda", brain="watch", task="button", seed=0, settings={}))["note_why"])

    def test_variations_and_the_same_again_with_another_brain(self):
        first = self.fine("/api/batch", dict(JOB, count=2, settings=dict(shift=0, knock=20)))["id"]
        got = self.finished(first)
        self.assertEqual(got["state"], "done")
        self.assertTrue(all("pressed" in r and r["knocked"] == 0.6 for r in got["runs"]))
        for r in got["runs"]:
            self.assertEqual(set(r["final_positions_mm"]), {"hand", "block", "tray"})
        said = next(b for b in self.fine("/api/batches") if b["id"] == first)
        self.assertEqual(said["clean"] + sum(said["rough"].values()), said["passed"])      # each run that wasn't clean has one reason
        again = self.fine("/api/batch", dict(JOB, brain="watch", like=first))["id"]
        got = self.finished(again)
        self.assertEqual((got["state"], len(got["runs"]), sum(r["passed"] for r in got["runs"])), ("done", 2, 2))
        starts = lambda b: [(r["config"]["seed"], r["config"]["settings"]) for r in b["runs"]]
        other = self.finished(self.fine("/api/batch", dict(JOB, body="ur5e", brain="watch", like=first))["id"])
        self.assertEqual({r["config"]["body"] for r in other["runs"]}, {"ur5e"})
        self.assertEqual(starts(other), starts(got))      # another robot on the same starts
        self.assertFalse(any("force" in r["config"] for r in other["runs"]))      # and with its own hand's usual grip
        two = self.fine("/api/batch", dict(body="aloha", brain="watch", task="handover", settings={}, count=2))["id"]
        self.finished(two)
        n = len(self.fine("/api/batches"))
        code, said = self.ask("/api/batch", dict(body="ur5e", brain="watch", task="handover", like=two))
        self.assertEqual((code, said["error"]), (400, "The UR5e has one arm, this job needs two."))
        self.assertEqual(len(self.fine("/api/batches")), n)      # and nothing was started

    def test_a_batch_can_be_deleted_and_brought_back(self):
        listed = lambda: [b["id"] for b in self.fine("/api/batches")]
        id = self.fine("/api/batch", dict(JOB, count=12, settings=dict(shift=0, knock=20)))["id"]
        code, said = self.ask("/api/batches/delete", dict(ids=[id]))
        self.assertEqual(code, 400, said)           # still going: it would write itself down again at the end
        self.fine("/api/batches/stop", dict(id=id))
        self.finished(id)
        for _ in range(50):         # it counts as done a moment before it is written down
            if self.ask("/api/batches/delete", dict(ids=[id]))[0] == 200:
                break
            time.sleep(0.1)
        self.assertNotIn(id, listed())
        self.assertEqual(self.ask(f"/api/batches/{id}")[0], 404)
        self.assertEqual(self.fine("/api/batches/restore", dict(ids=[id, id, "../runs/index", 7])), [id])
        self.assertIn(id, listed())
        self.assertEqual(self.fine("/api/batches/restore", dict(ids=[id])), [])

    def test_compare_all_arms_and_brains(self):
        for job in (JOB, dict(JOB, task="carry", body="aloha")):      # one hand, and a task some robots lack the hands for
            id = self.fine("/api/batch", dict(job, compare=True))["id"]
            self.fine("/api/batches/stop", dict(id=id))
            got = self.finished(id)
            self.assertEqual(got["kind"], "compare")
            self.assertIn(got["state"], ("stopped", "done"))       # done, if every run had ended before the stop arrived
            self.assertFalse(any("error" in r for r in got["runs"]), got["runs"][:2])

    def test_what_the_list_says_about_a_batch(self):
        run = lambda **k: dict(dict(passed=True, tries=1, drops=0, slid=1.0, checks=[dict(got=5.0)]), **k)
        self.assertEqual(rough([run(), run(drops=1, tries=2), run(tries=2, slid=9), run(slid=9), run(passed=False, slid=9)]), dict(drops=1, tries=1, slid=1))
        self.assertTrue(alike([run(), run(slid=1.2, checks=[dict(got=5.2)])]))
        for other in (run(slid=1.3), run(tries=2), run(passed=False), run(checks=[dict(got=5.3)]), dict(error="broke")):
            self.assertFalse(alike([run(), other]), other)
        self.assertFalse(alike([run()]))       # one run is like nothing yet

    def test_a_question_without_sense_is_refused_in_words(self):
        code, back = self.ask("/api/run", dict(JOB, settings=dict(friction=.1)))
        self.assertEqual(code, 400)
        self.assertIn("grip", back["error"])

    def test_too_heavy_for_the_real_arm_stands_beside_the_margins(self):
        heavy = self.fine("/api/check", dict(body="panda", brain="watch", task="tray", seed=0, settings=dict(mass=2500, grip=1.4)))
        self.assertEqual(([p["kind"] for p in heavy["problems"]], [r["what"] for r in heavy["room"]]), (["payload"], ["grip", "aim"]))
        small = self.fine("/api/check", dict(body="so101", brain="watch", task="stack", seed=0, settings=dict(mass=998)))
        self.assertEqual(([p["kind"] for p in small["problems"]], small["known"], small["note"]), (["payload"], False, "Not checked: these settings. No grip check for this robot yet."))

    def test_the_check_also_says_how_much_room_a_job_has(self):
        """A quiet line above Run: how far off the hand may land and how much grip is needed, also when nothing is wrong."""
        fine = self.fine("/api/check", dict(body="ur5e", brain="glance", task="tray", seed=0, settings=dict(shift=0, blur=3)))
        self.assertEqual((fine["problems"], [r["what"] for r in fine["room"]]), ([], ["grip", "aim"]))
        self.assertEqual(fine["room"][1]["line"], "To pick up the block, the hand may land up to 22 mm off. Here it is about 3 mm off.")      # the whole error asked for, not the larger of its two ways
        over = self.fine("/api/check", dict(body="ur5e", brain="glance", task="tray", seed=0, settings=dict(shift=0, blur=30)))
        self.assertEqual((len(over["problems"]), over["room"]), (1, []))        # where something is said already, no second line
        self.assertEqual(self.fine("/api/check", dict(body="so100", brain="watch", task="tray", seed=0, settings=dict(shift=0)))["room"], [])

    def test_an_answer_that_is_not_shown_leaves_a_note(self):
        """30 December 2026: 36 of 2,317 known setups had an answer of the check's that the page doesn't show, and it said "No check yet for this task on this arm"."""
        from .run import BODIES
        note = lambda body, task, **s: (lambda r: (r["problems"], r["known"], r["note"]))(self.fine("/api/check", dict(body=body, brain="watch", task=task, seed=0, settings=s)))
        self.assertEqual(note("so100", "plug"), ([], False, "Past runs in MuJoCo 4.2.0 · 6 of 20 passed with the usual settings."))       # was "failed this job in one run"

class Share(unittest.TestCase):
    def test_a_copy_keeps_to_the_workers_it_was_given(self):
        """A second copy of the page ran six runs of a batch at once with ENGINE_WORKERS=1 (30 December). The live page sets none."""
        import os

        class Pool:
            def __init__(self, most, *more):
                self.most = most

            def submit(self, *what):
                pass

            def shutdown(self, **how):
                pass

        sizes = {}
        for workers in ("1", "3", ""):
            with tempfile.TemporaryDirectory() as folder, patch.object(server, "RUNS", Path(folder)), patch.object(server, "ProcessPoolExecutor", Pool), \
                    patch.dict(os.environ, ENGINE_WORKERS=workers):
                s = server.Server(0)
                sizes[workers] = [s.pool.most, s.crowd.most, s.alone.most, s.checks.most, s.places]
                s.server_close()
        self.assertEqual(sizes["1"], [1, 1, 1, 1, 1])
        self.assertEqual(sizes["3"], [2, 3, 1, 2, 3])
        self.assertEqual(sizes[""], [2, 6, 1, 2, 6])       # as the live page runs


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)
