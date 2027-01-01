"""Print the training settings for a weights record from a dataset's meta/starts.json."""
import argparse
import json
from pathlib import Path


def ranges(settings):
    """Keep signed distances. A time set on a run without a knock is not a knock time."""
    values = {}
    for row in settings:
        # Before these controls existed, knocks were fixed at 0.6 s and the scene never varied.
        for key, value in ({"knock_at": 0.6, "look": 0} | row).items():
            if key == "knock_at" and not row.get("knock"):
                continue
            values.setdefault(key, []).append(value)
    if not values:
        raise ValueError("No recordings in this set.")
    result = {}
    for key, items in values.items():
        low, high = min(items), max(items)
        result[key] = low if low == high else [low, high]
    return result


def dataset_ranges(folder):
    rows = json.loads((folder / "meta" / "starts.json").read_text())["episodes"]
    return ranges(row["config"]["settings"] for row in rows)


def training_notes(task, training, ignore=()):
    """Compare the job settings locally. They never go into the model's readings.
    ignore: settings this brain never sees at all (a picture model does not read the position sensor)."""
    from .tasks import COMMON

    settings = getattr(task, "s", {})
    differences = {}
    labels = {"shift": "starting shift", "knock": "knock", "knock_at": "knock time",
              "blur": "fixed sensor error", "shake": "sensor noise", "open": "requested opening"}
    for key, label, _, _, _, _, unit in [*task.FIELDS, *COMMON]:
        if key not in training or key not in settings or key == "knock_push" or (key == "knock_at" and (not settings.get("knock") or settings.get("knock_high"))):
            continue
        bounds = training[key]
        low, high = bounds if isinstance(bounds, list) else (bounds, bounds)
        value = settings[key]
        if low <= value <= high or key in ignore:
            continue
        if key in ("blur", "shake") and value <= high:      # a smaller sensor error than it trained with is not unfamiliar
            continue
        if key == "look":
            if not value:       # the plain look is in the middle of the looks it trained on: nothing unfamiliar
                continue
            differences[key] = "the light, colours and cameras vary here but stayed fixed in training"
        else:
            expected = f"{low:g}" if low == high else f"{low:g} to {high:g}"
            name = labels.get(key, label.lower())
            suffix = f" {unit}" if unit else ""
            differences[key] = f"the {name} is {value:g}{suffix} ({expected}{suffix} in training)"
    if settings.get("knock") and settings.get("knock_high") and "knock_at" in training:
        differences["knock_high"] = "the knock comes by the hand's height here and came by the clock in training"
    if settings.get("knock") and "knock" in training and settings.get("knock_push", 0) != training.get("knock_push", 0):      # recordings from before there was a push were all moved aside
        differences["knock_push"] = "the knock is a push here and moved the part aside in training" if settings.get("knock_push") else "the knock moves the part aside here and was a push in training"
    if not differences:
        return []
    *first, sentence = differences.values()
    if first:
        sentence = ", ".join(first) + " and " + sentence
    # A familiar knock can still be on an unfamiliar block. Keep it out of the list of exceptions.
    if settings.get("knock") and "knock" not in differences and differences.keys() & {"mass", "grip"}:
        sentence = f"With a {settings['knock']:g} mm knock, " + sentence
    return [("Outside the training range", sentence[0].upper() + sentence[1:] + ".")]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    args = parser.parse_args()
    print(json.dumps(dataset_ranges(args.folder)))
