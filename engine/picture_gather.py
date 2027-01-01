"""Add up a score that was run in parts.

    python -m engine.picture_gather parts/*.json

Each part is a file written by engine.picture_score --output. Prints one line per job, arm, brain and list:
passes out of runs, and the passes by seed.
"""
import collections
import json
import sys

if __name__ == "__main__":
    rows = collections.defaultdict(list)
    for name in sys.argv[1:]:
        for pair, brains in json.load(open(name)).items():
            for brain, entries in brains.items():
                for kind, e in entries.items():
                    rows[pair, brain, kind, e.get("weights", "")] += e["rows"]
    for (pair, brain, kind, weights), runs in sorted(rows.items()):
        seen = {(json.dumps(r["start"], sort_keys=True), r.get("seed", 0)) for r in runs}
        assert len(seen) == len(runs), f"{pair} {brain} {kind}: a run was counted twice"
        by = collections.Counter(r.get("seed", 0) for r in runs if r["passed"])
        seeds = sorted({r.get("seed", 0) for r in runs})
        why = collections.Counter(r["why"][:50] for r in runs if not r["passed"])
        clean = f", {sum(r['cleanly'] for r in runs)} cleanly" if all("cleanly" in r for r in runs) else ""
        print(f"{pair} {brain} {kind}: {sum(r['passed'] for r in runs)} of {len(runs)}{clean}  (by seed {', '.join(f'{s}: {by[s]}' for s in seeds)})  {weights}")
        for reason, n in why.most_common(4):
            print(f"      {n} x {reason}")
