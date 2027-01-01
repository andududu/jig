"""Make a PNG beside a LeRobot dataset. Each row follows one attempt from the top camera.

    python -m engine.picture_look tray-panda-knocks
"""
import argparse
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw


def sheet(dataset):
    """Six evenly spaced frames in each of up to ten evenly spaced episodes."""
    episodes = np.linspace(0, dataset.num_episodes - 1, min(10, dataset.num_episodes)).round().astype(int)
    key = "observation.images.top"
    h, w, _ = dataset.features[key]["shape"]
    margin, gap = 50, 4
    image = Image.new("RGB", (margin + 6 * (w + gap), len(episodes) * (h + gap) + gap), "#18212b")
    labels = ImageDraw.Draw(image)
    for row, index in enumerate(episodes):
        episode = dataset.meta.episodes[int(index)]
        first, end = episode["dataset_from_index"], episode["dataset_to_index"]
        y = gap + row * (h + gap)
        labels.text((margin // 2, y + h // 2), f"#{index}", anchor="mm", fill="white", font_size=15)
        for col, frame in enumerate(np.linspace(first, end - 1, 6).round().astype(int)):
            rgb = dataset[int(frame)][key].permute(1, 2, 0).numpy()
            tile = Image.fromarray(np.rint(rgb * 255).astype(np.uint8))
            image.paste(tile, (margin + col * (w + gap), y))
    return image


def preview(folder):
    from lerobot.datasets import LeRobotDataset

    dataset = LeRobotDataset("local/engine", root=folder, video_backend="pyav")
    path = folder.with_name(folder.name + ".png")
    sheet(dataset).save(path)
    return path


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("folder", type=Path)
    print(preview(parser.parse_args().folder))
