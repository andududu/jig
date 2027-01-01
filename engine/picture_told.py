"""What a picture model is told besides its pictures and the arm's own readings.

Some jobs have a goal nobody can see. How far the drawer should open is a setting of the job: it is not in the
picture, so a model that only looks can learn one opening at best. Such a model gets that number as one more
reading beside the joint positions, in training and in use. It is what the operator asks for. It is never a
measured position of anything on the table, which a picture model must not get.

    python -m engine.picture_told <recorded set> <new folder>

copies a set made by engine.picture_starts and adds the job's asked numbers to every frame's readings. Each
recording's own settings (meta/starts.json) say what was asked. Nothing else in the set changes.
"""
import json
import shutil
import sys
from pathlib import Path

# job: (name in the dataset, the job's setting, factor that turns the setting into metres, middle of the recorded range)
TOLD = {"drawer": (("asked_open", "open", 0.001, 100),)}
KEY = "observation.state"


def names(job):
    return [entry[0] for entry in TOLD.get(job, ())]


def numbers(job, settings):
    """The asked numbers for one run, in the order the dataset holds them."""
    return [float(settings[setting]) * factor for _, setting, factor, _ in TOLD.get(job, ())]


def mirrored(job, settings):
    """The wrong numbers for a check: each mirrored around the middle of what was recorded (asked 130 mm, told 70)."""
    return [(2 * middle - float(settings[setting])) * factor for _, setting, factor, middle in TOLD.get(job, ())]


def add(source, output):
    """Copy a recorded set, appending what was asked to every frame's readings. Returns how many numbers were added."""
    import numpy as np
    import pyarrow as pa
    import pyarrow.parquet as pq

    source, output = Path(source), Path(output)
    starts = json.loads((source / "meta/starts.json").read_text())["episodes"]
    jobs = {e["config"]["task"] for e in starts}
    if len(jobs) != 1:
        raise SystemExit("This set mixes jobs; add what was asked to one job at a time.")
    job, = jobs
    extra = names(job)
    if not extra:
        raise SystemExit(f"Nothing is asked in the {job} job that the pictures don't show.")
    info = json.loads((source / "meta/info.json").read_text())
    if set(extra) & set(info["features"][KEY]["names"]):
        raise SystemExit("This set already holds what was asked.")
    asked = {e["episode_index"]: numbers(job, e["config"]["settings"]) for e in starts}
    shutil.copytree(source, output)

    every = []
    for file in sorted((output / "data").rglob("*.parquet")):
        table = pq.read_table(file)
        old = np.stack(table.column(KEY).to_numpy(zero_copy_only=False)).astype("float32")
        told = np.array([asked[e] for e in table.column("episode_index").to_pylist()], dtype="float32")
        new = np.hstack([old, told])
        every.append(new)
        width = new.shape[1]
        column = pa.FixedSizeListArray.from_arrays(pa.array(new.reshape(-1), type=pa.float32()), width)
        meta = dict(table.schema.metadata or {})
        if b"huggingface" in meta:      # the datasets library keeps the width here too
            hf = json.loads(meta[b"huggingface"])
            hf["info"]["features"][KEY]["length"] = width
            meta[b"huggingface"] = json.dumps(hf).encode()
        index = table.schema.get_field_index(KEY)
        table = table.set_column(index, pa.field(KEY, column.type), column).replace_schema_metadata(meta)
        pq.write_table(table, file)
    frames = np.vstack(every)[:, -len(extra):].astype("float64")

    info["features"][KEY]["shape"] = [width]
    info["features"][KEY]["names"] = [*info["features"][KEY]["names"], *extra]
    (output / "meta/info.json").write_text(json.dumps(info, indent=4))

    whole = dict(min=frames.min(0), max=frames.max(0), mean=frames.mean(0), std=frames.std(0),
                 **{f"q{q:02d}": np.quantile(frames, q / 100, axis=0) for q in (1, 10, 50, 90, 99)})
    stats = json.loads((output / "meta/stats.json").read_text())
    for name, value in whole.items():
        stats[KEY][name] = [*stats[KEY][name], *value.tolist()]
    (output / "meta/stats.json").write_text(json.dumps(stats, indent=4))

    for file in sorted((output / "meta/episodes").rglob("*.parquet")):     # one value a recording: it never changes within one
        table = pq.read_table(file)
        episodes = table.column("episode_index").to_pylist()
        for name in whole:
            column = f"stats/{KEY}/{name}"
            add_on = [[0.0] * len(extra) if name == "std" else asked[e] for e in episodes]
            rows = [[*row, *more] for row, more in zip(table.column(column).to_pylist(), add_on)]
            table = table.set_column(table.schema.get_field_index(column), column, pa.array(rows, type=pa.list_(pa.float64())))
        pq.write_table(table, file)
    return len(extra)


if __name__ == "__main__":
    if len(sys.argv) != 3:
        raise SystemExit(__doc__)
    count = add(*sys.argv[1:])
    print(f"Added {count} asked number{'s' if count != 1 else ''} to every frame's readings in {sys.argv[2]}")
