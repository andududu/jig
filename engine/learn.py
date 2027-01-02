"""Record successful Panda tray demonstrations, fit policies and score fresh runs."""
import argparse
import json

import numpy as np

from .brains.learned import MIXED, WEIGHTS, Learned, changed, features
from .record import episode
from .run import run
from .starts import FINAL, TRAIN, MIXED_FINAL, MIXED_TRAIN, config, mixed_config

SIZES = (10, 50, 200)


LEARNS_FROM = ("names", "hand", "seen", "command", "done", "tilt")      # what of a recording is read here


def every_pair(episodes):
    """pairs() of several recordings of one job. Whether the hand tilts is asked once for all of them: one that ends before it does still gets the same columns as the rest."""
    tilts = any(np.any(e.get("tilt", 0)) for e in episodes)
    return [pairs(e, tilts) for e in episodes]


def pairs(e, tilts=None):
    order = np.argsort(e["names"])
    points = np.concatenate((e["hand"][:, None], e["seen"][:, order]), axis=1)
    command = e["command"]
    # Only a job whose script leans the hand gets the tilt, as a seventh number. Every other brain stays as it was, number for number.
    if np.any(e.get("tilt", 0)) if tilts is None else tilts:
        command = np.column_stack((command, np.broadcast_to(e.get("tilt", 0), len(command))))
    previous = np.vstack((np.zeros(command.shape[1]), command[:-1]))
    ticks = np.arange(len(command))
    new = changed(command, previous)
    age = ticks - np.maximum.accumulate(np.r_[0, (ticks * new)[:-1]])
    inputs = features(points, previous, age)
    if command.shape[1] == 7:       # the largest tilt asked for so far: without it nothing tells "before pouring" from "after"
        inputs = np.column_stack((inputs, np.maximum.accumulate(np.abs(previous[:, 6]))))

    # Express each horizontal target as a small offset from the nearest
    # visible point or the hand. Learn those offsets from the examples.
    delta = command[:, None, :2] - points[:, :, :2]
    anchor = np.argmin(np.linalg.norm(delta, axis=2), axis=1)
    actions = np.column_stack((anchor, delta[ticks, anchor], command[:, 2:], e["done"]))
    return inputs, actions, new, sorted(e["names"])


def fit(examples, folder):
    import torch
    from torch import nn

    torch.set_num_threads(1)
    torch.manual_seed(4971)
    inputs, actions, new, names = zip(*examples)
    x, a = np.vstack(inputs), np.vstack(actions)
    if a.shape[1] != 8:
        raise ValueError("This trainer is for jobs that keep the hand upright. engine.train.fit takes the tilt too.")
    mean, scale = x.mean(0), x.std(0).clip(min=.01)
    x = torch.tensor((x - mean) / scale, dtype=torch.float32)

    # Classify commands jointly to avoid averaging open and closed grips.
    # Group by anchor, centimetre of height, yaw, grip, speed and done.
    labels = np.round(a[:, [0, 3, 4, 5, 6, 7]], 2)
    _, ids = np.unique(labels, axis=0, return_inverse=True)
    actions = np.array([a[ids == i].mean(0) for i in range(ids.max() + 1)])
    y = torch.tensor(ids, dtype=torch.long)
    net = nn.Sequential(nn.Linear(x.shape[1], 64), nn.ReLU(), nn.Linear(64, 64),
                        nn.ReLU(), nn.Linear(64, len(actions)))
    optimizer = torch.optim.Adam(net.parameters(), lr=.003)
    # Give rare command changes more weight without adding demonstrations.
    transitions = torch.tensor(np.flatnonzero(np.concatenate(new)))
    for _ in range(1800):
        batch = torch.cat((torch.randint(len(x), (224,)), transitions[torch.randint(len(transitions), (32,))]))
        loss = nn.functional.cross_entropy(net(x[batch]), y[batch])
        optimizer.zero_grad()
        loss.backward()
        optimizer.step()

    key = f"learned{len(examples)}"
    weights = {}
    for i, layer in enumerate(net[::2]):
        weights[f"w{i}"] = layer.weight.detach().numpy().T
        weights[f"b{i}"] = layer.bias.detach().numpy()
    folder.mkdir(parents=True, exist_ok=True)
    np.savez_compressed(folder / f"{key}.npz", **weights, names=names[0], mean=mean,
                        scale=scale, actions=actions, limit=2 * max(map(len, inputs)))
    return key


def train(starts, make_case, folder):
    examples, keys = [], []
    for attempts, start in enumerate(starts, 1):
        e = episode(make_case("watch", start))
        if not e["result"]["passed"]:
            continue
        examples.append(pairs(e))
        if len(examples) in SIZES:
            keys.append(fit(examples, folder))
            print(f"Fitted {keys[-1]} after {attempts} teacher attempts", flush=True)
        if len(examples) == max(SIZES):
            return keys, attempts
    raise RuntimeError("Too few successful training attempts")


def compare(mixed):
    starts, test, make_case, folder = ((MIXED_TRAIN, MIXED_FINAL, mixed_config, MIXED) if mixed
                                       else (TRAIN, FINAL, config, WEIGHTS))
    setting = "mixed" if mixed else "shift"
    print(f"Panda tray ({setting})", flush=True)
    keys, attempts = train(starts, make_case, folder)
    rows = []
    print(f"Brain          Examples   Passed out of {len(test)}")
    original = Learned.folder
    try:
        Learned.folder = folder
        for key, count in [*zip(keys, SIZES), ("watch", None)]:
            passed = sum(run(make_case(key, start), record=False)["passed"] for start in test)
            rows.append(dict(brain=key, examples=count, passed=passed))
            print(f"{key:14} {count or 'teacher':>8}   {passed:>2}", flush=True)
    finally:
        Learned.folder = original
    report = dict(body="panda", task="tray", setting=setting, training_attempts=attempts,
                  starts=len(test), rows=rows)
    (folder / "scores.json").write_text(json.dumps(report, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--only", choices=["shift", "mixed"], help="Run just one comparison")
    only = parser.parse_args().only
    if only != "mixed":
        compare(False)
    if only != "shift":
        compare(True)
