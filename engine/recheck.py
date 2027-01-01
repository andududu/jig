"""Has the engine changed under an answer sheet? Run some of its jobs again and compare.

    python -m engine.recheck truth/report2.jsonl [how many per job]

Prints, per job, how many runs now come out differently (passed then, fails now, or the other way).
A job with any should have its measurements and its rows on the answer sheets redone before a number is quoted.
"""
import json
import random
import sys
from collections import Counter, defaultdict

from .measure import one

if __name__ == "__main__":
    rows = [json.loads(x) for x in open(sys.argv[1])]
    per = int(sys.argv[2]) if len(sys.argv) > 2 else 20
    random.Random(0).shuffle(rows)
    by = defaultdict(list)
    for r in rows:
        if not r.get("error") and len(by[r["config"]["task"]]) < per:
            by[r["config"]["task"]].append(r)
    tally, lines = Counter(), []
    for task, some in by.items():
        for r in some:
            now = one(r["config"])
            same = bool(now.get("passed")) == r["passed"]
            tally[task, same] += 1
            if not same:
                c = r["config"]
                lines.append(f"  {task} {c['body']} {c['brain']} seed={c['seed']} " + " ".join(f"{k}={v:g}" for k, v in c["settings"].items()) + f": {'passed' if r['passed'] else 'failed'} then, now {'passes' if now.get('passed') else 'fails'}. {now.get('why') or now.get('error') or ''}")
        print(f"{task:<9} {tally[task, False]} of {len(some)} came out differently", flush=True)
    print("\n".join(lines))
