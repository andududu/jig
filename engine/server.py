"""The page. Listens on this computer only.

    python -m engine.server [port]
"""
import csv
import errno
import gzip
import hashlib
import io
import json
import multiprocessing as mp
import os
import re
import sys
import tempfile
import threading
import time
from contextlib import contextmanager
from functools import partial
from importlib.util import find_spec
from concurrent.futures import ProcessPoolExecutor
import urllib.parse
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from . import downloads, hall, own as own_lines, presets, props, ranges, robots, scans, train
from .batches import LIMIT, Batches, batch_title
from .brains import EVERY, KINDS as BRAIN_KINDS, knows
from .brains.base import NoAnswer
from . import remarks
from .check_job import CHECKED, MEASURED, check
from .get_models import missing
from .run import ASIDE, BODIES, TASKS, catalog, clean, lacks, meshes, run, scene
from .load import use
from .share import tight, worker
from .sims import SIMS, cards as simulators
from .titles import title

WEB = Path(__file__).resolve().parent / "web"
RUNS = Path(os.environ.get("ENGINE_RUNS", Path(__file__).resolve().parents[1] / "runs"))
KINDS = {".html": "text/html", ".js": "text/javascript", ".css": "text/css", ".svg": "image/svg+xml", ".png": "image/png", ".webp": "image/webp", ".jpg": "image/jpeg"}
NAME = re.compile(r"[0-9]{8}-[0-9]{6}-[0-9a-f]{4}")
HOSTS = set(filter(None, os.environ.get("ENGINE_HOSTS", "").split(",")))


def warm():
    run(dict(body="panda", brain="watch", task="tray"), record=False)


def summary(r):
    return {k: r[k] for k in ("id", "at", "config", "grippers", "passed", "why", "cause", "miss_mm", "checks", "seconds", "tries", "drops", "slid", *ASIDE, *downloads.SUMMARY) if k in r}


class Store:
    def __init__(self):
        RUNS.mkdir(parents=True, exist_ok=True)
        self.lock = threading.Lock()

    def save(self, result):
        result.update(downloads.sources(result["config"]))
        result["id"] = time.strftime("%Y%m%d-%H%M%S-") + os.urandom(2).hex()
        result["at"] = round(time.time())
        with gzip.open(RUNS / (result["id"] + ".json.gz"), "wt", compresslevel=4) as f:
            json.dump(result, f)
        with self.lock, open(RUNS / "index.jsonl", "a") as f:
            f.write(json.dumps(summary(result)) + "\n")
        return dict(result, title=title(result["config"]))

    def load(self, name):
        if not NAME.fullmatch(name):
            raise FileNotFoundError(name)
        with gzip.open(RUNS / (name + ".json.gz"), "rt") as f:
            r = json.load(f)
        return dict(r, title=r.get("title") or title(r["config"]))

    def all(self):
        """Every saved run, newest first, without its recording."""
        with self.lock:
            return [dict(r, at=r.get("at") or made(r["id"]), title=r.get("title") or title(r["config"])) for r in rows(RUNS / "index.jsonl")][::-1]

    def move(self, ids, back=False):
        """Deleted runs go to a folder next to the others, so they can be brought back."""
        ids, bin = {i for i in ids if isinstance(i, str) and NAME.fullmatch(i)}, RUNS / "deleted"
        bin.mkdir(exist_ok=True)
        here, there = (bin, RUNS) if back else (RUNS, bin)
        with self.lock:
            stay, go = [], []
            for r in rows(here / "index.jsonl"):
                (go if r["id"] in ids else stay).append(r)
            # The other list first: if this stops halfway, a run is listed twice rather than lost.
            write(there / "index.jsonl", sorted(rows(there / "index.jsonl") + go, key=lambda r: r["id"]))
            for r in go:
                if (here / (r["id"] + ".json.gz")).exists():
                    os.replace(here / (r["id"] + ".json.gz"), there / (r["id"] + ".json.gz"))
            write(here / "index.jsonl", stay)
        return [r["id"] for r in go]


def rows(path):
    try:
        return [json.loads(x) for x in path.read_text().splitlines()]
    except FileNotFoundError:
        return []


def write(path, runs):
    part = path.with_suffix(".part")
    part.write_text("".join(json.dumps(r) + "\n" for r in runs))
    os.replace(part, path)


def made(name):
    return round(time.mktime(time.strptime(name[:15], "%Y%m%d-%H%M%S")))


def variations(config, count):
    """The same job again and again, with the object somewhere else each time: evenly spread, from as far one way to as
    far the other. Each run also gets its own seed, which decides which way camera errors point."""
    config = clean(config)
    reach = max(20, abs(config["settings"]["shift"]))
    return [dict(config, settings=dict(config["settings"], shift=round(-reach + 2 * reach * i / (count - 1))), seed=i) for i in range(count)]


def table(rows):
    f = io.StringIO()
    csv.writer(f, lineterminator="\n").writerows(rows)
    return f.getvalue().encode()


def patient(config, lines=None):
    """One run of a batch for a brain that leans on a model server: asked once more if no answer came the first time."""
    try:
        return own_lines.run(config, lines, False)
    except NoAnswer:
        time.sleep(5)
        return own_lines.run(config, lines, False)


class Page(BaseHTTPRequestHandler):
    timeout, protocol_version = 60, "HTTP/1.1"

    def log_message(self, *a):
        pass

    PACKED = {}         # files and the catalogue, compressed once: {(path, tag): bytes}

    def reply(self, code, body, kind="application/json", keep=False, name=None, tag=None):
        """keep: the browser may use its copy for a day without asking. tag: what tells this version from another; a browser
        that has it already gets a short "nothing new" instead of the whole thing."""
        if not isinstance(body, bytes):
            body = json.dumps(body).encode()
        picture = kind.startswith("image/") and "svg" not in kind        # compressed already
        cache = "private, max-age=86400" if keep else "private, max-age=3600, stale-while-revalidate=604800" if kind.startswith("image/") and tag else "no-cache"
        if tag and self.headers.get("If-None-Match") == tag:
            self.send_response(304)
            self.send_header("ETag", tag)
            self.send_header("Cache-Control", cache)
            return self.end_headers()
        self.send_response(code)
        if len(body) > 2000 and not picture and "gzip" in self.headers.get("Accept-Encoding", ""):
            key = (self.path.split("?")[0], tag)
            body = self.PACKED.get(key) or gzip.compress(body, 6 if tag else 3)
            if tag:
                self.PACKED[key] = body
            self.send_header("Content-Encoding", "gzip")
        if tag:
            self.send_header("ETag", tag)
            self.send_header("Vary", "Accept-Encoding")
        self.send_header("Content-Type", kind + ("; charset=utf-8" if kind.startswith("text/") else ""))
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", cache)
        self.send_header("X-Content-Type-Options", "nosniff")
        if name:
            self.send_header("Content-Disposition", f'attachment; filename="{name}"')
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(body)

    def allowed(self):
        host = self.headers.get("Host", "")
        return host in HOSTS or host.split(":")[0] in ("127.0.0.1", "localhost")

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, dict(error="Open this page from its own address."))
        path = self.path.split("?")[0]
        try:
            if m := re.fullmatch(r"/api/export/([0-9a-f]{32})", path):
                with self.server.lock:
                    marker = self.server.exports.get(m[1])
                    done = marker.stat().st_size if marker else None
                return self.reply(200, dict(done=done))
            if path == "/api/catalog":
                train.menu(self.server)     # a brain trained since the last look belongs in the list
                if robots.local(self):
                    return self.reply(200, robots.menu(self.server.catalog))
                return self.reply(200, self.server.catalog, tag=self.server.catalog_tag)
            if robots.local(self) and (m := re.fullmatch(r"/bodies/(labarm_[a-f0-9]{32})\.png", path)):
                return self.reply(200, robots.picture(m[1]), "image/png")
            if path == "/api/load":
                running, waiting, ready = self.server.busy()
                return self.reply(200, dict(use(), cores=os.cpu_count(), running=running, waiting=waiting, ready=ready))
            if path == "/api/simulators":       # every simulator there is a copy for: version, ready or not, what it can do
                return self.reply(200, simulators())
            if path == "/api/runs":
                return self.reply(200, self.server.store.all())
            if path.startswith("/api/hall"):      # the homepage's benches and their pictures (engine/hall.py)
                lists = ()
                if path == "/api/hall":
                    lists = self.server.store.all(), self.server.batches.all()
                return self.reply(*hall.answer(path, *lists))
            if path == "/api/batches":
                return self.reply(200, self.server.batches.all())
            if m := re.fullmatch(r"/api/trainings/([0-9]{8}-[0-9]{6}-[0-9a-f]{4})\.zip", path):
                from .brain_download import archive
                return self.reply(200, archive(train.HOME, m[1]), "application/zip", name=f"trained-{m[1]}.zip")
            if path.startswith("/api/trainings"):       # brains trained from the page, and how far each training is (engine/train.py)
                return self.reply(*train.answer(path, self.server))
            if path == "/api/scans":       # the scanned shapes kept here (engine/scans.py)
                return self.reply(200, scans.listed())
            if m := re.fullmatch(r"/api/scans/([a-z0-9_]+)\.(json|bin)", path):       # one of them in its own frame, with the pieces it is touched by
                index, blob = scans.view(m[1], own=True)
                return self.reply(200, index if m[2] == "json" else blob, "application/json" if m[2] == "json" else "application/octet-stream")
            if path == "/api/objects":      # the things people saved as their own (engine/presets.py, engine/objects.py)
                return self.reply(200, presets.own_things())
            if m := re.fullmatch(r"/api/batches/([^/.]+)", path):
                b = self.server.batches.load(m[1])
                return self.reply(200, dict(ranges.result(b), title=batch_title(b)))
            if m := re.fullmatch(r"/api/mesh/([a-z0-9_]+)\.(json|bin)", path):
                if robots.local(self) and robots.KEY.fullmatch(m[1]):
                    index, blob = robots.mesh(m[1])
                else:
                    index, blob = self.server.mesh(m[1])
                return self.reply(200, index if m[2] == "json" else blob, "application/json" if m[2] == "json" else "application/octet-stream", True)
            if m := re.fullmatch(r"/api/runs/([^/.]+)(\.json|\.csv)?", path):
                r = self.server.store.load(m[1])
                if not m[2] and self.path.endswith("?summary=1"):
                    return self.reply(200, dict(summary(r), **{k: r[k] for k in ("object_sources",) if k in r}))
                if m[2] == ".csv":
                    return self.reply(200, table(downloads.readings(r, robots.csv_rows(r))), "text/csv", name=m[1] + ".csv")
                return self.reply(200, downloads.describe(r), name=m[1] + ".json" if m[2] else None)
            if path.startswith("/api/runs/"):
                raise FileNotFoundError
            file = (WEB / ("index.html" if path == "/" else path.lstrip("/"))).resolve()
            if WEB in file.parents and file.is_file():
                stat = file.stat()
                return self.reply(200, file.read_bytes(), KINDS.get(file.suffix, "application/octet-stream"), "vendor" in file.parts, tag=f'"{stat.st_mtime_ns:x}-{stat.st_size:x}"')
        except (FileNotFoundError, KeyError):
            pass
        if self.command == "GET" and not path.startswith("/api/") and "text/html" in self.headers.get("Accept", ""):
            return self.reply(404, (WEB / "404.html").read_bytes(), "text/html; charset=utf-8")
        self.reply(404, dict(error="Not found"))

    do_HEAD = do_GET

    def do_POST(self):
        origin = self.headers.get("Origin", "")
        if not self.allowed() or origin.split("://")[-1] != self.headers.get("Host"):
            return self.reply(403, dict(error="Open this page from its own address."))
        size = int(self.headers.get("Content-Length") or 0)
        if self.path.startswith("/api/robots/"):
            return robots.post(self, self.path.removeprefix("/api/robots/"), size)
        if self.path.split("?")[0] == "/api/scans":      # a mesh file from outside, as bytes. engine/scans.py reads it as numbers only, in a process of its own
            if not 0 < size <= 2 * scans.LIMIT["bytes"]:
                return self.reply(400, dict(error=f"Give a mesh file of at most {scans.LIMIT['bytes'] // 1_000_000} MB."))
            query = dict(urllib.parse.parse_qsl(urllib.parse.urlsplit(self.path).query))
            return self.reply(*self.server.checks.submit(scans.upload, query, self.rfile.read(size)).result(300))
        if not 0 < size < 20000:
            return self.reply(400, dict(error="Nothing to run."))
        try:
            ask = json.loads(self.rfile.read(size))
            if self.path in ("/api/check", "/api/scene", "/api/run", "/api/batch") and isinstance(ask, dict) and robots.KEY.fullmatch(str(ask.get("body"))):
                return robots.post(self, self.path[5:], size, ask)
            if self.path == "/api/export":      # the batch just shown, run again and filmed, as a LeRobot dataset
                from .export import dataset_zip
                rows, rules = ask.get("runs"), ask.get("own")  # earlier pages sent just settings and verdicts
                if "batch" in ask:
                    try:
                        batch = self.server.batches.load(str(ask["batch"]))
                    except FileNotFoundError:
                        return self.reply(404, dict(error="This batch is no longer available."))
                    if batch["kind"] != "many" or batch["state"] in ("waiting", "running"):
                        raise ValueError("Choose a finished batch of variations.")
                    rows = [r for r in batch["runs"] if "passed" in r]
                    rules = batch["config"].get("own")
                with self.server.batches.line(patience=30) as mine, self.server.recording(ask.get("progress")) as marker:
                    if not mine:
                        return self.reply(503, dict(error="Someone else is running a batch. Try again in a moment."))
                    try:
                        archive = (self.server.alone if tight() else self.server.crowd).submit(dataset_zip, rows, rules, marker).result(600)
                    except ImportError:
                        return self.reply(501, dict(error="This server does not have LeRobot's dataset packages installed."))
                return self.reply(200, archive, "application/zip", name="lerobot.zip")
            if self.path in ("/api/runs/delete", "/api/runs/restore"):
                return self.reply(200, self.server.store.move(ask["ids"], back=self.path.endswith("restore")))
            if self.path == "/api/run":
                config = clean(ask)
                patience = 90 if config.get("sim", "mujoco") == "mujoco" else 180       # the other simulators need up to two minutes
                lines = own_lines.checked(config["task"], ask.get("own"))      # the job file's own lines under done: and never:, if the page sent any
                job = self.server.pool.submit(own_lines.run, config, lines)
                with self.server.counting(2, [job]):
                    r = job.result(patience)
                return self.reply(200, self.server.store.save(r))
            if self.path == "/api/train" or self.path.startswith("/api/trainings/"):       # train a brain from runs that passed; stop, name or delete one
                return self.reply(*train.request(self.path, ask, self.server))
            if self.path == "/api/scans/keep":       # a shape somebody looked at, kept under a name
                return self.reply(*scans.settle(ask))
            if self.path.startswith("/api/objects"):       # save a thing of one's own, delete it, bring it back
                return self.reply(*presets.own_request(self.path, ask))
            if self.path in ("/api/job/write", "/api/job/read"):       # the choice as a text file, and back
                if robots.local(self) and robots.job_key(ask):
                    return robots.post(self, self.path[5:], size, ask)
                from .job_server import job_request     # it imports this file, so only when asked for
                return self.reply(200, job_request(self.path.rsplit("/", 1)[1], ask))
            if self.path == "/api/scene":       # the robot and task just picked, standing still; never waits behind a run
                return self.reply(200, self.server.checks.submit(scene, clean(ask)).result(20))
            if self.path == "/api/check":       # what is wrong with this choice, before running it
                config = clean(ask)
                said = self.server.checks.submit(check, config, ask.get("survive")).result(20)      # in a process of its own, so the page never waits for it
                # What was seen by trying one setting at a time is not proven yet, so without rules of its own a job only gets reach.
                proven = config["task"] in CHECKED and config["body"] in MEASURED["squeeze"]
                # The arms that answer from one-setting tables: their "will fail" held on 300 unseen runs each (28 Dec 2026: SO-ARM100 56 of 57,
                # Allegro 53 of 53, G1 14 of 14), so that is shown, not their many "too close".
                small = config["body"] in ("so100", "allegro", "g1")
                # What the engine itself refuses before the first step (a part that doesn't fit the hand, a weight outside the part) is exact for every robot.
                found = [p for p in said if p["level"] != "note" and (proven or p["kind"] in ("reach", "way", "hands", "blind", "runners", "narrow", "edge", "payload", "start", "never", "press", "end") or p["level"] == "error" and (small or p["kind"] in ("opening", "weight")))]
                if TASKS[config["task"]].HANDS > 1:      # reach has been wrong once on these, so only whether the robot has the hands, its own record and the maker's payload
                    found = [p for p in found if p["kind"] in ("payload", "hands", "start", "never", "end")]
                part = not proven or any(p["level"] == "note" and p["kind"] == "unknown" for p in said)
                line = remarks.line(said, found)
                open_, why = (line.get("short") or "", remarks.reason(line) if line["level"] == "note" else "") if line else ("", "")
                quiet = [p for p in said if p["level"] != "note" and p not in found]
                if quiet and all(p["kind"] == "payload" for p in found) and not open_:       # the check has an answer that is not shown as one: say what was seen, never "No check yet"
                    open_ = next((p["short"] for p in quiet if p["kind"] in ("arm", "opening", "place") and p.get("short")), "Not checked: these settings.")
                # room: how much the job has to spare where a measured rule says so (check_job.check_text), for a quiet line above Run
                return self.reply(200, dict(known=any(p["kind"] != "payload" for p in found) or not part, problems=found, note=open_, note_why=why, beside=remarks.beside(said), room=getattr(said, "room", []) if proven and all(p["kind"] == "payload" for p in found) else []))      # a weight the real arm shouldn't carry says nothing against the margins
            if self.path == "/api/batch":
                # from the ranges the job says it has to survive, if the page sent any; else the object moved about
                todo = ranges.batch(ask, min(50, max(2, int(ask.get("count", 20)))), variations)
                if ask.get("like"):       # another brain or another robot on exactly the runs of a batch that is there already
                    other = lambda c: ask.get("body", c["body"]) != c["body"]
                    job = self.server.batches.load(str(ask["like"]))["config"]["task"]
                    if ask.get("body") in BODIES and (BODIES[ask["body"]].get("hands", 1) < TASKS[job].HANDS or job in lacks(ask["body"])):      # said once, instead of 20 runs that all fail
                        raise ValueError(f"The {BODIES[ask['body']]['name']} " + ("has one arm, this job needs two." if BODIES[ask["body"]].get("hands", 1) < TASKS[job].HANDS else "can't do this job yet." if not TASKS[job].refuses(ask["body"]) else f"isn't offered for this job. {TASKS[job].refuses(ask['body'])}."))
                    mine = lambda c: {k: v for k, v in c.items() if not (other(c) and k in ("force", "motors"))}      # a grip force belongs to the hand it was set for
                    todo = [clean(dict(mine(r["config"]), body=ask.get("body", r["config"]["body"]), brain=ask["brain"], told=ask.get("told"))) for r in self.server.batches.load(str(ask["like"]))["runs"]][:50]
                compare, sim = bool(ask.get("compare")), todo[0].get("sim", "mujoco")
                if compare:      # the same starts for every arm and brain
                    arms, brains = [b for b in SIMS[sim].get("arms") or BODIES if BODIES[b].get("hands", 1) >= TASKS[todo[0]["task"]].HANDS and todo[0]["task"] not in lacks(b)], [r for r in EVERY if knows(r, todo[0]["task"])]
                    starts = max(3, min(6, 100 // (len(arms) * len(brains))))
                    own = lambda c, b: c if b == c["body"] else {k: v for k, v in c.items() if k != "force"}      # a grip force belongs to the hand it was set for
                    todo = [dict(own(c, b), body=b, brain=r) for b in arms for r in brains for c in ranges.batch(ask, starts, variations)]
                kind = BRAIN_KINDS[todo[0]["brain"]]
                slow = kind.ALONE and not compare      # a model that answers slowly: fewer runs, one at a time, and the time they need
                if slow:
                    todo = todo[:20]
                limit = kind.PACE * len(todo) + 30 if slow and kind.PACE else LIMIT
                lines = own_lines.checked(todo[0]["task"], ask.get("own"))      # every run of the batch is judged by the file's own lines
                about = dict(ranges.record(ask, clean(ask)), **({"own": dict(done=lines["done"] and [list(r) for r in lines["done"]], never=[list(r) for r in lines["never"]])} if lines else {}))
                begin = partial(self.server.begin, lines=lines)
                return self.reply(200, self.server.batches.start("compare" if compare else "many", about, todo, begin, limit, slow))
            if self.path in ("/api/batches/delete", "/api/batches/restore"):
                return self.reply(200, self.server.batches.move(ask["ids"], back=self.path.endswith("restore")))
            if self.path == "/api/batches/stop":
                self.server.batches.stop(ask["id"])
                return self.reply(200, {})
        except (ValueError, TypeError, AttributeError, KeyError) as e:
            return self.reply(400, dict(error=str(e)))
        except NoAnswer as e:
            return self.reply(503, dict(error=str(e)))
        except TimeoutError:
            return self.reply(503, dict(error="This run took too long, so nothing was saved."))
        except Exception as e:
            print("run failed:", repr(e), file=sys.stderr, flush=True)
            return self.reply(500, dict(error="This run broke in the simulator. Nothing was saved."))
        self.reply(404, dict(error="Not found"))


def can_export():
    """The base LeRobot package can be installed without the dataset writer and video codec."""
    return all(find_spec(name) for name in ("lerobot", "datasets", "av"))


class Server(ThreadingHTTPServer):
    daemon_threads = True
    request_queue_size = 256    # the page asks for a dozen files at once; with the usual 5 some were turned away

    def __init__(self, port):
        super().__init__(("127.0.0.1", port), Page)
        ctx = mp.get_context("spawn")
        self.catalog, self.store, self.kept, self.lock = dict(catalog(), lerobot=can_export(), replay_brains=EVERY), Store(), {}, threading.Lock()
        self.catalog_tag = f'"{hashlib.md5(json.dumps(self.catalog).encode()).hexdigest()}"'      # 190 kB that only change with a release
        train.menu(self)        # or when a brain was trained from the page
        # A copy of the page on a shared computer keeps to ENGINE_WORKERS, as the measuring tools do: a batch on a second
        # copy ran six runs at once beside its one measuring run (30 December 2026). The live page sets none and keeps its sizes.
        most = int(os.environ["ENGINE_WORKERS"]) if os.environ.get("ENGINE_WORKERS", "").isdigit() and int(os.environ["ENGINE_WORKERS"]) else 6
        self.places = min(6, most)
        self.pool = ProcessPoolExecutor(min(2, most), ctx, worker)
        self.crowd = ProcessPoolExecutor(self.places, ctx, worker, (10,))
        self.alone = ProcessPoolExecutor(1, ctx, worker, (10,))
        self.batches = Batches(RUNS / "batches", NAME)
        self.exports = {}
        self.jobs = []      # what people are waiting for: how many can go at once, and the runs
        self.checks = ProcessPoolExecutor(min(2, most), ctx, worker)       # also ends when the server is gone
        for _ in range(2):
            self.pool.submit(warm)
            self.checks.submit(check, clean(dict(body="panda", brain="watch", task="tray")))

    @contextmanager
    def recording(self, key):
        """A local counter shared with the recording process. No request supplies a file name."""
        if key is None:
            yield None
            return
        if not isinstance(key, str) or not re.fullmatch(r"[0-9a-f]{32}", key):
            raise ValueError("Invalid download identifier.")
        with tempfile.TemporaryDirectory() as folder:
            marker = Path(folder) / "episodes"
            marker.touch()
            with self.lock:
                if key in self.exports:
                    raise ValueError("That download is already running.")
                self.exports[key] = marker
            try:
                yield marker
            finally:
                with self.lock:
                    del self.exports[key]

    @contextmanager
    def begin(self, todo, lines=None):
        """Somebody clicked and is waiting, so a batch skips the queue: one batch at a time, at low priority.
        lines: the job file's own lines under done: and never:, which then judge every run."""
        slow = BRAIN_KINDS[todo[0]["brain"]].ALONE
        pool = self.alone if slow or tight() else self.crowd
        jobs = [pool.submit(patient, c, lines) if slow else pool.submit(own_lines.run, c, lines, False) for c in todo]
        with self.counting(1 if pool is self.alone else self.places, jobs):
            yield jobs

    @contextmanager
    def counting(self, places, jobs):
        """Remember these runs while somebody waits for them."""
        with self.lock:
            self.jobs.append(mine := (places, jobs))
        try:
            yield
        finally:
            with self.lock:
                self.jobs = [j for j in self.jobs if j is not mine]

    def busy(self):
        """How many runs are going, how many wait for a place, and whether a single run would start right away."""
        with self.lock:
            left = {}
            for places, jobs in self.jobs:
                left[places] = left.get(places, 0) + sum(not j.done() for j in jobs)
        going = sum(min(n, places) for places, n in left.items())
        return going, sum(left.values()) - going, left.get(2, 0) < 2      # single runs have two places of their own

    def mesh(self, body):
        if body.startswith("scan_"):        # a scanned shape, with its colours (engine/scans.py); a KeyError if there is none
            return scans.view(body[5:])
        if body.startswith("prop_"):        # a part of a real product (engine/props)
            return props.view(body[5:])
        if body not in self.catalog["bodies"]:
            raise KeyError(body)
        with self.lock:
            if body not in self.kept:
                self.kept[body] = meshes(body)
            return self.kept[body]


if __name__ == "__main__":
    if said := missing():
        sys.exit(said)
    port = int(sys.argv[1]) if len(sys.argv) > 1 else 4954
    try:
        page = Server(port)
    except OSError as e:
        if e.errno != errno.EADDRINUSE:
            raise
        sys.exit(f"Port {port} is in use. Start it on another one: python -m engine.server {port + 46 if port == 4954 else port + 1}")
    print(f"Jig is at http://127.0.0.1:{port}", flush=True)
    try:
        page.serve_forever()
    except KeyboardInterrupt:
        print()
