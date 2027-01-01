"""Try the fixes the check offers, in real runs.

    python -m engine.score_fix truth/tune.jsonl [how many jobs]

For jobs on an answer sheet that the check says will fail, apply each change it offers with
"the check gives the job a clean bill" and run it. A fix is right if the run then does the job.
Runs go one at a time through the shared slots. Everything is simulated.
"""
import json
import random
import sys
from collections import Counter

from .check_job import check_text
from .job import write
from .measure import one

if __name__ == "__main__":
    rows = [json.loads(x) for x in open(sys.argv[1])]
    random.Random(0).shuffle(rows)
    want, done, tally, wrong = int(sys.argv[2]) if len(sys.argv) > 2 else 40, 0, Counter(), []
    for r in rows:
        if done >= want or r.get("error") or r["passed"]:
            continue
        found = check_text(write(r["config"]))["job"]
        bad = [p for p in found.problems if p.level == "error" and p.changes]
        if not bad or len([p for p in found.problems if p.level != "note"]) > 1:
            continue        # only jobs with one thing wrong: there a fix must make the job pass
        done += 1
        for change in bad[0].changes[:2]:
            c = r["config"]
            tried = dict(c, settings=dict(c["settings"], **change.get("settings", {})), brain=change.get("brain", c["brain"]), body=change.get("body", c["body"]),
                         **({"force": change["force"]} if "force" in change else {}))
            if "body" in change:
                tried.pop("force", None)      # a force belongs to the gripper it was set on
            got = one(tried)
            what = "setting" if "settings" in change else "brain" if "brain" in change else "force" if "force" in change else "arm"
            tally[bad[0].kind, what, bool(got.get("passed"))] += 1
            if not got.get("passed"):
                wrong.append(f"{c['body']} {c['brain']} {c['task']} seed={c['seed']} " + " ".join(f"{k}={v:g}" for k, v in c["settings"].items()) + f" | fix {change} | {got.get('why') or got.get('error')}")
            print(f"\r{done} jobs, {sum(tally.values())} fixes tried", end="", file=sys.stderr, flush=True)
    print(f"\n{done} failing jobs with one thing wrong, {sum(tally.values())} offered fixes tried in real runs")
    total = lambda ok: sum(v for k, v in tally.items() if k[2] == ok)
    print(f"the job then passed: {total(True)}    still failed: {total(False)}")
    for kind, what in sorted({k[:2] for k in tally}):
        print(f"  {kind:<8} change of {what:<8} passed {tally[kind, what, True]:>3}   failed {tally[kind, what, False]:>3}")
    print("\n".join(wrong))
