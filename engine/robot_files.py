"""Decode a private robot package in the disposable worker. Never unpack archive paths."""
import io
import json
import re
import stat
import struct
import zipfile
from pathlib import PurePosixPath
from xml.etree import ElementTree as ET

LIMIT = 80_000_000
COUNT = 600
TOO_BIG = "Use a folder or zip under 80 MB, including its unpacked files."
OUTSIDE = "A file points outside the robot folder. Keep every mesh and XML inside it."
URDF = "Export the URDF as MuJoCo XML and include its meshes in the same folder."
TAGS = set("""mujoco compiler option default asset mesh material worldbody body joint inertial
    geom site contact exclude equality actuator position general motor keyframe key tendon fixed""".split())


def path(s):
    if (not isinstance(s, str) or not 0 < len(s) <= 240 or not s.isprintable()
            or any(c in s for c in ":\\") or s.startswith("/") or ".." in s.split("/")):
        raise ValueError(OUTSIDE)
    return str(PurePosixPath(s))


def package(data):
    if len(data) > LIMIT:
        raise ValueError(TOO_BIG)
    files, total, seen = {}, 0, set()

    def take(name, size, read):
        nonlocal total
        name = path(name)
        if name.casefold() in seen:
            raise ValueError("Two files have the same name. Keep just one copy.")
        seen.add(name.casefold())
        if type(size) is not int or size < 0 or len(seen) > COUNT or total + size > LIMIT:
            raise ValueError(TOO_BIG)
        total += size
        if name.startswith("__MACOSX/") or PurePosixPath(name).name.startswith("."):
            return
        if name.lower().endswith((".xml", ".obj", ".stl", ".urdf")) or is_notice(name):
            b = read()
            if len(b) != size:
                raise ValueError("This file was cut short. Choose the original folder.")
            files[name] = b

    if data.startswith(b"JIG1"):  # Folder: a JSON list of relative names and lengths, then bytes in order.
        n = int.from_bytes(data[4:8], "big")
        if not 0 < n <= 200_000:
            raise ValueError("The folder list is too large.")
        at = n + 8
        for name, size in json.loads(data[8:at]):
            take(name, size, lambda: data[at:at + size])
            at += size
        if at != len(data):
            raise ValueError("The folder is incomplete.")
    else:
        with zipfile.ZipFile(io.BytesIO(data)) as archive:
            if len(archive.infolist()) > COUNT:
                raise ValueError(TOO_BIG)
            for item in archive.infolist():
                if item.orig_filename != item.filename or item.flag_bits & 1 or stat.S_IFMT(item.external_attr >> 16) not in (0, stat.S_IFREG, stat.S_IFDIR):
                    raise ValueError("Use regular files without links or passwords.")
                path(item.filename)
                if not item.is_dir():
                    if item.compress_type not in (zipfile.ZIP_DEFLATED, zipfile.ZIP_STORED):
                        raise ValueError("Use an ordinary zip or the original folder.")
                    take(item.filename, item.file_size, lambda: archive.read(item))
    choices = sorted(k for k in files if k.lower().endswith(".xml"))
    if not choices:
        if any(k.lower().endswith(".urdf") for k in files):
            raise ValueError(URDF)
        raise ValueError("Include the robot’s MuJoCo XML and meshes.")
    return files, choices


def is_notice(name):
    return PurePosixPath(name).name.lower().startswith(("licen", "copying", "notice"))


def mesh_bytes(data, ext):
    if ext == ".stl":
        if len(data) < 84 or 84 + 50 * struct.unpack_from("<I", data, 80)[0] != len(data):
            raise ValueError("Use a complete binary STL mesh.")
        return data
    if ext == ".obj":
        # Material libraries and external references are never opened. Colours come from MJCF.
        return b"\n".join(line for line in data.splitlines()
                           if re.fullmatch(rb"\s*(?:v[nt]?|f)\s+[-+eE0-9./\s]+", line))
    raise ValueError("Use OBJ or binary STL meshes.")


def document_root(files, xml):
    budget = 2_000_000
    loaded = set()

    def document(name):
        nonlocal budget
        raw = files.get(name)
        if raw is None or not name.lower().endswith(".xml"):
            raise ValueError("Missing XML file. Include every file the model uses.")
        budget -= len(raw)
        if name in loaded or len(loaded) >= 16 or budget < 0:
            raise ValueError("Use up to 16 XML files, 2 MB together, without repeated includes.")
        loaded.add(name)
        if b"\0" in raw or re.search(rb"<!\s*(DOCTYPE|ENTITY)", raw, re.I):
            raise ValueError("Use plain UTF-8 XML without external definitions.")
        root = ET.fromstring(raw.decode("utf-8-sig"))
        if root.tag == "robot":
            raise ValueError(URDF)
        for parent in list(root.iter()):
            for inc in parent.findall("include"):
                nested = document(path(str(PurePosixPath(xml).parent / path(inc.get("file")))))
                i = list(parent).index(inc)
                parent[i:i + 1] = list(nested)
        return root

    root = document(path(xml))
    if (root.tag != "mujoco" or len(list(root.iter())) > 4000 or len(list(root.iter("body"))) > 64
            or len(list(root.iter("mesh"))) > 256 or len(list(root.iter("geom"))) > 512):
        raise ValueError("Choose one MuJoCo arm XML, without the example scene.")
    return root


def model_order(files, xml):
    """Rank the actual body joints. Declarations in defaults, tendons and equalities aren't joints."""
    try:
        root = document_root(files, xml)
    except (ET.ParseError, ValueError, LookupError):
        # One broken alternative must not stop a different model from being selected.
        return (1, xml)
    kinds = {"main": "hinge"}
    stack = [(node, "hinge") for node in root.findall("default")]
    while stack:
        node, inherited = stack.pop()
        joint = node.find("joint")
        kind = joint.get("type", inherited) if joint is not None else inherited
        kinds[node.get("class", "main")] = kind
        stack.extend((child, kind) for child in node.findall("default"))

    hinges = slides = 0
    stack = [(node, "main") for node in root.findall("worldbody")]
    while stack:
        node, inherited = stack.pop()
        current = node.get("childclass", inherited)
        for joint in node.findall("joint"):
            kind = joint.get("type", kinds.get(joint.get("class", current), "hinge"))
            hinges += kind == "hinge"
            slides += kind == "slide"
        stack.extend((child, current) for child in node.findall("body"))
    leaf = PurePosixPath(xml).stem.lower()
    scene = "scene" in leaf or root.find("./worldbody/geom") is not None or root.find("./worldbody/light") is not None
    # Among equivalent builds, a narrow jaw variant may not fit the practice block.
    narrow = "narrow" in re.split(r"[^a-z0-9]+", leaf)
    return (0, -hinges, slides != 2, scene, "mjx" in leaf, narrow, xml)


def prepare(folder, files, xml):
    root = document_root(files, xml)
    compiler = root.find("compiler")
    base = PurePosixPath(xml).parent
    if compiler is not None:
        base /= path(compiler.get("meshdir", compiler.get("assetdir", ".")))
    # Image textures play no role in the simulation. Never load them or their paths.
    for asset in root.findall("asset"):
        for texture in asset.findall("texture"):
            if "file" in texture.attrib:
                path(texture.get("file"))
            asset.remove(texture)
    for material in root.iter("material"):
        material.attrib.pop("texture", None)
    used = {}
    for node in root.iter():
        if node.tag in ("plugin", "extension") or "plugin" in node.attrib:
            raise ValueError("Jig can’t load plug-ins. Use a model made of joints and meshes.")
        if node.tag in ("freejoint", "wheel") or node.get("type") == "free" or "wheel" in node.get("name", "").lower():
            raise ValueError("Use one fixed arm without wheels or a moving base.")
        if node.tag == "spatial":
            raise ValueError("Jig can’t use this tendon. Only an equal split between two fingers works.")
        if node.tag not in TAGS or any(k in node.attrib for k in ("url", "content_type", "instance")):
            raise ValueError(f"Jig can’t use {node.tag[:48]} here. Choose just the robot XML.")
        if node.tag == "compiler":
            for key in ("assetdir", "meshdir", "texturedir"):
                if key in node.attrib:
                    path(node.attrib.pop(key))
            node.set("usethread", "false")
        if "file" in node.attrib:
            if node.tag != "mesh":
                raise ValueError("Only mesh files can be opened.")
            src = base / path(node.get("file"))
            key = str(src)
            if key not in files:
                raise ValueError(f"Missing mesh {src.name}. Include the meshes beside the XML.")
            if key not in used:
                ext = src.suffix.lower()
                used[key] = f"part{len(used)}{ext}"
                (folder / used[key]).write_bytes(mesh_bytes(files[key], ext))
            node.set("file", used[key])
            node.attrib.setdefault("name", src.stem)
    for i, (name, raw) in enumerate((k, v) for k, v in files.items() if is_notice(k)):
        (folder / f"licence{i}.txt").write_bytes(raw)
    # Keep the pad designation when MuJoCo expands an unnamed geom's default class.
    for i, geom in enumerate(root.findall("./worldbody//geom")):
        if "pad" in geom.get("class", "").lower() and not geom.get("name"):
            geom.set("name", f"jig_pad_{i}")
    # Give unnamed motors stable labels for the controller and the joint list.
    for i, motor in enumerate(root.findall("./actuator/*")):
        motor.attrib.setdefault("name", f"drive{i + 1}")
    ET.ElementTree(root).write(folder / "arm.xml", encoding="utf-8")
