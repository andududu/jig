"""A stateful Jig controller. Run this file beside weights.npz and example.json."""
import json
from pathlib import Path

import numpy as np


class Brain:
    def __init__(self, weights):
        with np.load(weights, allow_pickle=False) as model:
            if int(model.get("version", 1)) not in (1, 2, 3):
                raise ValueError("Unknown version of this trained brain.")
            self.net = dict(model)
        self.names = self.net["names"].tolist()
        self.previous, self.age, self.ticks, self.done = np.zeros(self.net["actions"].shape[1] - 2), 0, 0, False
        self.most = 0.0       # the largest tilt asked for so far; only a job that tilts the hand is told

    def move(self, hand, seen):
        """Return the hand commands (six, or seven for a job that tilts the hand) and a stop flag. Create a fresh Brain for each attempt."""
        if sorted(seen) != self.names:
            raise ValueError(f"Expected the positions of {self.names}")
        if not self.done:
            m = self.net
            points = np.asarray([hand, *(seen[k] for k in self.names)], dtype=float)
            if points.shape != (1 + len(self.names), 3) or not np.isfinite(points).all():
                raise ValueError("Give three finite coordinates in metres for each point.")
            error = self.previous[:3] - points[0]
            distance = np.linalg.norm(error[None], axis=1)
            x = np.concatenate([points.ravel(), self.previous, [self.age], error, np.log1p(1000 * distance)])
            if len(self.previous) == 7:
                self.most = max(self.most, abs(self.previous[6]))
                x = np.append(x, self.most)
            x = ((x - m["mean"]) / m["scale"]).astype(np.float32)
            for i in range(3):
                x = np.einsum("i,ij->j", x, m[f"w{i}"]) + m[f"b{i}"]
                if i < 2:
                    x = np.maximum(0, x)
            anchor, dx, dy, z, yaw, grip, speed, *tilt, stop = m["actions"][np.argmax(x)]
            xy = points[int(anchor), :2] + [dx, dy]
            command = np.array([*xy, z, yaw, grip, speed, *tilt])
            self.age = 1 if np.max(np.abs(command - self.previous)) > .01 else self.age + 1
            self.previous = command
            self.ticks += 1
            self.done = bool(stop or self.ticks >= m["limit"])
        return dict(zip(("x_m", "y_m", "z_m", "yaw_rad", "grip", "speed_m_s", "tilt_rad"), self.previous.tolist()),
                    done=self.done)


if __name__ == "__main__":
    folder = Path(__file__).resolve().parent
    brain = Brain(folder / "weights.npz")
    example = json.loads((folder / "example.json").read_text())
    print(json.dumps(brain.move(**example), indent=2))
