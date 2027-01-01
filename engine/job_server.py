"""Local robotics page with an editable job file. Run with python -m engine.job_server 4996."""
import json
import sys
import threading
from concurrent.futures import ThreadPoolExecutor
from http.server import ThreadingHTTPServer

from . import job, objects, own, ranges, server, share
from .check_job import check_text


def _asked(data):
    """The ranges and attempts the page is holding for this choice, as job.write wants them. Ranges for settings
    the job doesn't have (the task was changed since) are dropped, so the file always reads back clean."""
    known = {f[0]: f for f in job.fields(data["task"])} if data.get("task") in job.TASKS else {}
    survive = {}
    for key, pair in (data.get("survive") or {}).items():
        try:
            ranges.ranges(data["task"], {key: pair}, data.get("brain"))       # with the brain: a camera it does not look through is dropped too
        except (ValueError, KeyError, TypeError):
            continue
        survive[key] = tuple(pair)
    seeds = data.get("seeds", 1)
    # the settings in the job's own order, then a camera out of place (`misplaced.top.right`), which is no setting
    kept = {k: survive[k] for k in known if k in survive} | {k: v for k, v in survive.items() if ranges.camera(k)}
    return kept, seeds if type(seeds) is int and 1 <= seeds <= 200 else 1


def job_request(action, data):
    # draws: the page says its "Run 20 variations" sends the job's ranges along. Until it does, a file with ranges is refused.
    draws = isinstance(data, dict) and data.get("draws") is True
    # grades: the page says it sends the file's own lines under done: and never: along with every run, so they are judged.
    grades = isinstance(data, dict) and data.get("grades") is True
    # keep: the page says somebody opened this file or pressed Run. Only then is the file's own object saved with the others:
    # the page also asks at every pause in typing, and a name half typed is no object.
    keep = isinstance(data, dict) and data.get("keep") is True
    if isinstance(data, dict) and "text" in data:
        data = data["text"]
    if action == "write":
        survive, seeds = _asked(data)
        wide = ranges.ranges(data["task"], {k: list(v) for k, v in survive.items()})
        try:        # the file's own lines stay while the form changes; the ones the job no longer records are dropped
            done, never = own.for_file(data["task"], {f[0]: (data.get("settings") or {}).get(f[0], f[2]) for f in job.fields(data["task"])}, data.get("own"))
        except ValueError:
            done, never = None, ()
        return dict(text=job.write(data, survive=survive, seeds=seeds, done=done, never=never), survive={k: list(v) for k, v in survive.items()},
                    over=ranges.over(wide) if wide else "",
                    own=None if done is None and not never else dict(done=None if done is None else [list(r[:3]) for r in done], never=[list(r[:3]) for r in never]))
    if action == "check" and isinstance(data, dict):
        try:
            data = job.write(data)
        except (KeyError, TypeError, AttributeError, ValueError):
            # A missing or unknown choice cannot be printed as a complete job.
            for key, options in (("body", job.BODIES), ("brain", job.BRAINS), ("task", job.TASKS)):
                if not isinstance(data.get(key), str) or data[key] not in options:
                    problem = job.Problem("error", "file", None, f"Choose a valid {key}.",
                                          "Choose from " + ", ".join(options) + ".")
                    break
            else:
                problem = job.Problem("error", "file", None, "I can't read these settings.",
                                      "Give each setting a number.")
            return dict(ok=False, config=None, problems=[problem.dict()])
    if not isinstance(data, str):
        raise ValueError("Choose a job file or enter its text.")
    if action == "read":
        # The page already checks the physics above Run. Here only diagnose the file.
        parsed = job.read(data)
        for label, value, low, high, unit in parsed.outside.values():
            job._outside(parsed, "object", label, value, low, high, unit)
        # The page judges a run by the job's usual checks only. Own lines would be ignored, and a pass would read as if they held.
        for part, rows in (("done", parsed.done or []), ("never", parsed.never)):
            if rows and not grades:
                parsed.complain("error", "file", f"{part}.0", f"The page can't check your own lines under `{part}:` yet. It would say passed by the job's usual checks alone.",
                                "Take them out, or run the file with `python -m engine.verdict`, which does check them.")
        if parsed.single and not parsed.bad():      # the page runs the job as written and its ranges; a pass there says nothing about the steps
            parsed.short = "The table of one setting at a time is not made here."
            parsed.complain("warning", "file", "single", "The page does not run `one at a time` yet: it runs the job as written and the ranges beside it.",
                            "For the table, run the file with `python -m engine.verdict`.")
        if parsed.cases and not parsed.bad():
            parsed.short = f"The list of {len(parsed.cases)} cases is not run here."
            parsed.complain("warning", "file", "cases.0", f"The page runs the job as written, not the {len(parsed.cases)} runs under `cases:`.", "For those, run the file with `python -m engine.cases`.")
        if parsed.thing and parsed.thing.get("yours") and not parsed.bad():
            # The file brings an object of its own. When it is opened or run (keep) it is saved with the others, so it
            # stands in the page's list and a file written from the page carries its lines again. A saved one of that
            # name with other numbers stays as it is, and the answer says so once the file is opened or run.
            same = next((t for t in objects.saved() if t["name"].lower() == parsed.thing["name"].lower()), None)
            if not same and keep:
                objects.keep(parsed.thing)
            elif same and keep and (same["shape"], same["fields"]) != (parsed.thing["shape"], parsed.thing["fields"]):
                parsed.short = f"A saved {same['name']} has other numbers."
                parsed.complain("warning", "file", "object", f"There is a saved object called {same['name']} already, with other numbers than this file gives. This file's numbers are used here. "
                                "A file saved from the page afterwards would carry the saved one's.", "Give the object in the file another name to keep both.")
        problems, wide = [p.dict() for p in parsed.problems], []
        if draws and not parsed.bad() and parsed.survive:
            # What the file says it has to survive: the ranges for the page to draw its variations from,
            # and what the check already has against them.
            wide = ranges.ranges(parsed.task, {k: list(v) for k, v in parsed.survive.items()})
            problems += [p for p in check_text(data)["problems"] if p["kind"] == "survive"]
        elif not draws:
            # A page that doesn't send the ranges along runs the one value under settings, and a pass would read as if it covered them.
            for key in parsed.survive:
                if parsed.where.get(f"survive.{key}") is not None:
                    parsed.complain("error", "file", f"survive.{key}", f"The page can't run a range yet. All its runs would use the one value of `{key}` under `settings:`, and a pass would say nothing about the rest.",
                                    f"Take this line out and try the ends one at a time, or run the whole range with `python -m engine.verdict` and this file.")
            problems = [p.dict() for p in parsed.problems]
        return dict(config=None if parsed.bad() else parsed.config(), problems=problems, ok=not parsed.bad(),
                    survive={r["key"]: [r["low"], r["high"]] for r in wide}, seeds=parsed.seeds,
                    own=own.lines(parsed) if grades and not parsed.bad() else None,
                    ranges=wide, over=ranges.over(wide) if wide else "")
    result = check_text(data)
    # The parser object is for the command-line report, not part of the wire format.
    return {key: result[key] for key in ("config", "problems", "ok")}


def hook(body):
    """Let job.js take part in the page without editing app.js, which belongs to the page's owner.
    If app.js no longer has these two lines it is served as it is, and the job box stays out."""
    a, b = b"const chosen = () => ({", b'runs = await api("/api/runs"); list();'
    if a not in body or b not in body or b"mountJob(" in body:
        return body
    return body.replace(a, b"let jobSeed = 0; const chosen = () => ({ seed: jobSeed,", 1).replace(
        b"function choose(c) {", b"function choose(c) { jobSeed = c.seed ?? 0;", 1).replace(
        b, b + b'\nimport { mountJob } from "./job.js";\n'
        b'const host = document.createElement("div"); $("verdict").after(host);\n'
        b'mountJob(host, { api, chosen, choose });', 1)


class JobPage(server.Page):
    def reply(self, code, body, kind="application/json", keep=False, name=None):
        if kind == "text/javascript" and self.path.split("?")[0] == "/app.js":
            body = hook(body)
        if kind == "text/html":
            body = body.replace(b'<script type="module" src="app.js">',
                                b'<link rel="stylesheet" href="job.css">\n'
                                b'<script type="module" src="app.js">', 1)
        super().reply(code, body, kind, keep, name)

    def do_POST(self):
        if self.path not in ("/api/job/write", "/api/job/read", "/api/job/check"):
            return super().do_POST()
        if not self.allowed() or self.headers.get("Origin", "").split("://")[-1] != self.headers.get("Host"):
            self.close_connection = True
            return self.reply(403, dict(error="Open this page from its own address."))
        try:
            size = int(self.headers.get("Content-Length", 0))
            if not 0 < size <= 131072:
                self.close_connection = True
                return self.reply(400, dict(error="Choose a job file smaller than 128 KB."))
            raw = self.rfile.read(size).decode("utf-8-sig")
            data = raw if self.headers.get_content_type() == "text/plain" else json.loads(raw)
            result = job_request(self.path.rsplit("/", 1)[1], data)
            body = json.dumps(result, allow_nan=False).encode()
        except (KeyError, TypeError, ValueError, AttributeError, OverflowError):
            return self.reply(400, dict(error="Check the job text, names and numbers."))
        self.reply(200, body)


class SingleWorker(ThreadPoolExecutor):
    """Share one thread in this process across all runs, including batches."""
    @staticmethod
    def run_once(fn, *args, **kwargs):
        with share.turn():
            return fn(*args, **kwargs)

    def submit(self, fn, /, *args, **kwargs):
        if share.SLOTS:
            return super().submit(self.run_once, fn, *args, **kwargs)
        return super().submit(fn, *args, **kwargs)


class JobServer(server.Server):
    def __init__(self, port):
        # Keep one worker for both interactive and batch runs. Skip the two warm-up runs.
        ThreadingHTTPServer.__init__(self, ("127.0.0.1", port), JobPage)
        self.catalog, self.store = server.catalog(), server.Store()
        self.kept, self.lock = {}, threading.Lock()
        self.turn, self.running = threading.Lock(), 0
        self.pool = self.crowd = self.alone = SingleWorker(max_workers=1)

    def server_close(self):
        if hasattr(self, "pool"):
            self.pool.shutdown(cancel_futures=True)
        super().server_close()


if __name__ == "__main__":
    JobServer(int(sys.argv[1]) if len(sys.argv) > 1 else 4996).serve_forever()
