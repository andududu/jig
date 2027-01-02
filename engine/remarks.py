"""Which of the check's remarks the page gets, and with what reason behind the "i".

A remark (level "note") says something beside the verdict: how often it passed, a load the arm shouldn't carry, a knock that
won't come. Twice on 1 January 2027 a reason was written in check_job.py and never left the server, and everybody took it for shown.
So it goes the other way round here: every sentence is sent, except the ones in REPEATS, which say the short line once more.
A new kind of remark has to be put into LINE, BESIDE or NOT_SHOWN, or test_remarks.py fails.
"""
import re

LINE = ("unknown", "general")      # the first of these is the line above Run
BESIDE = ("load", "knock")      # stand on a line of their own beside the count, whatever the check says otherwise
NOT_SHOWN = dict(               # kinds the page leaves out, and why
    source="where the lines of a job file come from: for the command line",
    tall="nothing against the job: the runs nearest to this part passed, or all but one",
    unused="the form hides a setting this brain doesn't use")
REPEATS = re.compile("|".join((
    r"With (the usual settings|exactly this choice) the .+ (passed this job from .+ starts|has not passed this job from any of .+)",
    r"That is from runs, not from a rule(: nothing else was checked)?", r"Run it to find out", r"So these settings were not checked",
    r"We can't say whether the .+ will pass", r"No limits have been measured for this setup",
    r"How well the brain `.+` finds things was not checked", r"The rest \(grip, force, reach\) was",
    r"The job asks for .+ so nothing measured speaks against it", r"Here it is .+ mm", r"With a spring of .+ worked out from .+ runs",
    r"A knock at .+ s comes before the hand goes down, and this brain follows the button")))
# Why these settings were not checked: said where the robot passes the usual job, which is the half somebody can use. Elsewhere the line says it all.
CAUSE = re.compile(r"There are no rules or measurements yet for .+|This job changed since its rules were measured|The .+ does this job differently since its numbers were measured")
OPEN = re.compile(r"\d+ trial runs don't settle this one\.")      # says itself that it's too close to call, so it may stand in for a warning the page isn't shown
SEEN = ("arm", "opening", "place", "setting")      # warnings whose short line says what was seen or never tried: that is more than OPEN says
USUAL = "though with the usual ones this robot passes the job"


def sentences(text):
    return [x.strip() for x in re.split(r"(?<=\.) (?=[A-Z])", text or "") if x.strip()]


def reason(remark):
    """What its text adds to its short line, or nothing."""
    short = remark.get("short") or ""
    return " ".join(x for x in sentences(remark["text"]) if x not in short and not REPEATS.fullmatch(x.rstrip(".")) and (USUAL in remark["text"] or not CAUSE.fullmatch(x.rstrip("."))))


def line(said, found=()):
    """The remark that stands as the line above Run, or None: what is not known, else where an answer comes from that is no rule.
    If something speaks against the job that the page isn't shown (found is what it is shown), the second only where it says so itself (OPEN) and that warning has nothing better to say (seen)."""
    held = any(p["level"] != "note" and p not in found for p in said)
    return next((p for kind in LINE for p in said if p["kind"] == kind and p not in found and not (held and kind == "general" and (seen(said, found) or not OPEN.fullmatch(p.get("short") or "")))), None)


def seen(said, found):
    """What a warning the page isn't shown has seen happen, in its own short line, or None. That settings were only tried one at a time says least, so it comes last."""
    return min((p["short"] for p in said if p["level"] != "note" and p not in found and p["kind"] in SEEN and p.get("short")), key=lambda x: x.startswith("Settings tried one at a time"), default=None)


def beside(said):
    """The lines beside the count: [dict(short, why)]. What to do about it stands at the end of the reason."""
    return [dict(short=p.get("short") or sentences(p["text"])[0], why=" ".join(filter(None, [reason(p), p.get("fix")]))) for p in said if p["level"] == "note" and p["kind"] in BESIDE]
