"""Train a small, state-only LeRobot ACT policy on simulated tray demonstrations."""
import argparse
import time
from pathlib import Path

import numpy as np

TRAIN = range(-100, 101, 10)
DEV = (-75, -35, 35, 75)
TEST = range(-97, 100, 10)
CHUNK = 5
URL = "http://127.0.0.1:4975/model"


def collect(folder):
    from engine.record import episode
    folder.mkdir(parents=True, exist_ok=True)
    for shift in TRAIN:
        path = folder / f"{shift}.npz"
        if path.exists():
            continue
        e = episode(dict(body="panda", task="tray", brain="watch", settings=dict(shift=shift)))
        print("demonstration", shift, e["result"]["passed"], flush=True)
        if not e["result"]["passed"]:
            raise RuntimeError("Demonstration failed")
        # Match HTTP sampling. Keep a few stationary frames after release.
        seen = e["seen"][:, [e["names"].index(k) for k in ("block", "tray")]]
        x = np.c_[e["t"], e["hand"], seen.reshape(-1, 6)]
        np.savez(path, x=x[::5], y=e["command"][::5])


def policy():
    import torch
    from lerobot.configs.types import FeatureType, PolicyFeature
    from lerobot.policies.act.modeling_act import ACTConfig, ACTPolicy
    from lerobot.utils.constants import ACTION, OBS_ENV_STATE, OBS_STATE
    torch.set_num_threads(1)
    torch.manual_seed(4975)
    config = ACTConfig(
        input_features={OBS_STATE: PolicyFeature(FeatureType.STATE, (4,)),
                        OBS_ENV_STATE: PolicyFeature(FeatureType.ENV, (6,))},
        output_features={ACTION: PolicyFeature(FeatureType.ACTION, (6,))},
        chunk_size=CHUNK, n_action_steps=1, use_vae=False, device="cpu",
        dim_model=64, n_heads=4, dim_feedforward=128, n_encoder_layers=2,
        dropout=0.0, pretrained_backbone_weights=None, push_to_hub=False)
    return ACTPolicy(config)


def inputs(x):
    from lerobot.utils.constants import OBS_STATE, OBS_ENV_STATE
    return {OBS_STATE: x[:, :4], OBS_ENV_STATE: x[:, 4:]}


def train(folder):
    import torch
    collect(folder)
    model = policy()
    start = time.monotonic()
    xs, ys = [], []
    for shift in TRAIN:
        with np.load(folder / f"{shift}.npz") as e:
            xs.append(e["x"][:1-CHUNK])
            ys.append(np.stack([e["y"][i:i+CHUNK] for i in range(len(xs[-1]))]))
    x, y = (torch.tensor(np.concatenate(rows), dtype=torch.float32) for rows in (xs, ys))
    xm, xs = x.mean(0), x.std(0).clamp_min(0.01)
    ym, ys = y.mean((0, 1)), y.std((0, 1)).clamp_min(0.001)
    x, y = (x - xm) / xs, (y - ym) / ys
    opt = torch.optim.AdamW(model.parameters(), lr=0.001)
    schedule = torch.optim.lr_scheduler.CosineAnnealingLR(opt, 2000, eta_min=0.00002)
    model.train()
    for step in range(2000):
        ix = torch.randint(len(x), (32,))
        batch = inputs(x[ix])
        loss, _ = model({**batch, "action": y[ix], "action_is_pad": torch.zeros(32, CHUNK, dtype=torch.bool)})
        opt.zero_grad()
        loss.backward()
        opt.step()
        schedule.step()
        if (step+1) % 500 == 0:
            print(step+1, loss.item(), round(time.monotonic()-start, 2), flush=True)
    torch.save(dict(model=model.state_dict(), xm=xm, xs=xs, ym=ym, ys=ys), folder / "act.pt")


def controller(folder):
    import torch
    model = policy()
    weights = torch.load(folder / "act.pt", map_location="cpu", weights_only=True)
    model.load_state_dict(weights["model"])
    model.eval()

    @torch.inference_mode()
    def act(now):
        seen = now["seen"]
        x = torch.tensor([[now["t"], *now["hand"], *seen["block"], *seen["tray"]]])
        batch = inputs((x - weights["xm"]) / weights["xs"])
        pred = model.predict_action_chunk(batch)[0, 0] * weights["ys"] + weights["ym"]
        x, y, z, yaw, grip, speed = pred.tolist()
        return dict(pos=[x, y, z], yaw=yaw, grip=int(grip >= 0.5), speed=max(0, speed),
                    done=now["t"] >= 8, notes=[["LeRobot ACT", "Trained on simulated tray runs using time and positions."]])
    return act


def score(shifts):
    from engine.run import run
    passed = 0
    for shift in shifts:
        r = run(dict(body="panda", task="tray", brain="remote", told=dict(address=URL), settings=dict(shift=shift)), False)
        print(shift, r["passed"], r["why"], r["checks"][0]["got"], flush=True)
        passed += r["passed"]
    print(f"{passed}/{len(shifts)} passed")


if __name__ == "__main__":
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("mode", choices=("train", "serve", "dev", "test"))
    p.add_argument("folder", type=Path)
    args = p.parse_args()
    if args.mode == "train":
        train(args.folder)
    elif args.mode == "serve":
        from examples.http.tray import act
        from examples.serve import serve
        serve(act, model=controller(args.folder))
    else:
        score(DEV if args.mode == "dev" else TEST)
