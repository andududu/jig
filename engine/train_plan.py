"""What training a model that works from camera pictures would take, from our own runs. Rough: every number is rounded, and another computer differs.

plan("tray", "panda") gives one training per model, as alternatives; plan("tray", "panda", 400) for another number of recorded runs, which changes
the time for filming only. Nothing is started, and no success is predicted.
"""
import json
from pathlib import Path

ROUGH = "Rough figures from our own runs, yours will differ."


def plan(task, body, runs=None):
    if not all(isinstance(key, str) and key for key in (task, body)):
        raise ValueError("Choose a job and a robot.")
    if runs is not None and (type(runs) is not int or runs <= 0):
        raise ValueError("Choose a positive whole number of successful recordings.")
    data = json.loads(Path(__file__).with_name("train_plans.json").read_text())
    models = {}
    for key, recipe in data["recipes"].get(f"{task}-{body}", {}).items():
        recording = data["recordings"][recipe["dataset"]]
        count = recording["runs"] if runs is None else runs
        filming = count * recording["seconds_per_run"] / 60
        models[key] = dict(recipe, recording=recording, runs=count, filming_minutes=filming, training_minutes=recipe["training_hours"] and 60 * recipe["training_hours"])
    return dict(task=task, body=body, models=models, rough=ROUGH)
