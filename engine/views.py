"""Camera names shared by the simulator and the standalone policy server."""
DEFAULT = ("top", "front")
AVAILABLE = (*DEFAULT, "wrist", "top_close")


def camera_names(names):
    """Keep the order chosen by the operator or the checkpoint."""
    if isinstance(names, str):
        names = names.replace(",", " ").split()
    names = tuple(names)
    if not names or any(c not in AVAILABLE for c in names) or len(set(names)) != len(names):
        raise ValueError(f"Choose one or more different cameras from {', '.join(AVAILABLE)}.")
    return names


def checkpoint_cameras(image_keys, rename_map, model):
    """Map physical views to the checkpoint's input names, in model order.

    SmolVLA can declare unused generic slots. Its training rename map records
    which were actually supplied. Older checkpoints only used the first pair.
    """
    prefix = "observation.images."
    sources = {target: source.removeprefix(prefix) for source, target in rename_map.items()
               if source.startswith(prefix) and target.startswith(prefix)}
    if model == "smolvla" and not sources:
        sources = {prefix + "camera1": "top", prefix + "camera2": "front"}
    cameras = {}
    for key in image_keys:
        name = sources.get(key, key.removeprefix(prefix))
        if model == "smolvla" and (name.startswith("camera") or name.startswith("empty_camera_")):
            continue
        if name in cameras:
            raise ValueError(f"Repeated camera {name} in checkpoint")
        cameras[name] = key
    camera_names(cameras)
    return cameras
