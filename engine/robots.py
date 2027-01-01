"""Private, opt-in robot library. Only the child process ever opens a model."""
from contextlib import contextmanager
import base64
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import stat
import subprocess
import sys
import threading
import time

from .robot_files import LIMIT, TOO_BIG

KEY = re.compile(r"labarm_[0-9a-f]{32}")
TRIAL = "Try the pickup and check the pose before adding this robot."
ONE = threading.Lock()
UPLOADS = threading.BoundedSemaphore(2)
MAX_ROBOTS = 50
MAX_STORAGE = 2_000_000_000
FULL = "The robot library is full. Delete one before adding another."
SANDBOX = Path("/usr/bin/sandbox-exec")
PROFILE = Path(__file__).with_name("robot.sb")
UNAVAILABLE = "The isolated robot reader is unavailable on this computer."
ACTIVE = {}     # Random request id -> phase, only until the HTTP request completes.
CURRENT = threading.local()


def phase(value):
    if key := getattr(CURRENT, "key", None):
        ACTIVE[key] = value


def root():
    return Path(os.environ["ENGINE_ROBOTS"]).resolve()


def local(page):
    return bool(os.environ.get("ENGINE_ROBOTS")) and page.allowed()


def directory(key):
    if not isinstance(key, str) or not KEY.fullmatch(key):
        raise ValueError("Choose your robot again.")
    folder = root() / key
    if folder.is_symlink() or not folder.is_dir():
        raise ValueError("Choose the robot folder again.")
    return folder


@contextmanager
def opened_folder(folder):
    # Bind all child file operations to the directory actually opened.
    try:
        fd = os.open(folder, os.O_RDONLY | os.O_DIRECTORY | os.O_NOFOLLOW)
    except OSError as exc:
        raise FileNotFoundError("Robot folder unavailable.") from exc
    try:
        yield fd
    finally:
        os.close(fd)


def ordinary(info):
    return stat.S_ISREG(info.st_mode) and info.st_nlink == 1


def check_files(folder):
    """The model directory is flat. Reject a worker result containing anything else."""
    removed = False
    with opened_folder(folder) as parent:
        for name in os.listdir(parent):
            info = os.lstat(name, dir_fd=parent)
            if ordinary(info):
                continue
            if stat.S_ISDIR(info.st_mode):
                shutil.rmtree(name, dir_fd=parent)
            else:
                os.unlink(name, dir_fd=parent)
            removed = True
    if removed:
        raise ValueError("Only ordinary files are allowed in the robot folder.")


def read_bytes(path):
    # Check the opened descriptor too, including during a concurrent preview.
    with opened_folder(path.parent) as parent:
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK, dir_fd=parent)
        except OSError as exc:
            raise FileNotFoundError("Robot file unavailable.") from exc
        try:
            if not ordinary(os.fstat(fd)):
                raise FileNotFoundError("Robot file unavailable.")
            with os.fdopen(fd, "rb", closefd=False) as stream:
                return stream.read()
        finally:
            os.close(fd)


def read(path):
    return json.loads(read_bytes(path))


def write_bytes(path, contents):
    # Never truncate an existing worker-created name. Replace the directory entry itself.
    with opened_folder(path.parent) as parent:
        temp = ".new-" + secrets.token_hex(16)
        fd = os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW, 0o600, dir_fd=parent)
        try:
            with os.fdopen(fd, "wb") as stream:
                stream.write(contents)
            os.replace(temp, path.name, src_dir_fd=parent, dst_dir_fd=parent)
        except BaseException:
            os.unlink(temp, dir_fd=parent)
            raise


def write(path, data):
    write_bytes(path, json.dumps(data, allow_nan=False).encode())


def display_name(raw):
    name = raw.strip(" ") if isinstance(raw, str) else ""
    if not 0 < len(name) <= 40 or name.startswith("-") or not all(c.isalnum() or c in " -_.()" for c in name):
        raise ValueError("Use up to 40 letters, numbers, spaces, hyphens, underscores, dots or parentheses. Don’t start with a hyphen.")
    return name


def capacity(extra_bytes=0, adding=False):
    """Count drafts and retained replay models too. Called under ONE."""
    folders = [f for f in root().glob("labarm_*") if KEY.fullmatch(f.name) and not f.is_symlink() and f.is_dir()]
    if len(folders) + int(adding) > MAX_ROBOTS:
        raise ValueError(FULL)
    total = extra_bytes
    for folder in folders:
        for f in folder.iterdir():
            total += f.lstat().st_size
            if total > MAX_STORAGE:
                raise ValueError(FULL)


def grip(settings):
    force, sharing = settings["force"], settings["sharing"]
    across = sharing["value"] == "both"
    side = "across both fingers" if across else "per finger"
    basis = force["basis"]
    who = {"guessed": "your guess", "published": "published", "measured": "your measurement"}[basis]
    label = f"{force['value']:g} N {side}, {who}"
    if basis != "guessed" and sharing["basis"] == "guessed":
        convention = "Both together" if across else "Per finger"
        label = f"{force['value']:g} N, {who}. {convention} is your guess"
    now = force["value"] / (2 if across else 1)
    return dict(label=label, now=now, ours="guess" in label, basis=basis,
                source=f"The simulation uses {now:g} N per finger. {label}. " + force.get("source", ""))


def unique(name, taken):
    result = name
    n = 1
    while result.casefold() in taken:
        n += 1
        suffix = f" ({n})"
        result = name[:40-len(suffix)] + suffix
    taken.add(result.casefold())
    return result


def menu(catalog):
    """Overlay approved entries on a copy. Never put drafts into the shared engine registry."""
    from .titles import ROBOT
    bodies, fits = catalog["bodies"].copy(), catalog["sensors"]["fits"].copy()
    names = {b["name"].casefold() for b in bodies.values()}
    for file in sorted(root().glob("labarm_*/saved.json")):
        key = file.parent.name
        if not KEY.fullmatch(key) or file.parent.is_symlink() or file.is_symlink():
            continue
        try:
            saved = read(file)
        except FileNotFoundError:  # Removed while this request was listing the menu.
            continue
        name = unique(saved["name"], names)
        ROBOT[key] = name
        bodies[key] = dict(name=name, about="Yours, not counted yet", hands=1, force=grip(saved["settings"]),
                           yours=True, never=[], lacks=[t for t in catalog["tasks"] if t != "tray"])
        fits[key] = []
    return dict(catalog, add_robot=True, bodies=bodies, sensors=dict(catalog["sensors"], fits=fits))


def asset_folder(key):
    try:
        return directory(key)
    except ValueError as exc:
        raise FileNotFoundError("Robot unavailable.") from exc


def picture(key):
    return read_bytes(asset_folder(key) / "picture.png")


def mesh(key):
    folder = asset_folder(key)
    return read(folder / "mesh.json"), read_bytes(folder / "mesh.bin")


def number(value, low, high, label):
    if type(value) not in (int, float) or not low <= value <= high:
        raise ValueError(f"Enter {label} between {low} and {high}.")
    return value


def limits(ask, data):
    result = {}
    for key, high in (("force", 1000), ("speed", 2000), ("payload", 1000), ("sharing", None)):
        field = ask.get(key)
        if not isinstance(field, dict) or field.get("basis") not in ("published", "measured", "guessed"):
            raise ValueError("Say where each number comes from.")
        source, value = field.get("source", ""), field.get("value")
        if not isinstance(source, str) or not source.isprintable() or len(source) > 200 or (field["basis"] != "guessed" and not source.strip()):
            raise ValueError("Give a source for published or measured values.")
        if high:
            number(value, .001, high, key)
        elif value not in ("each", "both"):
            raise ValueError("Does the grip force apply to each finger or both together?")
        result[key] = dict(value=value, basis=field["basis"], source=source.strip())
    return dict(result, tip=number(ask.get("tip"), 1, data["maxTip"], "a grip depth"),
                height=number(ask.get("height"), 0, 500, "a base height"),
                turn=number(ask.get("turn"), -180, 180, "a base angle"))


def check(data, settings, conf):
    problems = []
    mass = conf.get("settings", {}).get("mass", 100)
    payload = settings["payload"]["value"]
    if mass > payload * 1000:
        problems.append(dict(kind="payload", level="warn", text=f"The {mass:g} g block exceeds the {payload:g} kg payload you entered. The simulation can still lift it."))
    size = conf.get("settings", {}).get("size", 40)
    if not data["minimum"] < size <= data["gap"] - 2:
        problems.append(dict(kind="opening", level="warn", text=f"The jaws span {data['minimum']:g} to {data['gap']:g} mm. Try a block that fits with room to spare."))
    return dict(known=False, note="Yours, not counted yet.", problems=problems, room=[])


def sandbox(folder):
    if not SANDBOX.is_file() or not os.access(SANDBOX, os.X_OK) or not PROFILE.is_file():
        raise ValueError(UNAVAILABLE)
    roots = dict(ROOM=folder, ROOT=PROFILE.parent.parent, ENGINE=PROFILE.parent, PYTHON=Path(sys.base_prefix),
                 ENV=Path(sys.prefix), HOME=Path.home())
    params = [part for k, path in roots.items() for part in ("-D", f"{k}={path.resolve()}")]
    return [str(SANDBOX), *params, "-f", str(PROFILE.resolve()), sys.executable, "-B", "-s"]


def diagnostic(action, status, raw):
    tail = raw[-2048:].decode("utf-8", errors="replace").splitlines()[-4:]
    print(f"Robot {action} exited {status}", repr(tail), file=sys.stderr, flush=True)


def isolated(folder, action, ask, timeout=60):
    # An interactive preview or one run occupies the one robot worker, never a batch.
    env = {k: v for k, v in os.environ.items() if k in ("PATH", "HOME", "TMPDIR", "ENGINE_MODELS", "ENGINE_RUNS")}
    env.update(TMPDIR=str(folder), GIT_OPTIONAL_LOCKS="0", OMP_NUM_THREADS="1", OPENBLAS_NUM_THREADS="1", VECLIB_MAXIMUM_THREADS="1")
    check_files(folder)
    phase("working")
    began = time.monotonic()
    try:
        child = subprocess.run([*sandbox(folder), "-m", "engine.robot_worker", str(folder), action],
                               cwd=Path(__file__).resolve().parents[1], env=env, input=json.dumps(ask).encode(),
                               capture_output=True, timeout=timeout)
    except OSError as exc:
        diagnostic(action, "unavailable", str(exc).encode())
        raise ValueError(UNAVAILABLE) from None
    except subprocess.TimeoutExpired as exc:
        diagnostic(action, "timeout", exc.stderr or b"")
        raise ValueError("The robot took too long to load or run. Try a simpler model.") from None
    finally:
        print(f"Robot {action}: {time.monotonic()-began:.2f}s working", file=sys.stderr, flush=True)
        check_files(folder)
    if child.returncode:
        diagnostic(action, child.returncode, child.stderr)
        raise ValueError("Jig couldn’t read this robot. Check the XML and meshes.")
    try:
        result = json.loads(child.stdout)
    except (ValueError, UnicodeError):
        diagnostic(action, "invalid output", child.stderr)
        raise ValueError("The robot reader couldn’t finish.") from None
    if child.stderr and "error" in result:
        diagnostic(action, "refused", child.stderr)
    if "error" in result:
        raise ValueError(result["error"])
    return result


def job_key(ask):
    """Only job files naming a private arm need the private registry."""
    if isinstance(ask, dict) and KEY.fullmatch(str(ask.get("body"))):
        return ask["body"]
    text = ask.get("text") if isinstance(ask, dict) else ask
    if isinstance(text, str):
        for line in text.splitlines():
            match = re.fullmatch(r"(?i:body)\s*:\s*(labarm_[a-f0-9]{32})", line.split("#")[0].rstrip())
            if match:
                return match[1]
    return None


def csv_rows(result):
    """The normal CSV writer looks for grip force in the built-in arm list."""
    from .run import spreadsheet
    if "robot_sources" in result:
        inputs = result["robot_sources"]
        force = inputs["force"]["value"] / (2 if inputs["sharing"]["value"] == "both" else 1)
        result = dict(result, config=dict(result["config"], force=force))
    return spreadsheet(result)


def request(action, ask, body=None):
    if action == "upload":
        if not body or len(body) > LIMIT:
            raise ValueError(TOO_BIG)
        root().mkdir(parents=True, exist_ok=True, mode=0o700)
        for draft in root().glob("labarm_*"):
            if KEY.fullmatch(draft.name) and not draft.is_symlink() and not (draft / "saved.json").exists() and not (draft / "removed.json").exists() and time.time() - draft.stat().st_mtime > 86400:
                shutil.rmtree(draft)
        capacity(len(body), adding=True)
        folder = root() / ("labarm_" + secrets.token_hex(16))
        folder.mkdir(mode=0o700)
        try:
            write_bytes(folder / "upload", body)
            return dict(key=folder.name, **isolated(folder, action, {}))
        except Exception:
            shutil.rmtree(folder)
            raise
    if action in ("job/write", "job/read"):
        key = job_key(ask)
        folder = directory(key)
        if not (folder / "saved.json").is_file():
            raise ValueError("Choose a saved robot on this computer.")
        return isolated(folder, action, ask)
    key = ask.get("body") if action in ("run", "scene", "check", "batch") else ask.get("key")
    folder = directory(key)
    saved, ticket = folder / "saved.json", folder / "trial.json"
    if saved.exists():
        if action == "delete":
            saved.rename(folder / "removed.json")
            return dict(deleted=True)
        if action not in ("run", "check", "scene") or ask.get("task") != "tray":
            raise ValueError("For now, use a single tray job with your own robot.")
        if ask.get("sim", "mujoco") != "mujoco" or ask.get("brain") not in ("watch", "routine", "glance"):
            raise ValueError("Choose a script with MuJoCo on this computer.")
        if any(ask.get(k) for k in ("own", "sensors", "scan", "told", "survive", "training")):
            raise ValueError("For now use a single tray run with an ordinary block.")
        if action == "check":
            return check(read(folder / "model.json"), read(saved)["settings"], ask)
        return isolated(folder, action, ask)
    if (folder / "removed.json").exists():
        raise ValueError("This robot was removed from the menu.")
    if action == "inspect":
        name = display_name(ask.get("name"))
        if not (folder / "upload").is_file():
            raise ValueError("Choose your robot files again.")
        try:
            result = isolated(folder, action, dict(name=name, xml=ask.get("xml")))
        except Exception:
            # Keep the package for a corrected XML selection, not partially built meshes.
            for item in folder.iterdir():
                if item.name != "upload" and not item.is_dir():
                    item.unlink()
            raise
        (folder / "upload").unlink()
        try:
            capacity()
        except ValueError:
            shutil.rmtree(folder)
            raise
        return result
    if action == "discard":
        shutil.rmtree(folder)
        return {}
    if action in ("pose", "try"):
        ticket.unlink(missing_ok=True)
        settings = limits(ask, read(folder / "model.json"))
        result = isolated(folder, action, settings)
        if action == "try" and result["run"].get("frames", 0) > 1:
            capacity(20_000)
            result["ticket"] = secrets.token_hex(16)
            write(ticket, dict(ticket=result["ticket"], settings=settings, name=read(folder / "model.json")["name"]))
        return result
    if action == "save" and ticket.exists() and ask.get("confirmed") is True and ask.get("watched") is True:
        trial = read(ticket)
        if ask.get("ticket") == trial["ticket"]:
            capacity(20_000 + len(ask.get("picture") or ""))
            if picture := ask.get("picture"):
                png = base64.b64decode(picture, validate=True)
                if not png.startswith(b"\x89PNG\r\n\x1a\n") or png[16:24] != (160).to_bytes(4, "big") * 2:
                    raise ValueError("The robot picture didn’t load. Try again.")
                write_bytes(folder / "picture.png", png)
            names = {read(f)["name"].casefold() for f in root().glob("labarm_*/saved.json")
                     if not f.is_symlink() and not f.parent.is_symlink()}
            write(saved, dict(name=unique(trial["name"], names), settings=trial["settings"]))
            ticket.unlink()
            return dict(key=key)
    raise ValueError(TRIAL)


def post(page, action, size, ask=None):
    if not local(page):
        page.close_connection = True
        return page.reply(403, dict(error="Open Jig on this computer to add a robot."))
    if not 0 < size <= (LIMIT if action == "upload" else 200000 if action == "save" else 20000):
        page.close_connection = True
        return page.reply(400, dict(error=TOO_BIG))
    uploading = action == "upload"
    if uploading and not UPLOADS.acquire(blocking=False):
        page.close_connection = True
        return page.reply(429, dict(error="Two robots are already uploading. Try again in a moment."))
    try:
        if ask is None:
            raw = page.rfile.read(size)
            ask = {} if action == "upload" else json.loads(raw)
        else:
            raw = None
        if not isinstance(ask, dict) and not (action == "job/read" and isinstance(ask, str)):
            raise ValueError("Choose a robot first.")
        if action == "status":
            return page.reply(200, dict(phase=ACTIVE.get(str(ask.get("request")), "received")))
        tag = page.headers.get("X-Jig-Request", "")
        CURRENT.key = tag if re.fullmatch(r"[a-f0-9-]{36}", tag) else None
        try:
            waiting = time.monotonic()
            phase("waiting")
            with ONE:
                delay = time.monotonic() - waiting
                if delay > .1:
                    print(f"Robot {action}: {delay:.2f}s waiting for another robot", file=sys.stderr, flush=True)
                result = request(action, ask, raw)
        finally:
            ACTIVE.pop(CURRENT.key, None)
            CURRENT.key = None
        if action == "run":
            # The worker cannot read Git metadata. Record the revision in the server.
            from .run import made_with
            result["made_with"] = {**result.get("made_with", {}), **made_with("mujoco")}
            result = page.server.store.save(result)
        return page.reply(200, result)
    except (FileNotFoundError, KeyError, TypeError, json.JSONDecodeError):
        return page.reply(400, dict(error="Choose the robot files again."))
    except ValueError as exc:
        return page.reply(400, dict(error=str(exc)))
    finally:
        if uploading:
            UPLOADS.release()
