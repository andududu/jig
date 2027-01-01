"""Scanned shapes: reading a file from outside, what is worked out from it, and a run with one."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import mujoco
import numpy as np

from . import scans
from .run import build, clean, geoms, run


def box_obj(w, d, h, at=(0, 0, 0), turn=0.0):
    """A box as an .obj file's bytes, in metres, turned about the vertical and moved."""
    c, s = np.cos(turn), np.sin(turn)
    v = np.array([[x, y, z] for x in (-w / 2, w / 2) for y in (-d / 2, d / 2) for z in (0, h)]) @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]) + at
    quads = [(1, 3, 7, 5), (2, 6, 8, 4), (1, 5, 6, 2), (3, 4, 8, 7), (1, 2, 4, 3), (5, 7, 8, 6)]
    return ("".join(f"v {x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in v) + "".join("f " + " ".join(map(str, q)) + "\n" for q in quads)).encode()


class Kept(unittest.TestCase):
    """Every test gets an empty folder for shapes, never the one beside the real runs."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        patch = mock.patch.object(scans, "FOLDER", Path(folder.name))
        patch.start()
        self.addCleanup(patch.stop)

    def keep(self, key="brick", data=None, **kw):
        f, a = scans.prepare(data or box_obj(0.04, 0.09, 0.06, at=(0.3, -0.2, 0.01), turn=0.5), "brick.obj", **kw)
        return scans.keep(key, "Brick", f, a, licence="own scan")


class Reading(Kept):
    def test_a_box_comes_out_as_its_three_sides_with_the_narrow_one_first(self):
        whole = self.keep()
        self.assertEqual(whole["size_mm"], [40.0, 90.0, 60.0])
        self.assertTrue(whole["closed"] and whole["stands"])
        self.assertAlmostEqual(whole["volume_cm3"], 216, delta=0.5)
        self.assertEqual(whole["centre_mm"], [0.0, 0.0, 0.0])

    def test_its_inertia_is_a_box_s(self):
        whole = self.keep()
        want = sorted((a ** 2 + b ** 2) / 12 for a, b in ((0.09, 0.06), (0.04, 0.06), (0.04, 0.09)))
        np.testing.assert_allclose(sorted(whole["inertia"]["moments"]), want, rtol=1e-4)

    def test_the_pieces_are_as_far_from_a_box_as_rounding(self):
        p = self.keep()["pieces"]
        self.assertLessEqual(p["scan_sticks_out_mm"], 0.5)
        self.assertLessEqual(p["pieces_stand_out_mm"], 1.5)
        self.assertAlmostEqual(p["volume_over_scan"], 1, delta=0.05)

    def test_millimetres_and_another_way_up(self):
        data = box_obj(40, 90, 60)       # written in mm, and lying with its 90 mm side up
        whole = self.keep(data=data, unit="mm", up="y")
        self.assertEqual(whole["size_mm"], [40.0, 60.0, 90.0])

    def test_a_file_without_a_unit_is_sized_by_its_longest_side(self):
        f, _ = scans.prepare(box_obj(4, 9, 6), "brick.obj", longest=90)       # photos turned into a shape come out at any size
        self.assertEqual((f["size_mm"], f["unit"]), ([40.0, 90.0, 60.0], "its longest side, 90 mm"))
        with self.assertRaisesRegex(scans.Unreadable, "between 2 and 1000"):
            scans.prepare(box_obj(4, 9, 6), "brick.obj", longest=5000)
        self.assertEqual(scans.upload(dict(file="brick.obj", longest="90"), box_obj(4, 9, 6))[1]["size_mm"], [40.0, 90.0, 60.0])
        self.assertIn("say how long its longest side really is", scans.upload(dict(file="brick.obj"), box_obj(4, 9, 6))[1]["error"])

    def test_a_thing_stood_on_its_narrow_end_rolls_and_is_kept_the_way_it_rests(self):
        pencil = box_obj(0.012, 0.012, 0.15, at=(0, 0, 0))
        lean = np.radians(25)       # a long thin thing given leaning far over: it falls onto its side
        c, s = np.cos(lean), np.sin(lean)
        v = np.array([[x, y, z] for x in (-0.006, 0.006) for y in (-0.006, 0.006) for z in (0, 0.15)]) @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T
        quads = [(1, 3, 7, 5), (2, 6, 8, 4), (1, 5, 6, 2), (3, 4, 8, 7), (1, 2, 4, 3), (5, 7, 8, 6)]
        obj = ("".join(f"v {x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in v) + "".join("f " + " ".join(map(str, q)) + "\n" for q in quads)).encode()
        f, a = scans.prepare(obj, "pencil.obj")
        self.assertFalse(f["stands"])
        self.assertEqual(f["size_mm"], [12.0, 150.0, 12.0])       # lying, the way it came to rest
        scans.keep("pencil", "Pencil", f, a)
        self.assertTrue(scans.rests("pencil")["still"])

    def test_a_wrong_unit_is_said_with_the_size_it_would_give(self):
        with self.assertRaisesRegex(scans.Unreadable, "40000 × 90000 × 60000 mm"):
            scans.prepare(box_obj(40, 90, 60), "brick.obj", unit="m")

    def test_a_binary_stl_reads_the_same(self):
        v = np.array([[x, y, z] for x in (-0.02, 0.02) for y in (-0.045, 0.045) for z in (0, 0.06)])
        tris = [(0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5), (0, 1, 5), (0, 5, 4), (2, 6, 7), (2, 7, 3), (0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6)]
        rows = np.zeros(len(tris), np.dtype([("n", "<f4", 3), ("v", "<f4", (3, 3)), ("a", "<u2")]))
        rows["v"] = v[np.array(tris)]
        data = b"\0" * 80 + np.uint32(len(tris)).tobytes() + rows.tobytes()
        f, _ = scans.prepare(data, "brick.STL")
        self.assertEqual(f["size_mm"], [40.0, 90.0, 60.0])
        self.assertTrue(f["closed"])

    def test_a_ply_in_text_and_in_binary_with_its_own_colours(self):
        v = np.array([[x, y, z] for x in (-0.02, 0.02) for y in (-0.045, 0.045) for z in (0, 0.06)])
        tris = [(0, 4, 6), (0, 6, 2), (1, 3, 7), (1, 7, 5), (0, 1, 5), (0, 5, 4), (2, 6, 7), (2, 7, 3), (0, 2, 3), (0, 3, 1), (4, 5, 7), (4, 7, 6)]
        head = "ply\nformat {} 1.0\ncomment made by a scanner\nelement vertex 8\nproperty float x\nproperty float y\nproperty float z\nproperty uchar red\nproperty uchar green\nproperty uchar blue\nelement face 12\nproperty list uchar int vertex_indices\nend_header\n"
        text = head.format("ascii") + "".join(f"{x} {y} {z} 200 40 40\n" for x, y, z in v) + "".join(f"3 {a} {b} {c}\n" for a, b, c in tris)
        corners = np.zeros(8, np.dtype([("p", "<f4", 3), ("c", "u1", 3)]))
        corners["p"], corners["c"] = v, (200, 40, 40)
        faces = np.zeros(12, np.dtype([("n", "u1"), ("i", "<i4", 3)]))
        faces["n"], faces["i"] = 3, tris
        for data in (text.encode(), head.format("binary_little_endian").encode() + corners.tobytes() + faces.tobytes()):
            f, a = scans.prepare(data, "brick.ply")
            self.assertEqual((f["size_mm"], f["coloured"], f["closed"]), ([40.0, 90.0, 60.0], True, True))
            self.assertEqual(a["c"].reshape(-1, 3).max(0).tolist(), [200, 40, 40])
        with self.assertRaisesRegex(scans.Unreadable, "cloud of points"):
            scans.prepare(head.format("ascii").replace("element face 12", "element face 0").encode() + "".join(f"{x} {y} {z} 1 1 1\n" for x, y, z in v).encode(), "cloud.ply")

    def glb(self, turn=None, packed=False, outside=False):
        """A brick as a .glb, y up as the format says: 60 mm tall along y, with a red picture inside the file."""
        import json
        from io import BytesIO
        from PIL import Image
        v = np.array([[x, y, z] for x in (-0.02, 0.02) for y in (0, 0.06) for z in (-0.045, 0.045)], "<f4")
        tris = np.array([(0, 6, 4), (0, 2, 6), (1, 7, 3), (1, 5, 7), (0, 5, 1), (0, 4, 5), (2, 7, 6), (2, 3, 7), (0, 3, 2), (0, 1, 3), (4, 7, 5), (4, 6, 7)], "<u2")
        uv = np.full((8, 2), 0.5, "<f4")
        png = BytesIO()
        Image.new("RGB", (4, 4), (200, 40, 40)).save(png, "PNG")
        chunks, views = b"", []
        for raw in (v.tobytes(), tris.tobytes(), uv.tobytes(), png.getvalue()):
            views.append(dict(buffer=0, byteOffset=len(chunks), byteLength=len(raw)))
            chunks += raw + b"\0" * (-len(raw) % 4)
        doc = dict(asset=dict(version="2.0"), scene=0, scenes=[dict(nodes=[0])], nodes=[dict(mesh=0, **(dict(rotation=turn) if turn else {}))],
                   meshes=[dict(primitives=[dict(attributes=dict(POSITION=0, TEXCOORD_0=2), indices=1, material=0)])],
                   materials=[dict(pbrMetallicRoughness=dict(baseColorTexture=dict(index=0)))], textures=[dict(source=0)], images=[dict(bufferView=3, mimeType="image/png")],
                   accessors=[dict(bufferView=0, componentType=5126, count=8, type="VEC3"), dict(bufferView=1, componentType=5123, count=36, type="SCALAR"), dict(bufferView=2, componentType=5126, count=8, type="VEC2")],
                   bufferViews=views, buffers=[dict(byteLength=len(chunks), **(dict(uri="/etc/passwd") if outside else {}))], **(dict(extensionsRequired=["KHR_draco_mesh_compression"]) if packed else {}))
        text = json.dumps(doc).encode()
        text += b" " * (-len(text) % 4)
        import struct
        return b"glTF" + struct.pack("<II", 2, 28 + len(text) + len(chunks)) + struct.pack("<II", len(text), 0x4E4F534A) + text + struct.pack("<II", len(chunks), 0x004E4942) + chunks

    def test_a_glb_from_a_phone_stands_up_by_itself_and_brings_its_colours(self):
        f, a = scans.prepare(self.glb(), "brick.glb")       # no way up given: a .glb says y
        self.assertEqual((f["size_mm"], f["up"], f["coloured"], f["stands"]), ([40.0, 90.0, 60.0], "y", True, True))
        self.assertEqual(a["c"].reshape(-1, 3).max(0).tolist(), [200, 40, 40])
        half = 2 ** -0.5
        self.assertEqual(scans.prepare(self.glb(turn=[half, 0, 0, half]), "brick.glb")[0]["size_mm"], [40.0, 60.0, 90.0])      # the file's own tree of parts turns it onto its side
        said = scans.upload(dict(file="brick.glb"), self.glb())[1]
        self.assertEqual((said["size_mm"], said["up"]), ([40.0, 90.0, 60.0], "y"))

    def test_a_glb_that_is_packed_or_keeps_its_shape_elsewhere_is_refused(self):
        with self.assertRaisesRegex(scans.Unreadable, "packed"):
            scans.prepare(self.glb(packed=True), "brick.glb")
        with mock.patch("builtins.open", side_effect=AssertionError("opened a file")), self.assertRaisesRegex(scans.Unreadable, "another file"):
            scans.prepare(self.glb(outside=True), "brick.glb")
        good = self.glb()
        for data in (b"glTF" + b"\0" * 40, good[:200], good.replace(b'"count": 36', b'"count": 9936'), good.replace(b'"count": 8, "type": "VEC3"', b'"count": 0, "type": "VEC3"'),
                     good.replace(b'"byteOffset": 0, "byteLength": 96', b'"byteOffset": -9, "byteLength": 96'), good.replace(b'"byteLength": 96}', b'"byteLength": 96, "byteStride": -12}'),
                     good.replace(b'"byteLength": 96}', b'"byteLength": 999999}'), good.replace(b'"nodes": [{"mesh": 0}]', b'"nodes": [{"mesh": 0, "children": [0]}]'),
                     good.replace(b'"count": 8, "type": "VEC3"', b'"count": -8, "type": "VEC3"')):
            with self.assertRaises(scans.Unreadable):
                scans.prepare(data, "brick.glb")

    def test_what_is_refused(self):
        for data, name, said in ((b"v 0 0 0\nf 1 1 1\n", "a.obj", "no closed shape"), (b"hello", "a.obj", "no closed shape"), (b"x" * 10, "a.fbx", "an .obj, .stl, .ply or .glb"),
                                 (b"v 0 0 0\nv 1 0 0\nv 0 1 0\nf 1 2 9\nf 1 2 3\nf 1 2 3\nf 1 2 3\n", "a.obj", "no closed shape"), (b"\0" * 90, "a.stl", "no closed shape")):
            with self.assertRaisesRegex(scans.Unreadable, said):
                scans.prepare(data, name)
        with mock.patch.dict(scans.LIMIT, bytes=100), self.assertRaisesRegex(scans.Unreadable, "larger than"):
            scans.prepare(box_obj(0.04, 0.09, 0.06), "a.obj")
        with mock.patch.dict(scans.LIMIT, corners=4), self.assertRaisesRegex(scans.Unreadable, "more than 4 corners"):
            scans.prepare(box_obj(0.04, 0.09, 0.06), "a.obj")

    def test_a_surface_no_solid_can_be_made_of_is_said_as_that(self):
        line = b"".join(b"v %d 0 0\n" % i for i in range(50)) + b"".join(b"f %d %d %d\n" % (i, i + 1, i + 2) for i in range(1, 48))
        for data, said in ((line, "more than a kilometre|No solid thing"), (box_obj(0.04, 0.09, 0.06).replace(b"0.020000", b"1e300", 1), "more than a kilometre"),
                           (b"".join(b"v %f 0 0\n" % (i / 1000) for i in range(50)) + b"".join(b"f %d %d %d\n" % (i, i + 1, i + 2) for i in range(1, 48)), "No solid thing|between 2 mm and 1 m")):
            with self.assertRaisesRegex(scans.Unreadable, said):
                scans.prepare(data, "a.obj")

    def test_one_thing_per_file_crumbs_dropped_and_inside_out_turned(self):
        brick = box_obj(0.04, 0.09, 0.06)
        other = box_obj(0.04, 0.09, 0.06, at=(0.5, 0, 0)).decode().splitlines()
        moved = "\n".join(l if l.startswith("v") else "f " + " ".join(str(int(i) + 8) for i in l.split()[1:]) for l in other).encode() + b"\n"
        with self.assertRaisesRegex(scans.Unreadable, "2 separate things"):
            scans.prepare(brick + moved, "a.obj")
        crumb = box_obj(0.002, 0.002, 0.002, at=(0.1, 0, 0)).decode().splitlines()
        crumb = "\n".join(l if l.startswith("v") else "f " + " ".join(str(int(i) + 8) for i in l.split()[1:]) for l in crumb).encode() + b"\n"
        self.assertEqual(scans.prepare(brick + crumb, "a.obj")[0]["size_mm"], [40.0, 90.0, 60.0])
        inside_out = b"\n".join(l if not l.startswith(b"f") else b"f " + b" ".join(l.split()[1:][::-1]) for l in brick.splitlines())
        f, _ = scans.prepare(inside_out, "a.obj")
        self.assertEqual((f["size_mm"], f["weight_from"]), ([40.0, 90.0, 60.0], "the scan's own volume"))

    def test_a_file_it_names_is_never_opened(self):
        data = b"mtllib ../../../../etc/passwd\nusemtl /etc/passwd\n" + box_obj(0.04, 0.09, 0.06)
        with mock.patch("builtins.open", side_effect=AssertionError("opened a file")):
            f, _ = scans.prepare(data, "../../brick.obj")
        self.assertEqual(f["file"], "brick.obj")

    def test_a_kept_shape_is_not_changed_and_a_key_is_plain(self):
        self.keep()
        with self.assertRaisesRegex(scans.Unreadable, "already"):
            self.keep()
        with self.assertRaisesRegex(scans.Unreadable, "small letters"):
            self.keep(key="../up")
        with self.assertRaises(KeyError):
            scans.facts("../up")


class Running(Kept):
    CONFIG = dict(body="panda", brain="watch", task="tray", seed=1, settings=dict(mass=200, grip=0.8))

    def test_the_run_gets_the_scan_s_own_sizes_and_says_which_scan(self):
        self.keep()
        c = clean(dict(self.CONFIG, scan="brick"))
        self.assertEqual((c["scan"], c["settings"]["size"], c["settings"]["depth"], c["settings"]["height"]), ("brick", 40.0, 90.0, 60.0))
        self.assertNotIn("scan", clean(self.CONFIG))       # a job without one is described exactly as before

    def test_where_a_scan_can_t_go_is_said(self):
        self.keep()
        for change, said in ((dict(scan="nope"), "no scanned shape called nope"), (dict(scan="brick", sim="genesis"), "MuJoCo, Drake and PyBullet so far"), (dict(scan="brick", task="push"), "these jobs so far"),
                             (dict(scan="brick", settings=dict(size=44)), "40 mm wide, the setting says 44"), (dict(scan="brick", settings=dict(offset=10)), "where the scan says"),
                             (dict(scan="brick", settings=dict(shape=1)), "outline of its own")):
            with self.assertRaisesRegex(ValueError, said):
                clean(dict(self.CONFIG, **change))

    def test_a_scan_longer_than_the_job_takes_is_said_in_its_own_words(self):
        f, a = scans.prepare(box_obj(0.04, 0.17, 0.06), "plank.obj")
        scans.keep("plank", "Plank", f, a, licence="own scan")
        with self.assertRaisesRegex(ValueError, "The scan is 170 mm deep. This job takes a part up to 160 mm deep."):
            clean(dict(self.CONFIG, scan="plank"))

    def test_a_named_scan_is_called_by_its_name(self):
        self.assertEqual(scans.called("Reach over the block", "Mustard bottle"), "Reach over the mustard bottle")
        self.assertEqual(scans.called("Block is over the tray", "Mustard bottle"), "Mustard bottle is over the tray")
        self.assertEqual(scans.called("Orange block is centred on the blue one", "YCB mug"), "YCB mug is centred on the blue one")
        self.assertEqual(scans.called("The block tipped over. Carry it over the blue block", "YCB mug"), "The YCB mug tipped over. Carry it over the blue block")
        self.assertEqual(scans.called("2 checks failed: block is down on the tray floor, measured 1.1 mm; block left in the tray, measured 0 block, needed at least 1 block.", "Bell pepper"),
                         "2 checks failed: bell pepper is down on the tray floor, measured 1.1 mm; bell pepper left in the tray, measured 0 block, needed at least 1 block.")
        self.keep()
        r = run(dict(self.CONFIG, scan="brick", object="Brick B12"), False)
        self.assertEqual(r["steps"][0][1], "Reach over the brick B12")
        self.assertEqual(r["checks"][0]["label"], "Brick B12 is over the tray")
        self.assertEqual((r["checks"][-1]["need"], r["checks"][-1]["unit"]), ("at least 1 brick B12", "brick B12"))
        self.assertEqual(run(dict(self.CONFIG, scan="brick"), False)["steps"][0][1], "Reach over the block")       # no name given: as before

    def test_the_scene_has_the_scan_to_see_its_pieces_to_touch_and_its_own_weight(self):
        whole = self.keep()
        task, m, _ = build(clean(dict(self.CONFIG, scan="brick")))
        block = m.body("block").id
        mine = [g for g in range(m.ngeom) if m.geom_bodyid[g] == block]
        self.assertEqual(sum(bool(m.geom_contype[g]) for g in mine), whole["pieces"]["count"])
        self.assertEqual([g["mesh"] for g in geoms(m, "panda") if g["body"] == block], ["scan_brick"])       # the page draws the scan, not the pieces
        self.assertAlmostEqual(float(m.body_mass[block]), 0.2)
        np.testing.assert_allclose(sorted(m.body_inertia[block]), sorted(0.2 * np.array(whole["inertia"]["moments"])), rtol=1e-5)
        d = mujoco.MjData(m)
        mujoco.mj_forward(m, d)
        self.assertAlmostEqual(task.height(m, d, "block"), 0, delta=0.05)       # it stands on the table, not in it

    def test_the_page_gets_the_scan_in_the_frame_the_simulator_put_it_in(self):
        self.keep()
        index, blob = scans.view("brick")
        row = index[0]
        self.assertEqual((row["name"], row["pos"]), ("scan_brick", 0))
        corners = np.frombuffer(blob, "<i2", row["count"] * 3).reshape(-1, 3) / 32767 * row["scale"]
        _, m, _ = build(clean(dict(self.CONFIG, scan="brick")))
        g = next(g for g in range(m.ngeom) if m.geom_bodyid[g] == m.body("block").id and not m.geom_contype[g])
        turn = np.empty(9)
        mujoco.mju_quat2Mat(turn, m.geom_quat[g])
        there = corners @ turn.reshape(3, 3).T + m.geom_pos[g]       # back in the body's own frame it is the box again
        np.testing.assert_allclose(np.ptp(there, axis=0), [0.04, 0.09, 0.06], atol=1e-4)
        np.testing.assert_allclose(there.min(0) + there.max(0), 0, atol=1e-4)

    def test_the_hand_takes_a_scan_where_the_shape_says_or_like_the_box_around_it(self):
        self.keep()
        shape, box = (clean(dict(self.CONFIG, scan="brick", **extra)) for extra in ({}, dict(take="box")))
        self.assertEqual((shape.get("take"), box["take"]), (None, "box"))        # the shape decides unless a run says box
        for bad in (dict(take="box"), dict(scan="brick", take="top")):
            with self.assertRaisesRegex(ValueError, "take is shape or box"):
                clean(dict(self.CONFIG, **bad))
        task = build(shape)[0]
        found = task.taken()
        self.assertTrue(found["ok"])
        self.assertAlmostEqual(found["width"], 0.04, delta=0.001)       # across the brick's 40 mm
        self.assertIsNone(build(box)[0].taken())
        self.assertEqual(build(clean(self.CONFIG))[0].taken(), None)     # a block has no such search
        for config in (shape, box):
            r = run(config, False)
            self.assertTrue(r["passed"], r["why"])

    def test_a_scan_no_hand_from_above_can_take_is_refused_in_the_search_s_own_words(self):
        f, a = scans.prepare(box_obj(0.1, 0.1, 0.06), "slab.obj")        # 100 mm across both ways: wider than the Panda opens
        scans.keep("slab", "Slab", f, a, licence="own scan")
        r = run(dict(self.CONFIG, scan="slab", object="Slab"), False)
        self.assertEqual((r["passed"], r["cause"]), (False, "not_possible"))
        self.assertRegex(r["why"], "fingers open only 80 mm")

    def test_where_a_hand_takes_a_shape_is_worked_out_once_and_kept_beside_it(self):
        self.keep()
        first = scans.grip("brick", 0.08, 0.0, 0.039, 0.8)
        kept = scans.FOLDER / "brick" / "grips.json"
        self.assertTrue(kept.is_file())
        scans._grip.cache_clear()
        with mock.patch("engine.scan_grip.find", side_effect=AssertionError("searched again")):
            self.assertEqual(scans.grip("brick", 0.08, 0.0, 0.039, 0.8), first)
        with mock.patch("engine.scan_grip.RULE", "2"):       # a changed rule asks again
            scans._grip.cache_clear()
            self.assertEqual(scans.grip("brick", 0.08, 0.0, 0.039, 0.8)["ok"], True)
        self.assertEqual(len(json.loads(kept.read_text())), 2)

    def test_a_refusal_names_a_hand_that_can(self):
        f, a = scans.prepare(box_obj(0.084, 0.084, 0.06), "block.obj")        # 84 mm both ways: too wide for the Panda's 80, inside the UR5e's 85 and the xArm's 88.8
        scans.keep("wide", "Wide block", f, a, licence="own scan")
        able = scans.who("wide", "tray")
        self.assertIn("xarm7", able)
        self.assertNotIn("panda", able)
        self.assertFalse(set(able) & set(scans.FINGERED))
        self.assertRegex(scans.can("wide", "tray"), r"^The .* can\.$")
        r = run(dict(self.CONFIG, scan="wide", object="Wide block"), False)
        self.assertEqual(r["cause"], "not_possible")
        self.assertRegex(r["why"], r"fingers open only 80 mm\. The .* can\.$")
        f, a = scans.prepare(box_obj(0.3, 0.3, 0.06), "slab.obj")
        scans.keep("huge", "Slab", f, a, licence="own scan")
        self.assertEqual(scans.can("huge", "tray"), "No two-finger hand here can take it from above.")

    def test_the_tray_reads_a_scan_s_own_underside_not_the_box_around_it(self):
        self.keep()
        task, m, _ = build(clean(dict(self.CONFIG, scan="brick")))
        d = mujoco.MjData(m)
        d.qpos[m.jnt_qposadr[m.joint("block").id]:][:7] = [0.48, 0.20, 0.008 + 0.0331, np.cos(0.2), np.sin(0.2), 0, 0]      # in the tray, leaning far over on one edge
        mujoco.mj_forward(m, d)
        lowest = task.height(m, d, "block") - 8
        self.assertAlmostEqual(task.measure(m, d)["from_place"], abs(lowest), delta=0.3)

    def test_a_scan_from_somebody_else_s_set_is_shown_with_its_credit(self):
        f, a = scans.prepare(box_obj(0.04, 0.09, 0.06), "brick.obj")
        scans.keep("lent", "Lent brick", f, a, licence="CC BY 4.0", attribution="Brick by A. Maker, CC BY 4.0")
        self.assertEqual(run(dict(self.CONFIG, scan="lent"), False)["notes"], [("The scan", "Brick by A. Maker, CC BY 4.0")])
        self.keep()
        self.assertNotIn("notes", run(dict(self.CONFIG, scan="brick"), False))      # one's own scan has no such line

    def test_a_scan_in_another_simulator_says_what_is_known_there(self):
        self.assertIn("Nobody has compared this scan on this robot and task in Drake", scans.elsewhere("brick", "tray", "panda", "drake"))
        for (key, task, body, sim), said in scans.ELSEWHERE.items():
            self.assertIn(sim, scans.SIMS[1:])
            self.assertIn(task, scans.JOBS)
            self.assertEqual(scans.elsewhere(key, task, body, sim), said)

    def test_a_scanned_brick_goes_into_the_tray_like_the_block_it_is(self):
        self.keep()
        scanned = run(dict(self.CONFIG, scan="brick"), False)
        block = run(dict(self.CONFIG, settings=dict(self.CONFIG["settings"], size=40, depth=90, height=60)), False)
        self.assertTrue(block["passed"], block["why"])
        self.assertTrue(scanned["passed"], scanned["why"])
        self.assertEqual(scanned["config"]["scan"], "brick")


class FromThePage(Kept):
    """A file comes in as bytes, is looked at as a draft, and is kept under a name."""

    def test_a_file_becomes_a_draft_that_no_run_can_name_until_it_is_kept(self):
        code, said = scans.upload(dict(file="brick.obj", unit="m", up="z"), box_obj(0.04, 0.09, 0.06))
        self.assertEqual((code, said["size_mm"], said["stands"]), (200, [40.0, 90.0, 60.0], True))
        self.assertRegex(said["key"], "^draft_[0-9a-f]{24}$")
        self.assertEqual(scans.names(), [])
        self.assertEqual(scans.upload(dict(file="brick.obj", unit="m", up="z"), box_obj(0.04, 0.09, 0.06))[1]["key"], said["key"])      # the same file is the same draft
        index, blob = scans.view(said["key"], own=True)
        self.assertEqual([row["name"] for row in index], [f"scan_{said['key']}", "pieces"])
        corners = np.frombuffer(blob, "<i2", index[0]["count"] * 3, index[0]["pos"]).reshape(-1, 3) / 32767 * index[0]["scale"]
        np.testing.assert_allclose(np.ptp(corners, axis=0), [0.04, 0.09, 0.06], atol=1e-4)      # in its own frame, no simulator in between
        code, kept = scans.settle(dict(draft=said["key"], name="Brick B12", source="our own scan, 30 Dec"))
        self.assertEqual((code, kept["key"], kept["name"], kept["source"]), (200, "brick_b12", "Brick B12", "our own scan, 30 Dec"))
        self.assertEqual(scans.names(), ["brick_b12"])
        self.assertEqual([s["key"] for s in scans.listed()], ["brick_b12"])
        self.assertEqual(clean(dict(Running.CONFIG, scan="brick_b12"))["settings"]["size"], 40.0)

    def test_a_shape_says_whether_it_stands_still_by_itself(self):
        said = scans.upload(dict(file="brick.obj"), box_obj(0.04, 0.09, 0.06))[1]
        self.assertEqual((said["rests"]["still"], said["rests"]["tilted_deg"] < 0.1), (True, True))
        # a wedge standing on its narrow end, kept as it is, falls over: that has to be seen before any job runs with it
        f, a = scans.prepare(box_obj(0.04, 0.09, 0.06), "brick.obj")
        a["p0"] = (a["p0"] * [0.15, 1, 1] + [0.017, 0, 0]).astype("f4") * [1, 1, 1]       # touched by a sliver far off its centre of mass
        a["p0"][a["p0"][:, 2] < 0] *= [0.2, 1, 1]
        scans.keep("sliver", "Sliver", dict(f, centre_mm=[-15.0, 0.0, 20.0]), a)
        self.assertFalse(scans.rests("sliver")["still"])

    def test_what_the_page_is_told_when_it_can_t_be_done(self):
        self.assertEqual(scans.upload(dict(file="brick.glb"), b"abc")[0], 400)
        self.assertIn("Check the unit", scans.upload(dict(file="brick.obj", unit="m"), box_obj(40, 90, 60))[1]["error"])
        self.assertIn("unit is one of", scans.upload(dict(file="brick.obj", unit="yards"), box_obj(40, 90, 60))[1]["error"])
        self.assertEqual(scans.upload(dict(file="brick.obj", picture="99999999"), box_obj(0.04, 0.09, 0.06))[0], 400)
        draft = scans.upload(dict(file="brick.obj"), box_obj(0.04, 0.09, 0.06))[1]["key"]
        for ask, field in ((dict(draft=draft, name="", source="ours"), "name"), (dict(draft=draft, name="Brick"), "source"), (dict(draft="draft_" + "0" * 24, name="Brick", source="ours"), "draft"),
                           (dict(draft="../" + draft, name="Brick", source="ours"), "draft"), (dict(draft=draft, name="Draft one", source="ours"), "name")):
            code, said = scans.settle(ask)
            self.assertEqual((code, list(said["fields"])), (400, [field]), ask)
        self.assertEqual(scans.settle(dict(draft=draft, name="Brick", source="ours"))[0], 200)
        again = scans.upload(dict(file="brick.obj"), box_obj(0.04, 0.09, 0.06))[1]["key"]
        self.assertIn("already", scans.settle(dict(draft=again, name="brick", source="ours"))[1]["fields"]["name"])

    def test_a_picture_gives_every_corner_its_colour(self):
        from io import BytesIO
        from PIL import Image
        png = BytesIO()
        Image.new("RGB", (8, 8), (200, 40, 40)).save(png, "PNG")
        v = "".join(f"v {x} {y} {z}\n" for x in (-0.02, 0.02) for y in (-0.045, 0.045) for z in (0, 0.06))
        obj = (v + "vt 0.5 0.5\n" + "".join(f"f {a}/1 {b}/1 {c}/1\n" for a, b, c in ((1, 5, 7), (1, 7, 3), (2, 4, 8), (2, 8, 6), (1, 2, 6), (1, 6, 5), (3, 7, 8), (3, 8, 4), (1, 3, 4), (1, 4, 2), (5, 6, 8), (5, 8, 7)))).encode()
        code, said = scans.upload(dict(file="brick.obj", picture=str(len(png.getvalue()))), obj + png.getvalue())
        self.assertEqual((code, said["coloured"]), (200, True))
        index, blob = scans.view(said["key"], own=True)
        self.assertEqual(set(np.frombuffer(blob, "u1", index[0]["count"] * 3, index[0]["colour"]).reshape(-1, 3).max(0).tolist()), {200, 40})

    def test_a_brick_that_leans_in_its_file_is_kept_standing_straight(self):
        lean = np.radians(4)
        c, s = np.cos(lean), np.sin(lean)
        v = np.array([[x, y, z] for x in (-0.03, 0.03) for y in (-0.045, 0.045) for z in (0, 0.06)]) @ np.array([[c, 0, s], [0, 1, 0], [-s, 0, c]]).T
        quads = [(1, 3, 7, 5), (2, 6, 8, 4), (1, 5, 6, 2), (3, 4, 8, 7), (1, 2, 4, 3), (5, 7, 8, 6)]
        obj = ("".join(f"v {x:.6f} {y:.6f} {z:.6f}\n" for x, y, z in v) + "".join("f " + " ".join(map(str, q)) + "\n" for q in quads)).encode()
        f, _ = scans.prepare(obj, "brick.obj")
        self.assertEqual(f["size_mm"], [60.0, 90.0, 60.0])
        self.assertAlmostEqual(f["leaned_deg"], 4, delta=0.2)


from .needs import needs  # noqa: E402

setUpModule = needs(robots=True)




if __name__ == "__main__":
    unittest.main()
