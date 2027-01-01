"""One short-lived process per robot operation. No model code or external resources."""
import json
import os
from pathlib import Path
import resource
import sys
import traceback

from .robot_files import package, prepare, is_notice, model_order
from .robots import read, read_bytes, write, check


def work(folder, action, ask):
    key = folder.name
    if action in ("upload", "inspect"):
        files, choices = package(read_bytes(folder / "upload"))
        notices = [k for k in files if is_notice(k)]
        if action == "upload":
            choices.sort(key=lambda xml: model_order(files, xml))
            return dict(files=choices, licences=notices)
        if ask["xml"] not in choices:
            raise ValueError("Choose the robot XML.")
        prepare(folder, files, ask["xml"])
        del files
    from .robot_model import describe, preview, install, run, clean
    if action == "inspect":
        data = dict(describe(folder), name=ask["name"], xml=ask["xml"], licences=notices)
        scene = preview(folder, key, data, {}, first=True)
        write(folder / "model.json", data)
        return dict(data, **scene)
    model = read(folder / "model.json")
    if action in ("pose", "try"):
        conf = install(folder, key, model, ask)
        if action == "pose":
            return dict(preview(folder, key, model, ask), settings=conf["settings"], **check(model, ask, conf))
        return dict(run=run(conf, True))
    settings = read(folder / "saved.json")["settings"]
    install(folder, key, model, settings)
    if action in ("job/read", "job/write"):
        from .job_server import job_request
        return job_request(action.split("/")[1], ask)
    conf = clean(ask)
    if action == "scene":
        from .run import scene
        return scene(conf)
    return dict(run(conf), robot_sources=settings, robot_file=model["xml"])


def main():
    resource.setrlimit(resource.RLIMIT_CPU, (40, 45))
    resource.setrlimit(resource.RLIMIT_FSIZE, (128_000_000, 128_000_000))
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    try:
        answer = work(Path(sys.argv[1]), sys.argv[2], json.load(sys.stdin))
        print(json.dumps(answer, allow_nan=False))
    except (RuntimeError, ValueError) as exc:
        traceback.print_exc(limit=3)
        message = str(exc)
        if "starting pose" in message:
            message = "The hand can’t reach its starting pose. Try another base height or angle."
        elif any(x in message for x in ("Error:", "XML Error", "ParseXML", str(sys.argv[1]))) or len(message) > 240:
            message = "Check the XML, names and mesh files. Use the arm without its example scene."
        print(json.dumps(dict(error=message)))
    except Exception:
        traceback.print_exc(limit=3)
        print(json.dumps(dict(error="Jig couldn’t read this model. Choose a complete MuJoCo folder or zip.")))


if __name__ == "__main__":
    os.nice(19)
    main()
