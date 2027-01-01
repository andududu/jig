"""Compare pre-run findings with measured simulation outcomes.

    python -m engine.score_check truth/tune.jsonl
    python -m engine.score_check truth/tune.jsonl --reasons-only
"""
import argparse
import json
import re
from collections import Counter, defaultdict
from pathlib import Path

# Check even the kinds that never raised a finding in this batch.
KINDS = {"aim", "squeeze", "press", "pull", "reach", "opening", "range", "file"}


def reasons(rows):
    totals, failed = Counter(), Counter()
    sentences = defaultdict(Counter)
    for row in rows:
        task = row["config"]["task"]
        totals[task] += 1
        if not row["passed"]:
            failed[task] += 1
            sentences[task].update(re.split(r"(?<=[.!?])\s+", row["why"].strip()))
    print("Failures in simulation")
    for task in sorted(totals):
        print(f"{task}  {failed[task]} of {totals[task]} failed")
        for sentence, count in sentences[task].most_common():
            print(f"  {count:5}  {sentence}")


def score(rows, checker):
    """Count each job once in each row. A warning alone leaves the job allowed."""
    predictions = [checker.check(row["config"]) for row in rows]
    kinds = sorted(KINDS | {f["kind"] for findings in predictions for f in findings if f["level"] != "note"})
    counts = {kind: [0, 0, 0, 0] for kind in [*kinds, "TOTAL"]}
    answers = {label: [0, 0] for label in ("Will fail", "Too close to call", "Nothing stops it", "Not checked")}
    wrong = []
    for row, findings in zip(rows, predictions):
        refused = {f["kind"] for f in findings if f["level"] == "error"}
        failed = "error" in row or not row["passed"]
        if refused:
            answer = "Will fail"
        elif any(f["level"] == "warning" for f in findings):
            answer = "Too close to call"
        elif any(f["kind"] == "unknown" for f in findings):
            answer = "Not checked"
        else:
            answer = "Nothing stops it"
        answers[answer][0 if failed else 1] += 1
        mistakes = []
        for kind, cells in counts.items():
            total = kind == "TOTAL"
            no = bool(refused) if total else kind in refused
            # An error predicts that the job will fail. For an allowed job,
            # only charge a particular kind if the run shows that failure.
            if no:
                column = 0 if failed else 1
            else:
                missed = failed and (total or checker.shows(kind, row))
                column = 2 if missed else 3
            cells[column] += 1
            if column in (1, 2):
                mistakes.append(kind)
        if mistakes:
            wrong.append(dict(wrong=mistakes, findings=findings, **row))
    return counts, wrong, answers


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("file", type=Path)
    parser.add_argument("--reasons-only", action="store_true")
    args = parser.parse_args()
    with args.file.open() as sheet:
        records = [json.loads(line) for line in sheet]
    rows = [r for r in records if "error" not in r]
    reasons(rows)
    if len(rows) < len(records):
        print(f"\n{len(records) - len(rows)} simulation errors counted separately from task failures")
        for record in records:
            if "error" in record:
                print(json.dumps(record))
    if args.reasons_only:
        return
    from . import check_job
    counts, wrong, answers = score(records, check_job)
    print(f"\n{'Before simulation':20} {'Failed':>8} {'Passed':>8}")
    for answer, (failed, passed) in answers.items():
        print(f"{answer:20} {failed:8} {passed:8}")
    print("\nIn the table below only errors mean no. Warnings still allow the job.")
    print("A miss means the job failed for that reason. TOTAL counts any failure once, including simulation errors.")
    print(f"{'kind':16} {'no, failed':>12} {'no, passed':>12} {'fine, missed':>14} {'fine, clear':>13}")
    for kind, (caught, rejected, missed, clear) in counts.items():
        print(f"{kind:16} {caught:12} {rejected:12} {missed:14} {clear:13}")
    print(f"\n{len(wrong)} jobs with a wrong prediction")
    for record in wrong:
        print(json.dumps(record, ensure_ascii=False))


if __name__ == "__main__":
    main()
