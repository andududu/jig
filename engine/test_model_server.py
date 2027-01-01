"""Check HTTP model selection without opening a port or loading weights."""
import io
import json
import tempfile
import unittest
from email.message import Message
from importlib.util import find_spec
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

if find_spec("lerobot"):
    from . import model_server as server


@unittest.skipUnless(find_spec("lerobot"), "needs the model server environment")
class ModelServer(unittest.TestCase):
    def test_layout(self):
        with tempfile.TemporaryDirectory() as root:
            parent = Path(root) / "diffusion"
            stack = parent / "stack-panda"
            stack.mkdir(parents=True)
            (stack / "config.json").touch()
            (parent / "config.json").touch()
            with patch.object(server, "Policy", side_effect=lambda folder, *_: folder):
                policies = server.load_policies(Path(root), "cpu")
                self.assertEqual(policies, {("diffusion", "tray-panda"): parent, ("diffusion", "stack-panda"): stack})
                named = parent / "tray-panda"
                named.mkdir()
                (named / "config.json").touch()
                self.assertEqual(server.load_policies(Path(root), "cpu")["diffusion", "tray-panda"], named)
                other = parent / "tray-panda@wide44-4975"
                other.mkdir()
                (other / "config.json").touch()
                self.assertEqual(server.load_policies(Path(root), "cpu")["diffusion", "tray-panda@wide44-4975"], other)

    def test_routes(self):
        tray = SimpleNamespace(cameras=["top"], act=Mock(return_value={"pos": [1, 2, 3]}))
        ur = SimpleNamespace(cameras=["wrist"], act=Mock(return_value={"pos": [3, 2, 1]}))
        h = object.__new__(server.Handler)
        h.server = SimpleNamespace(policies={("diffusion", "tray-panda"): tray, ("diffusion", "tray-ur5e"): ur})
        h.reply = Mock()
        h.path = "/diffusion/tray-ur5e/cameras"
        h.do_GET()
        h.reply.assert_called_once_with(["wrist"])

        def post(**route):
            h.path = "/diffusion"
            data = json.dumps(dict(t=0, **route)).encode()
            h.rfile = io.BytesIO(data)
            h.headers = Message()
            h.headers["Content-Type"] = "application/json"
            h.headers["Content-Length"] = str(len(data))
            h.do_POST()

        post()
        tray.act.assert_called_once_with({"t": 0}, "default")
        post(task="tray", body="ur5e")
        ur.act.assert_called_once_with({"t": 0}, "default")
        post(task="stack", body="panda")
        self.assertEqual(h.reply.call_args.args[1], 404)
        self.assertIn("stack-panda", h.reply.call_args.args[0]["error"])
        self.assertEqual(tray.act.call_count, 1)
        other = h.server.policies["diffusion", "tray-panda@wide44"] = SimpleNamespace(cameras=["top"], act=Mock(return_value={}), what=dict(files="bbb"))
        post(task="tray", body="panda", training="wide44")
        other.act.assert_called_once_with({"t": 0}, "default")
        h.path = "/diffusion/tray-panda@wide44/cameras"
        h.do_GET()
        self.assertEqual(h.reply.call_args.args[0], ["top"])
        h.path = "/models"
        h.do_GET()
        self.assertIn(dict(kind="diffusion", pair="tray-panda@wide44", files="bbb"), h.reply.call_args.args[0])

    def test_two_trainings_can_be_told_apart(self):
        """The same network with a different stretch of its numbers is another model."""
        from safetensors.torch import save_file

        with tempfile.TemporaryDirectory() as folder:
            root, seen = Path(folder), []
            (root / "config.json").write_text("{}")
            save_file({"w": server.torch.zeros(3)}, root / "model.safetensors")
            for low in (0.026, 0.022):
                save_file({"action.min": server.torch.tensor([0, 0, low, 0, 0, 0]), "action.max": server.torch.tensor([1, 1, .24, 1, 1, 1])},
                          root / "policy_postprocessor_step_0_unnormalizer_processor.safetensors")
                seen.append(server.which(root))
            self.assertEqual([s["height_mm"] for s in seen], [[26.0, 240.0], [22.0, 240.0]])
            self.assertNotEqual(seen[0]["files"], seen[1]["files"])

    def test_grip_goes_by_what_the_training_calls_open(self):
        """The drawer's black handle: the hand opens to 0.725 only. With a fixed line at 0.5 it was shut for the whole run (0 of 25, 31 December 2026)."""
        from safetensors.torch import save_file

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIsNone(server.grips(root))
            for low, two in ((0.0, None), (0.45, None), (0.725, (0.725, 1.0))):
                save_file({"action.min": server.torch.tensor([0, 0, 0, 0, low, 0]), "action.max": server.torch.ones(6)},
                          root / "policy_postprocessor_step_0_unnormalizer_processor.safetensors")
                found = server.grips(root)
                self.assertEqual(found and tuple(round(g, 4) for g in found), two)
                if two is None:
                    for grip in (-0.1, 0, 0.45, 0.4999, 0.5, 0.725, 1.02):       # as before, for every model on the page
                        self.assertEqual(server.grip_command(grip, found), int(grip >= 0.5))
                else:
                    self.assertEqual([round(server.grip_command(g, found), 4) for g in (0.70, 0.74, 0.85, 0.88, 1.03)], [0.725, 0.725, 0.725, 1.0, 1.0])

    def test_an_open_hand_stays_open_all_the_way_to_the_answer(self):
        """Whatever a training calls open, the server's answer must not shut the hand: from the training's own file to the command the arm gets."""
        from safetensors.torch import save_file

        for low in (0.0, 0.3, 0.45, 0.5, 0.6, 0.725, 0.9):
            with self.subTest(open=low), tempfile.TemporaryDirectory() as folder:
                root = Path(folder)
                (root / "config.json").write_text("{}")
                save_file({"w": server.torch.zeros(3)}, root / "model.safetensors")
                save_file({"action.min": server.torch.tensor([0, 0, 0, 0, low, 0]), "action.max": server.torch.ones(6)},
                          root / "policy_postprocessor_step_0_unnormalizer_processor.safetensors")

                def load(policy, device):
                    policy.how, policy.device, policy.post = {}, device, lambda action: action
                    policy.model = SimpleNamespace(config=SimpleNamespace(normalization_mapping={"ACTION": "MIN_MAX"}))

                with patch.object(server.Policy, "load", load):
                    policy = server.Policy(root, "cpu", "diffusion", "panda", "drawer")
                said = [policy.command(server.torch.tensor([0.5, 0, 0.1, 0, grip, 0.3]), "a", 1.0, 0)["grip"] for grip in (low, low + 0.02, 1.0)]
                self.assertLessEqual(max(said[:2]), low + 1e-6, "an open hand was told to close")
                self.assertEqual(said[2], 1)

    def test_smolvla_uses_training_width(self):
        from safetensors.torch import save_file

        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            step = dict(registry_name="normalizer_processor", state_file="stats.safetensors")
            (root / "policy_preprocessor.json").write_text(json.dumps(dict(steps=[step])))
            save_file({"observation.state.mean": server.torch.zeros(12)}, root / "stats.safetensors")
            cfg = SimpleNamespace(type="smolvla", input_features={"observation.state": SimpleNamespace(shape=(6,))})
            self.assertEqual(server.state_size(root, cfg), 12)

    def test_readings(self):
        data = dict(job="Put the block in the tray", t=0, seed=3, state=[0] * 11, png={"wrist": "photo"})
        cameras = {"wrist": "observation.images.wrist"}
        with patch.object(server, "image_tensor", return_value="pixels"):
            batch = server.observation(data, cameras, 11)
            self.assertEqual(batch["observation.state"].shape, (11,))
            self.assertEqual(batch["observation.images.wrist"], "pixels")
            for bad in (dict(state=[0] * 12), dict(png={"top": "photo"}), dict(seen={})):
                with self.assertRaises(ValueError):
                    server.observation({**data, **bad}, cameras, 11)

    def test_what_was_asked(self):
        """The asked opening joins the readings for weights trained with it and is left out for the others."""
        data = dict(job="Open the drawer", t=0, state=[1.0] * 12, told=[0.13], png={"top": "photo"})
        cameras = {"top": "observation.images.top"}
        with patch.object(server, "image_tensor", return_value="pixels"):
            with_it = server.observation(data, cameras, 13)["observation.state"]
            self.assertEqual(with_it.shape, (13,))
            self.assertAlmostEqual(float(with_it[-1]), 0.13)
            without = server.observation(data, cameras, 12)["observation.state"]
            self.assertEqual(without.tolist(), [1.0] * 12)
            for bad in (dict(told=[0.13, 0.2]), dict(told=[float("nan")]), dict(told="0.13"), dict(told=[True])):
                with self.assertRaises(ValueError):
                    server.observation({**data, **bad}, cameras, 13 if bad["told"] != [0.13, 0.2] else 15)
