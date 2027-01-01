"""Local LeRobot 0.7.0 inference. Run python -m engine.model_server WEIGHTS [4977].

Put saved models in KIND/TASK-BODY/ (e.g. diffusion/tray-ur5e/). A flat KIND/ means tray-panda.
Another training for the same pair goes beside it as KIND/TASK-BODY@NAME/ (diffusion/tray-panda@wide44/). A job file asks for
it with `training: wide44`; without that line it gets the one without a name.
POST /KIND with task and body keys. Only old clients that omit both default to tray-panda.
ENGINE_SMOLVLA_STEPS (or _ACT_, _DIFFUSION_) sets how many commands a model carries out before it looks again.
ENGINE_DIFFUSION_DENOISE=10 runs Diffusion Policy with the fast sampler, 10 denoising steps a look instead of its trained 100.
GET /models lists loaded pairs, each with a fingerprint of its files and how it is run. GET /KIND/TASK-BODY/cameras lists their views.
For offline SmolVLA set ENGINE_SMOL_PROCESSOR to the SmolVLM processor folder.
"""
import argparse
import base64
import copy
import hashlib
import io
import json
import logging
import math
import os
import re
import time
from collections import OrderedDict
from http.server import BaseHTTPRequestHandler, HTTPServer
from pathlib import Path

import numpy as np
import torch
from PIL import Image
from safetensors import safe_open
from lerobot.configs.policies import PreTrainedConfig
from lerobot.policies.factory import get_policy_class, make_pre_post_processors

from . import picture_plan
from .picture_told import names as told_names
from .views import checkpoint_cameras

KINDS = ("act", "diffusion", "smolvla", "xvla")
LOG = logging.getLogger("picture-models")


def image_tensor(url):
    prefix = "data:image/png;base64,"
    if not isinstance(url, str) or not url.startswith(prefix):
        raise ValueError("Expected a PNG")
    with Image.open(io.BytesIO(base64.b64decode(url[len(prefix):], validate=True)), formats=["PNG"]) as im:
        if im.size != (320, 240) or im.mode != "RGB":
            raise ValueError("Expected a 320 by 240 RGB picture")
        return torch.from_numpy(np.array(im)).permute(2, 0, 1).float() / 255


def camera_inputs(folder, cfg):
    # Different releases save the training aliases in either or both places.
    training = folder / "train_config.json"
    aliases = json.loads(training.read_text()).get("rename_map", {}) if training.exists() else {}
    if not aliases:
        processor = json.loads((folder / "policy_preprocessor.json").read_text())
        for step in processor["steps"]:
            if step.get("registry_name") == "rename_observations_processor":
                aliases = step["config"].get("rename_map", {})
                break
    return checkpoint_cameras(cfg.image_features, aliases, cfg.type)


def state_size(folder, cfg):
    # SmolVLA keeps the base model's six inputs in config.json after fine-tuning.
    # The saved normalizer has one mean per actual reading in the demonstrations.
    if cfg.type == "smolvla":
        processor = json.loads((folder / "policy_preprocessor.json").read_text())
        for step in processor["steps"]:
            if step["registry_name"] == "normalizer_processor" and "state_file" in step:
                with safe_open(folder / step["state_file"], framework="pt", device="cpu") as state:
                    return state.get_tensor("observation.state.mean").numel()
    size, = cfg.input_features["observation.state"].shape
    return size


def observation(data, cameras, readings):
    if not isinstance(data, dict) or set(data) - {"seed", "told"} != {"t", "job", "state", "png"}:
        raise ValueError("Unexpected readings")
    if type(data.get("seed", 0)) is not int or not 0 <= data.get("seed", 0) < 10 ** 6:
        raise ValueError("Expected a whole-number seed")
    state, job, t, told = data["state"], data["job"], data["t"], data.get("told", [])
    if not isinstance(job, str) or not isinstance(state, list) or not isinstance(told, list):
        raise ValueError(f"Expected task text and {readings} readings")
    # What the operator asked for (engine/picture_told.py) joins the readings for weights trained with it.
    # Weights trained without it never see it.
    if len(state) + len(told) == readings:
        state = state + told
    if len(state) != readings:
        raise ValueError(f"Expected task text and {readings} readings")
    if any(type(x) not in (int, float) or not math.isfinite(x) for x in [t, *state, *told]) or t < 0:
        raise ValueError("Expected finite readings")
    if not isinstance(data["png"], dict) or data["png"].keys() != cameras.keys():
        raise ValueError("Camera names do not match the checkpoint")
    batch = {"task": job, "observation.state": torch.tensor(state, dtype=torch.float32)}
    for camera, key in cameras.items():
        batch[key] = image_tensor(data["png"][camera])
    return batch


def which(folder):
    """What tells one training from another: a fingerprint over every file the model is loaded from, and the lowest and
    highest height it can ask the hand to go to. The network gives numbers from -1 to 1 and a small file beside it
    stretches them to metres, so two models with the same network can still reach differently far down."""
    total = hashlib.sha256()
    for path in sorted(p for p in folder.iterdir() if p.suffix in (".safetensors", ".json") and p.name != "train_config.json"):
        total.update(path.name.encode())
        with open(path, "rb") as f:
            while part := f.read(1 << 22):
                total.update(part)
    out = dict(files=total.hexdigest()[:12])
    for path in folder.glob("policy_postprocessor*.safetensors"):
        with safe_open(path, framework="pt", device="cpu") as state:
            if {"action.min", "action.max"} <= set(state.keys()):
                out["height_mm"] = [round(1000 * float(state.get_tensor(f"action.{end}")[2]), 1) for end in ("min", "max")]
    return out


def grips(folder):
    """The two grips a training knows, open and closed. A hand that has little room, as at the drawer's black handle, never opens
    further than 0.725, and a fixed line at 0.5 would call that closed. None for a training that opens further than half."""
    for path in folder.glob("policy_postprocessor*.safetensors"):
        with safe_open(path, framework="pt", device="cpu") as state:
            if {"action.min", "action.max"} <= set(state.keys()):
                low, high = (float(state.get_tensor(f"action.{end}")[4]) for end in ("min", "max"))
                return (low, high) if 0.5 <= low < high else None
    return None


def grip_command(grip, two=None):
    """What the hand is told, from the number the model gave."""
    if two is None:
        return int(grip >= 0.5)
    return two[1] if grip >= sum(two) / 2 else two[0]


class Policy:
    def __init__(self, folder, device, kind, body, job=None):
        self.folder, self.name, self.body, self.job = folder, kind, body, job
        self.attempts = OrderedDict()
        self.grips = grips(folder)
        self.load(device)
        self.what = dict(which(folder), **self.how)
        if kind == "xvla" and self.model.config.normalization_mapping["ACTION"] != "MIN_MAX":
            self.what.pop("height_mm", None)  # Recorded extremes don't limit a mean/std prediction.

    def load(self, device):
        cfg = PreTrainedConfig.from_pretrained(self.folder, cli_overrides=["--device=cpu"], local_files_only=True)
        if cfg.type != self.name or cfg.env_state_feature or cfg.action_feature.shape != (6,):
            raise ValueError("Expected a matching six-action policy without object readings")
        self.readings = state_size(self.folder, cfg)
        expected = {"panda": 12, "ur5e": 11}.get(self.body)
        # Weights for a job with a goal no picture shows may have been trained with that goal as extra readings
        # (engine/picture_told.py): the drawer's asked opening.
        asked = len(told_names(self.job)) if self.job else 0
        if expected and self.readings not in (expected, expected + asked):
            raise ValueError(f"{self.body} needs {expected} readings, this checkpoint expects {self.readings}")
        self.told = self.readings - expected if expected else 0
        # How these weights are to be run, chosen when they were scored: a run.json beside them, for example
        # {"look_every": 4, "denoise": 10}. The environment can still override it.
        how = json.loads((self.folder / "run.json").read_text()) if (self.folder / "run.json").exists() else {}
        steps = os.getenv(f"ENGINE_{self.name.upper()}_STEPS") or how.get("look_every")
        looks = os.getenv(f"ENGINE_{self.name.upper()}_DENOISE") or how.get("denoise")
        if steps:
            cfg.n_action_steps = int(steps)     # how many commands it carries out before it looks again
        if cfg.type == "xvla":
            cfg.num_denoising_steps = int(looks or cfg.num_denoising_steps)
        elif looks:                             # the fast sampler with that many denoising steps a look
            cfg.noise_scheduler_type, cfg.num_inference_steps = "DDIM", int(looks)
        self.how = dict(look_every=cfg.n_action_steps, denoise=getattr(cfg, "num_denoising_steps", None) or
                        getattr(cfg, "num_inference_steps", None) or getattr(cfg, "num_train_timesteps", None))
        self.cameras = camera_inputs(self.folder, cfg)
        if self.name == "smolvla":
            cfg.load_vlm_weights = False  # model.safetensors contains the whole policy
            if path := os.getenv("ENGINE_SMOL_PROCESSOR"):
                cfg.vlm_model_name = path
        else:
            cfg.pretrained_backbone_weights = None
        model = get_policy_class(cfg.type).from_pretrained(self.folder, config=cfg, local_files_only=True, strict=True)
        cfg.device = device
        self.model = model.to(device).eval()
        self.pre, self.post = make_pre_post_processors(
            cfg, pretrained_path=self.folder,
            preprocessor_overrides={"device_processor": {"device": device}},
            postprocessor_overrides={"device_processor": {"device": "cpu"}},
        )
        self.device = device
        self.attempts.clear()
        LOG.info("%s on %s, %d parameters, looks again every %s commands, %s denoising steps a look%s", self.name, device,
                 sum(p.numel() for p in model.parameters()), self.how["look_every"], self.how["denoise"] or "its own",
                 ", is told what the job asks for" if self.told else "")

    @torch.inference_mode()
    def predict(self, data, attempt):
        plan = isinstance(data, dict) and "plan" in data
        if plan:
            data = data.copy()
            if data.pop("plan") is not True or self.name not in picture_plan.KINDS:
                raise ValueError("Expected a plan request for a supported model")
        batch = observation(data, self.cameras, self.readings)
        t = data["t"]
        if t == 0:
            # Share the network, not the per-run action and camera queues.
            model = copy.copy(self.model)
            model.reset()
            self.attempts[attempt] = model
            model.dice = data.get("seed", 0)       # the run's own seed, sent with the first request of an attempt
            if len(self.attempts) > 16:
                self.attempts.popitem(last=False)
        if attempt not in self.attempts:
            raise ValueError("Start an attempt at zero")
        self.attempts.move_to_end(attempt)
        start = time.perf_counter()
        # Models that start from random noise draw it from the run's seed and the moment, so the same run comes out
        # the same again whatever else the server is answering in between.
        torch.manual_seed(self.attempts[attempt].dice * 1009 + round(t * 10))
        action = self.attempts[attempt].select_action(self.pre(batch))
        if plan:
            return picture_plan.planned(self, attempt, action, t, start)
        return self.command(action, attempt, t, start)

    def command(self, action, attempt, t, start):
        result = self.post(action).reshape(-1)
        if result.numel() != 6 or not torch.isfinite(result).all():
            raise RuntimeError("Invalid policy output")
        x, y, z, yaw, grip, speed = result.tolist()
        LOG.info("%s %s t=%.1f prediction %.1f ms", self.name, self.device, t, 1000 * (time.perf_counter() - start))
        done = t >= 8
        if done:
            del self.attempts[attempt]
        return dict(pos=[x, y, z], yaw=yaw, grip=grip_command(grip, self.grips), speed=max(0, speed), done=done)

    def act(self, data, attempt):
        try:
            return self.predict(data, attempt)
        except (RuntimeError, NotImplementedError):
            if self.device != "mps":
                raise
            LOG.exception("%s cannot predict on MPS, switching to CPU", self.name)
            self.load("cpu")
            return self.predict(data, attempt)


class Handler(BaseHTTPRequestHandler):
    timeout = 5

    def log_message(self, *args):
        pass

    def reply(self, data, status=200):
        body = json.dumps(data, allow_nan=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def lookup(self, kind, pair):
        policy = self.server.policies.get((kind, pair))
        if policy is None:
            self.reply({"error": f"No {kind} weights are loaded for {pair}."}, 404)
        return policy

    def do_GET(self):
        if self.path == "/models":
            return self.reply([dict(kind=k, pair=p, **getattr(policy, "what", {})) for (k, p), policy in self.server.policies.items()])
        match = re.fullmatch(r"/(\w+)(?:/(\w+-\w+(?:@[\w.-]+)?))?/cameras", self.path)
        if not match:
            return self.send_error(404)
        policy = self.lookup(match[1], match[2] or "tray-panda")
        if policy:
            self.reply(list(policy.cameras))

    def do_POST(self):
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 1500000 or self.headers.get_content_type() != "application/json":
                return self.send_error(400)
            data = json.loads(self.rfile.read(size))
            if not isinstance(data, dict):
                return self.send_error(400)
            pair = "tray-panda"
            if "task" in data or "body" in data:
                task, arm = data.pop("task"), data.pop("body")
                if not all(isinstance(k, str) and re.fullmatch(r"\w+", k) for k in (task, arm)):
                    return self.send_error(400)
                pair = f"{task}-{arm}"
            if name := data.pop("training", None):
                if not isinstance(name, str) or not re.fullmatch(r"[\w.-]+", name):
                    return self.send_error(400)
                pair += f"@{name}"
            policy = self.lookup(self.path.removeprefix("/"), pair)
            if policy is None:
                return
            command = policy.act(data, self.headers.get("X-Attempt", "default"))
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            LOG.exception("Invalid request or model settings")
            return self.send_error(400)
        except Exception:
            LOG.exception("Prediction failed")
            return self.send_error(500)
        self.reply(command)


def checkpoints(root):
    """Named checkpoints take precedence over the old flat layout."""
    for kind in KINDS:
        parent = root / kind
        if not parent.is_dir():
            continue
        folders = {p.name: p for p in sorted(parent.iterdir())
                   if re.fullmatch(r"\w+-\w+(@[\w.-]+)?", p.name) and (p / "config.json").is_file()}
        if (parent / "config.json").is_file():
            folders.setdefault("tray-panda", parent)
        for pair, folder in folders.items():
            yield kind, pair, folder


def load_policies(root, device):
    policies = {}
    for kind, pair, folder in checkpoints(root):
        task, body = pair.split("@")[0].split("-")
        try:
            try:
                policies[kind, pair] = Policy(folder, device, kind, body, task)
            except (RuntimeError, NotImplementedError):
                if device != "mps":
                    raise
                LOG.exception("Retrying %s on CPU", folder)
                policies[kind, pair] = Policy(folder, "cpu", kind, body, task)
        except Exception:
            LOG.exception("Cannot load %s", folder)
    return policies


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("weights", type=Path)
    parser.add_argument("port", type=int, nargs="?", default=4977)
    args = parser.parse_args()
    logging.basicConfig(level=logging.INFO, force=True, format="%(asctime)s %(message)s")
    torch.set_num_threads(1)
    torch.set_num_interop_threads(1)
    device = "cuda" if torch.cuda.is_available() else "mps" if torch.backends.mps.is_available() else "cpu"
    with HTTPServer(("127.0.0.1", args.port), Handler) as server:
        server.policies = load_policies(args.weights, device)
        LOG.info("Listening on 127.0.0.1:%d with %s", args.port, list(server.policies))
        server.serve_forever()


if __name__ == "__main__":
    main()
