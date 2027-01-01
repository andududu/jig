"""Private importer checks, using synthetic data only. No ports or shared runs."""
import io
import os
import subprocess
import sys
from types import SimpleNamespace
import json
from pathlib import Path
import stat
import tempfile
import unittest
from unittest.mock import Mock, patch
import zipfile

from . import robots, robot_files


class RobotFiles(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)
        env = patch.dict("os.environ", ENGINE_ROBOTS=tmp.name)
        env.start()
        self.addCleanup(env.stop)

    def archive(self, name, raw, mode=stat.S_IFREG):
        data = io.BytesIO()
        with zipfile.ZipFile(data, "w") as z:
            info = zipfile.ZipInfo(name)
            info.external_attr = mode << 16
            z.writestr(info, raw)
        return data.getvalue()

    def test_broken(self):
        with self.assertRaises(zipfile.BadZipFile):
            robot_files.package(b"broken zip")
        with self.assertRaises(robot_files.ET.ParseError):
            robot_files.prepare(self.folder, {"arm.xml": b"<mujoco>"}, "arm.xml")
        with self.assertRaisesRegex(ValueError, "URDF"):
            robot_files.package(self.archive("arm.urdf", "<robot/>"))

    def test_size_guard_before_read(self):
        sizes = json.dumps([["x.xml", robot_files.LIMIT + 1]]).encode()
        with self.assertRaisesRegex(ValueError, "80 MB"):
            robot_files.package(b"JIG1" + len(sizes).to_bytes(4, "big") + sizes)
        with patch.object(robot_files, "LIMIT", 500):
            buf = io.BytesIO()
            with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as z:
                z.writestr("arm.xml", b"x" * 5000)
            with self.assertRaisesRegex(ValueError, "80 MB"):
                robot_files.package(buf.getvalue())

    def test_paths_and_links(self):
        for name in ("../arm.xml", "/arm.xml", "a/../../arm.xml", "c:\\arm.xml"):
            with self.subTest(name=name), self.assertRaisesRegex(ValueError, "outside"):
                robot_files.package(self.archive(name, b"<mujoco/>"))
        with self.assertRaisesRegex(ValueError, "links"):
            robot_files.package(self.archive("arm.xml", b"target", stat.S_IFLNK))
        for xml in ('<include file="../arm.xml"/>', '<asset><mesh file="/shape.obj"/></asset>',
                    '<compiler meshdir="../shared"/>', '<asset><mesh file="https://example.org/x.obj"/></asset>',
                    '<extension><plugin plugin="anything"/></extension>', '<worldbody><freejoint/></worldbody>',
                    '<tendon><spatial/></tendon>'):
            with self.subTest(xml=xml), self.assertRaises(ValueError):
                robot_files.prepare(self.folder, {"arm.xml": f"<mujoco>{xml}</mujoco>".encode()}, "arm.xml")
        self.assertFalse((self.folder / "arm.xml").exists())

    def test_bundled_files(self):
        files = {"arm.xml": b'<mujoco><include file="parts.xml"/></mujoco>',
                 "parts.xml": b'<mujocoinclude><asset><mesh file="finger.obj"/></asset></mujocoinclude>',
                 "finger.obj": b"mtllib something.mtl\nv 0 1 2\nf 1 2 3\n", "LICENSE": b"own"}
        robot_files.prepare(self.folder, files, "arm.xml")
        self.assertEqual((self.folder / "part0.obj").read_bytes(), b"v 0 1 2\nf 1 2 3")
        self.assertEqual((self.folder / "licence0.txt").read_bytes(), b"own")
        self.assertNotIn("include", (self.folder / "arm.xml").read_text())

    def test_saving_requires_the_reviewed_trial(self):
        key = "labarm_" + "a" * 32
        folder = self.folder / key
        folder.mkdir()
        ask = dict(key=key, confirmed=True, watched=True, ticket="new")
        with self.assertRaisesRegex(ValueError, "pickup"):
            robots.request("save", ask)
        robots.write(folder / "trial.json", dict(name="Example", settings={}, ticket="new"))
        for alter in (dict(confirmed=False), dict(watched=False), dict(ticket="old")):
            with self.assertRaises(ValueError):
                robots.request("save", ask | alter)
        self.assertFalse((folder / "saved.json").exists())
        self.assertEqual(robots.request("save", ask), dict(key=key))
        with self.assertRaises(ValueError):
            robots.request("discard", dict(key=key))
        robots.request("delete", dict(key=key))
        self.assertTrue((folder / "removed.json").is_file())

    def test_overload(self):
        data = dict(gap=70, minimum=0)
        settings = dict(payload=dict(value=1))
        for mass, n in [(999, 0), (1000, 0), (1001, 1)]:
            check = robots.check(data, settings, dict(settings=dict(mass=mass)))
            self.assertEqual(len(check["problems"]), n)
            self.assertFalse(check["known"])

    def test_timeout(self):
        with patch.object(robots, "sandbox", return_value=["worker"]), patch("subprocess.run", side_effect=subprocess.TimeoutExpired("worker", 1)) as run:
            with self.assertRaisesRegex(ValueError, "too long"):
                robots.isolated(self.folder, "inspect", {}, timeout=1)
            self.assertEqual(run.call_args.kwargs["timeout"], 1)

    def test_job_text_only_selects_real_body_lines(self):
        key = "labarm_" + "e" * 32
        self.assertEqual(robots.job_key(dict(text=f"body: {key} # mine")), key)
        self.assertEqual(robots.job_key(dict(body=key)), key)
        self.assertIsNone(robots.job_key(dict(text=f"# body: {key}\nbody: panda")))
        self.assertIsNone(robots.job_key(dict(text=f"body: {key}/arm.xml")))

    def test_menu_uses_the_given_force_and_distinguishes_copies(self):
        settings = dict(force=dict(value=10, basis="guessed"), sharing=dict(value="both", basis="guessed"))
        self.assertEqual(robots.grip(settings)["now"], 5)
        self.assertEqual(robots.grip(settings)["label"], "10 N across both fingers, your guess")
        names = set()
        self.assertEqual(robots.unique("Lab", names), "Lab")
        self.assertEqual(robots.unique("lab", names), "lab (2)")
        self.assertEqual(robots.unique("Lab", names), "Lab (3)")

    def test_suggestion_uses_only_shared_pad_area(self):
        from .robot_model import grip_depth
        left = (None, None, .040, (.082, .104))
        right = (None, None, .038, (.086, .102))
        depth, label = grip_depth(left, right, .106, .040)
        self.assertAlmostEqual(depth, .012)
        self.assertEqual(label, "pads")
        self.assertEqual(grip_depth(left, (*right[:3], None), .106, .040), (.015, "fingers"))

    def test_no_sandbox_no_worker(self):
        with patch.object(robots, "SANDBOX", self.folder / "missing"), patch("subprocess.run") as start:
            with self.assertRaisesRegex(ValueError, "unavailable"):
                robots.isolated(self.folder, "try", {})
            start.assert_not_called()

    @unittest.skipUnless(sys.platform == "darwin", "macOS sandbox")
    def test_worker_can_only_write_in_its_room(self):
        room = self.folder / "robot"
        room.mkdir()
        # Test with disposable markers only, including an isolated stand-in for a private home.
        home = self.folder / "home"
        private = home / "Library"
        private.mkdir(parents=True)
        (private / "marker").write_text("test")
        probe = """
from pathlib import Path
import sys
room = Path(sys.argv[1])
(room / 'marker').write_text('ok')
try:
    (room.parent / 'other').write_text('outside')
except PermissionError:
    pass
else:
    raise AssertionError('write outside room')
try:
    (room.parent / 'home' / 'Library' / 'marker').read_text()
except PermissionError:
    pass
else:
    raise AssertionError('private read')
"""
        with patch.object(Path, "home", return_value=home):
            result = subprocess.run([*robots.sandbox(room), "-c", probe, str(room)], capture_output=True, timeout=10)
        self.assertEqual(result.returncode, 0, result.stderr[-300:])
        self.assertEqual((room / "marker").read_text(), "ok")
        self.assertFalse((self.folder / "other").exists())
        self.assertIn("(deny network*)", robots.PROFILE.read_text())

    def test_page_authority_and_flag(self):
        from . import server
        page = SimpleNamespace(headers={"Host": "jig.test"})
        page.allowed = lambda: server.Page.allowed(page)
        with patch.object(server, "HOSTS", {"jig.test"}):
            self.assertTrue(robots.local(page))
            page.headers["Host"] = "elsewhere.test"
            self.assertFalse(robots.local(page))
            page.headers["Host"] = "localhost:5000"
            self.assertTrue(robots.local(page))
            with patch.dict(os.environ, ENGINE_ROBOTS=""):
                self.assertFalse(robots.local(page))

    def test_robot_names(self):
        self.assertEqual(robots.display_name("  Lab A-2_3.0 (R)  "), "Lab A-2_3.0 (R)")
        for bad in ["", "=1+1", "+test", "-2", "@arm", "a/b", "a\nb", "x" * 41, None]:
            with self.subTest(bad=bad), self.assertRaisesRegex(ValueError, "letters"):
                robots.display_name(bad)

    def test_worker_log_keeps_diagnostic_off_page(self):
        child = subprocess.CompletedProcess([], 2, b"", b"first\nsecond\nthird\nfourth\nlast detail\n")
        with patch.object(robots, "sandbox", return_value=["worker"]), patch("subprocess.run", return_value=child), \
                patch("sys.stderr", new_callable=io.StringIO) as log:
            with self.assertRaises(ValueError) as refused:
                robots.isolated(self.folder, "inspect", {})
            self.assertNotIn("last detail", str(refused.exception))
            self.assertIn("last detail", log.getvalue())
            self.assertNotIn("first", log.getvalue())

    def test_limit_before_reading_a_third_upload(self):
        page = SimpleNamespace(allowed=lambda: True, headers={}, rfile=Mock(), reply=lambda code, data: code)
        with robots.UPLOADS, robots.UPLOADS:
            self.assertEqual(robots.post(page, "upload", 100), 429)
            page.rfile.read.assert_not_called()
        with patch.object(robots, "request", side_effect=ValueError("test")):
            self.assertEqual(robots.post(page, "upload", 100), 400)
        with robots.UPLOADS:
            self.assertTrue(robots.UPLOADS.acquire(blocking=False))
            robots.UPLOADS.release()

    def test_library_limits_include_drafts_and_old_replays(self):
        for i in range(50):
            folder = self.folder / f"labarm_{i:032x}"
            folder.mkdir()
            if i:
                (folder / "saved.json").write_text("{}")
        with self.assertRaisesRegex(ValueError, "full"):
            robots.capacity(adding=True)
        robots.capacity()
        with patch.object(robots, "MAX_STORAGE", 100):
            robots.capacity(2)
            with self.assertRaisesRegex(ValueError, "full"):
                robots.capacity(3)

    @unittest.skipUnless(sys.platform == "darwin", "macOS sandbox")
    def test_timed_out_trial_is_reaped(self):
        # A sleeping worker gives a deterministic stall without a compute-heavy model.
        code = ("import os,time; from pathlib import Path; "
                f"Path({str(self.folder / 'child.pid')!r}).write_text(str(os.getpid())); time.sleep(120)")
        args = robots.sandbox(self.folder) + ["-c", code]
        with patch.object(robots, "sandbox", return_value=args):
            with self.assertRaisesRegex(ValueError, "too long"):
                robots.isolated(self.folder, "try", {}, timeout=2)
        pid = int((self.folder / "child.pid").read_text())
        with self.assertRaises(ProcessLookupError):
            os.kill(pid, 0)

    def test_files_use_single_link_regular_descriptors(self):
        key = "labarm_" + "a" * 32
        folder = self.folder / key
        folder.mkdir()
        marker = self.folder / "marker"
        marker.write_text('{"marker": true}')
        robots.write(folder / "mesh.json", [])
        for path, read in ((folder / "model.json", lambda: robots.read(folder / "model.json")),
                           (folder / "picture.png", lambda: robots.picture(key)),
                           (folder / "mesh.bin", lambda: robots.mesh(key))):
            for link in (path.symlink_to, path.hardlink_to):
                with self.subTest(path=path.name, kind=link.__name__):
                    link(marker)
                    with self.assertRaises(FileNotFoundError):
                        read()
                    with self.assertRaisesRegex(ValueError, "ordinary files"):
                        robots.check_files(folder)
                    self.assertFalse(os.path.lexists(path))
        (folder / "picture.png").mkdir()
        with self.assertRaises(FileNotFoundError):
            robots.picture(key)
        with self.assertRaisesRegex(ValueError, "ordinary files"):
            robots.check_files(folder)
        (folder / "picture.png").symlink_to(marker)
        robots.write_bytes(folder / "picture.png", b"picture")
        self.assertEqual(robots.picture(key), b"picture")
        self.assertEqual(marker.read_text(), '{"marker": true}')

    def test_worker_cleanup_on_success_error_and_timeout(self):
        marker = self.folder / "marker"
        marker.write_text("untouched")
        folder = self.folder / ("labarm_" + "b" * 32)
        folder.mkdir()

        for exit_code in (0, 1, None):
            def finish(*args, **kwargs):
                (folder / "mesh.bin").symlink_to(marker)
                (folder / "picture.png").hardlink_to(marker)
                os.mkfifo(folder / "pipe")
                (folder / "extra").mkdir()
                (folder / "extra" / "nested").symlink_to(marker)
                if exit_code is None:
                    raise subprocess.TimeoutExpired("worker", 1)
                return subprocess.CompletedProcess([], exit_code, b"{}", b"")

            with self.subTest(exit_code=exit_code), patch.object(robots, "sandbox", return_value=["worker"]), \
                    patch("subprocess.run", side_effect=finish):
                with self.assertRaisesRegex(ValueError, "ordinary files"):
                    robots.isolated(folder, "inspect", {})
                self.assertEqual(list(folder.iterdir()), [])
                self.assertEqual(marker.read_text(), "untouched")

    def test_robot_folder_itself_must_not_be_a_link(self):
        key = "labarm_" + "c" * 32
        folder = self.folder / key
        other = self.folder / "other"
        other.mkdir()
        (other / "picture.png").write_bytes(b"marker")
        folder.symlink_to(other, target_is_directory=True)
        with self.assertRaises(FileNotFoundError):
            robots.picture(key)
        with self.assertRaises(FileNotFoundError):
            robots.read_bytes(folder / "picture.png")

    def test_whole_package_prefers_turning_joints_then_sliding_fingers(self):
        hand = '<body childclass="pad"><joint/><joint/></body>'
        hinges = '<body>' + '<joint/>' * 7 + '</body>'
        defaults = '<default><default class="slide"><joint type="slide"/><default class="pad"/></default></default>'
        def arm(parts):
            return f'<mujoco>{defaults}<worldbody>{parts}</worldbody></mujoco>'.encode()
        files = {"panda.xml": arm(hinges + hand), "hand.xml": arm(hand),
                 "mjx_panda.xml": arm(hinges + hand), "a-nohand.xml": arm(hinges),
                 "abc.xml": arm('<body>' + '<joint/>' * 6 + '<joint type="slide"/>' * 6 + '</body>'),
                 "scene.xml": b'<mujoco><include file="panda.xml"/><worldbody><light/></worldbody></mujoco>',
                 "broken.xml": b"<mujoco>"}
        self.assertEqual(min(files, key=lambda f: robot_files.model_order(files, f)), "panda.xml")
        self.assertEqual(robot_files.model_order(files, "hand.xml")[1], 0)
        self.assertEqual(robot_files.model_order(files, "abc.xml")[1], -6)
        self.assertEqual(robot_files.model_order(files, "scene.xml")[1], -7)
        self.assertEqual(robot_files.model_order(files, "broken.xml")[0], 1)

    def test_model_order_ignores_non_body_joints(self):
        files = {"arm.xml": b'<mujoco><worldbody><body><joint type="hinge"/></body></worldbody></mujoco>',
                 "part.xml": b'<mujoco><tendon><fixed><joint/><joint/></fixed></tendon><equality><joint/></equality></mujoco>',
                 "bad.xml": b'<mujoco><include file="../missing.xml"/></mujoco>'}
        self.assertEqual(sorted(files, key=lambda f: robot_files.model_order(files, f)), ["arm.xml", "part.xml", "bad.xml"])

    def test_gripper_variant_breaks_only_a_tie(self):
        def arm(n):
            return ("<mujoco><worldbody><body>" + "<joint/>" * n + '<joint type="slide"/>' * 2 +
                    "</body></worldbody></mujoco>").encode()
        files = {"gripper_narrow.xml": arm(6), "gripper_wide.xml": arm(6)}
        self.assertEqual(min(files, key=lambda f: robot_files.model_order(files, f)), "gripper_wide.xml")
        files["gripper_narrow.xml"] = arm(7)
        self.assertEqual(min(files, key=lambda f: robot_files.model_order(files, f)), "gripper_narrow.xml")
