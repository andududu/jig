"""Offline timing probe for the ALOHA SmolVLA checkpoint and matching local processor."""
import sys
import time
from pathlib import Path

import numpy as np
import torch
from lerobot.configs.types import PolicyFeature, FeatureType
from lerobot.policies.smolvla.configuration_smolvla import SmolVLAConfig
from lerobot.policies.smolvla.modeling_smolvla import SmolVLAPolicy
from lerobot.utils.constants import ACTION, OBS_LANGUAGE_TOKENS, OBS_LANGUAGE_ATTENTION_MASK, OBS_STATE
from safetensors.torch import load_model
from transformers import AutoTokenizer

from engine.record import episode
from engine.tasks import TASKS


def probe(weights, processor):
    torch.set_num_threads(1)
    torch.manual_seed(4975)
    cfg = SmolVLAConfig.from_pretrained(weights, cli_overrides=["--device=cpu"])
    cfg.vlm_model_name = str(processor)
    cfg.train_expert_only = cfg.freeze_vision_encoder = True
    cfg.train_state_proj = True
    cfg.input_features[OBS_STATE] = PolicyFeature(FeatureType.STATE, (10,))
    cfg.output_features[ACTION] = PolicyFeature(FeatureType.ACTION, (6,))
    top = "observation.images.top"
    cfg.input_features[top] = PolicyFeature(FeatureType.VISUAL, (3, 240, 320))
    model = SmolVLAPolicy(cfg)
    load_model(model, weights / "model.safetensors", strict=True)
    tokenizer = AutoTokenizer.from_pretrained(processor, local_files_only=True)
    tokens = tokenizer([TASKS["tray"].name + "\n"], max_length=cfg.tokenizer_max_length,
                       padding="max_length", truncation=True, return_tensors="pt")
    e = episode(dict(body="panda", task="tray", brain="watch", settings=dict(shift=0)), cameras=("top",))
    assert e["names"] == ["block", "tray"] and e["result"]["passed"]
    x = np.c_[e["t"], e["hand"], e["seen"].reshape(-1, 6)][::5]
    y = e["command"][::5]
    def scale(a):
        return torch.tensor((a - a.mean(0)) / a.std(0).clip(min=0.001), dtype=torch.float32)
    batch = {top: torch.from_numpy(e["photos"]["top"][:1]).permute(0, 3, 1, 2).float()/255,
             OBS_STATE: scale(x)[:1], OBS_LANGUAGE_TOKENS: tokens.input_ids,
             OBS_LANGUAGE_ATTENTION_MASK: tokens.attention_mask.bool()}
    model.eval()
    start = time.perf_counter()
    with torch.inference_mode():
        pred = model.predict_action_chunk(batch)
    assert torch.isfinite(pred).all()
    print("prediction", pred.shape, time.perf_counter()-start, flush=True)
    model.train()
    opt = torch.optim.AdamW([p for p in model.parameters() if p.requires_grad], lr=1e-5)
    batch[ACTION] = scale(y)[:cfg.chunk_size].unsqueeze(0)
    for _ in range(4):
        start = time.perf_counter()
        opt.zero_grad()
        loss, _ = model(batch)
        loss.backward()
        opt.step()
        print("one update", loss.item(), time.perf_counter()-start, flush=True)


if __name__ == "__main__":
    probe(Path(sys.argv[1]), Path(sys.argv[2]))
