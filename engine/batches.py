"""Many runs from one click. They go on while the page does something else, and the result stays under its own id."""
import json
import os
import threading
import time
from concurrent.futures import wait
from contextlib import contextmanager

from .brains.base import NoAnswer
from .run import ASIDE, SLIDE
from .share import tight
from . import downloads, titles

LIMIT, LINE = 150, 5       # seconds one batch may take, and how many may stand in line


def rough(runs):
    """Why passed runs weren't clean, each counted once: dropped it on the way, needed another try, slid in the hand."""
    left, count = [r for r in runs if r.get("passed")], {}
    for name, is_so in (("drops", lambda r: r.get("drops")), ("tries", lambda r: r.get("tries", 1) > 1), ("slid", lambda r: r.get("slid", 0) > SLIDE)):
        count[name] = sum(bool(is_so(r)) for r in left)
        left = [r for r in left if not is_so(r)]
    return count


def alike(runs):
    """Whether every run came out the same. Then twenty of them say no more about chance than one does."""
    if len(runs) < 2 or not all("passed" in r for r in runs):
        return False
    first = runs[0]
    near = lambda a, b: a == b or None not in (a, b) and abs(a - b) <= 0.25        # one decimal each, so up to 0.2 apart; ui.js has the same
    return all(all(r.get(k) == first.get(k) for k in ("passed", "tries", "drops")) and near(r.get("slid"), first.get("slid"))
               and len(r["checks"]) == len(first["checks"]) and all(near(c["got"], f["got"]) for c, f in zip(r["checks"], first["checks"])) for r in runs)


def dots(b):
    """Every run of a batch in its own order, small enough for a list: what differs from the batch's own choice, and how it came out."""
    usual, out = b["config"], []
    for r in b["runs"]:
        c = r.get("config") or {}
        row = {k: c[k] for k in ("body", "brain", "sim") if k in c and c[k] != usual.get(k)}
        row.update(r=None if "passed" not in r else 0 if not r["passed"] else 2 if r.get("tries", 1) <= 1 and not r.get("drops") and r.get("slid", 0) <= SLIDE else 1)       # failed, passed, passed cleanly
        if at := {k: v for k, v in (c.get("settings") or {}).items() if v != (usual.get("settings") or {}).get(k)}:
            row["at"] = at
        out.append(row)
    return out


def batch_title(b):
    return titles.batch(b["kind"], b["config"], [k for r in dots(b) for k in r.get("at", ())])


class Batches:
    def __init__(self, folder, name):
        """name: the pattern an id has to match."""
        self.folder, self.name = folder, name
        folder.mkdir(parents=True, exist_ok=True)
        self.lock, self.turn, self.long, self.live = threading.Lock(), threading.Lock(), threading.Lock(), {}

    @contextmanager
    def line(self, slow=False, patience=-1):
        """One batch at a time, but a slow one stands in a line of its own, so the others don't wait minutes for it.
        In the hours when the computer is kept clear there is one process for everybody, and so one line.
        Gives True when it is your turn, False if that took longer than patience seconds."""
        until, held = time.time() + patience, []
        try:
            while True:
                shared = tight()
                # Always in this order, so two batches can never hold what the other one waits for.
                for one in [self.turn] * (shared or not slow) + [self.long] * (shared or slow):
                    if not one.acquire(timeout=patience if patience < 0 else max(0, until - time.time())):
                        yield False
                        return
                    held.append(one)
                if shared or not tight():
                    break
                while held:         # the quiet hours began while this one was waiting: line up again
                    held.pop().release()
            yield True
        finally:
            while held:
                held.pop().release()

    def start(self, kind, config, todo, begin, limit=LIMIT, slow=False):
        """begin(todo) hands the runs to the computer and gives back their futures.
        slow: a batch of a brain whose runs take long and go one at a time. It gets its own limit, and only one may be in line."""
        b = dict(id=time.strftime("%Y%m%d-%H%M%S-") + os.urandom(2).hex(), at=round(time.time()), kind=kind, config=config,
                 state="waiting", limit=round(limit), slow=slow, runs=[dict(config=c) for c in todo])
        b.update(downloads.sources(config))
        with self.lock:
            if len(self.live) >= LINE:
                raise ValueError("Five batches are already waiting. Try again when one is done.")
            if slow and any(other["slow"] for other, _ in self.live.values()):
                raise ValueError("A batch with a model like this is already going. It takes minutes, so one at a time: try again when it is done.")
            self.live[b["id"]] = (b, stop := threading.Event())
        threading.Thread(target=self._go, args=(b, stop, todo, begin), daemon=True).start()
        return b

    def _go(self, b, stop, todo, begin):
        jobs = []
        try:
            with self.line(b["slow"]):
                if not stop.is_set():
                    b["state"] = "running"
                    with begin(todo) as jobs:
                        left, until = set(jobs), time.time() + b["limit"]
                        while left and not stop.is_set() and time.time() < until:
                            left = wait(left, 0.5).not_done
                            for i, j in enumerate(jobs):
                                if j.done() and "passed" not in b["runs"][i] and "error" not in b["runs"][i]:
                                    b["runs"][i] = self._result(j, todo[i])
                        for j in left:
                            j.cancel()
                    b["state"] = "stopped" if stop.is_set() and left else "late" if left else "done"
                else:
                    b["state"] = "stopped"
        except Exception as e:
            print("batch failed:", repr(e), flush=True)
            b["state"] = "broken"
        part = self.folder / (b["id"] + ".part")
        part.write_text(json.dumps(b))
        os.replace(part, self.folder / (b["id"] + ".json"))
        with self.lock:
            self.live.pop(b["id"], None)

    @staticmethod
    def _result(job, config):
        try:
            r = job.result()
            return {k: r[k] for k in ("config", "grippers", "passed", "why", "cause", "miss_mm", "checks", "seconds", "tries", "drops", "slid")} | {k: r[k] for k in (*ASIDE, *downloads.SUMMARY) if k in r}
        except NoAnswer as e:
            return dict(config=config, error=str(e), unanswered=True)      # says nothing about the brain: not a pass, not a miss
        except Exception:
            return dict(config=config, error="This run broke in the simulator.")

    def stop(self, name):
        with self.lock:
            if name in self.live:
                self.live[name][1].set()

    def load(self, name):
        if not self.name.fullmatch(name):
            raise FileNotFoundError(name)
        with self.lock:
            if name in self.live:
                return self.live[name][0]
        return json.loads((self.folder / (name + ".json")).read_text())

    def move(self, ids, back=False):
        """Deleted batches go to a folder next to the others, so they can be brought back. One that is still going has to be
        stopped first: it would write itself down again when it ends."""
        ids, bin = [i for i in ids if isinstance(i, str) and self.name.fullmatch(i)], self.folder / "deleted"
        bin.mkdir(exist_ok=True)
        here, there = (bin, self.folder) if back else (self.folder, bin)
        with self.lock:
            if any(i in self.live for i in ids):
                raise ValueError("This batch is still going. Stop it first.")
            gone = [i for i in dict.fromkeys(ids) if (here / (i + ".json")).exists()]
            for i in gone:
                os.replace(here / (i + ".json"), there / (i + ".json"))
        return gone

    def all(self):
        """Newest first, with the count instead of every run."""
        with self.lock:
            now = [b for b, _ in self.live.values()]
        ids = {b["id"] for b in now}
        saved = [json.loads(p.read_text()) for p in self.folder.glob("*.json") if p.stem not in ids]
        return [dict({k: b[k] for k in ("id", "at", "kind", "config", "state")}, total=len(b["runs"]), limit=b.get("limit", LIMIT),
                     done=sum("passed" in r for r in b["runs"]), passed=sum(r.get("passed", False) for r in b["runs"]),
                     clean=sum(bool(r.get("passed")) and r.get("tries", 1) <= 1 and not r.get("drops") and r.get("slid", 0) <= SLIDE for r in b["runs"]),     # nothing dropped, at the first try, hardly slid in the hand
                     unanswered=sum(r.get("unanswered", False) for r in b["runs"]), rough=rough(b["runs"]), alike=alike(b["runs"]), dots=dots(b), title=batch_title(b))
                for b in sorted(now + saved, key=lambda b: b["id"], reverse=True)]
