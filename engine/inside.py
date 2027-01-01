"""Does the job pass anywhere inside what is known of its object? And if not: which number decides?

An object's numbers come with a low and a high end where somebody gave one (objects.py): the bench's repeats, a
maker's tolerance, a guess with its doubt. A job that names the object is run across those ranges: at their ends and
spread between. This file reads those runs and says one of two things.

    Passes anywhere inside what was measured of the Bracket B12: width 36 to 40 mm, weight 205 to 215 g. 24 of 24 runs.

    Does not pass everywhere inside what is known of the Bracket B12: 9 of 24 runs failed. The friction decides: every
    run at 0.41 or less failed and every run at 0.47 or more passed. It is a guess (0.3 to 0.8): measure it.

"What was measured" is said only when every number that was varied is given as measured; otherwise it is "what is
known", and each number carries its word. A number with one reading has no range and is run at that value: the
sentence says so. "Decides" is said of a number only when it alone separates every failure from every pass among the
runs made. Where no number does that, the sentence says so and names none.

Nothing is run here and nothing is fitted: these are statements about the runs handed in. How often they hold on
fresh runs inside the same ranges was counted (engine/jobs/README.md, "Inside what is known").
"""
from . import objects

ORDER = ("size", "depth", "height", "mass", "grip")


PLACES = dict(size=1, depth=1, height=1, mass=0, grip=2)     # how a person says each: 37.5 mm, 212 g, 0.42


def _amount(key, v, more=0):
    return f"{round(v, PLACES[key] + more):g} {objects.UNITS[key]}".strip()


def _given(key, v):
    """A number of the object as it was given, not rounded for saying."""
    return f"{round(v, 4):g} {objects.UNITS[key]}".strip()


def _pair(key, a, b):
    """Two values that differ, said so that they still differ: 0.42 and 0.43, or 0.415 and 0.418."""
    more = next((m for m in range(4) if round(a, PLACES[key] + m) != round(b, PLACES[key] + m)), 3)
    return _amount(key, a, more), _amount(key, b, more)


def _listed(words):
    return words[0] if len(words) == 1 else ", ".join(words[:-1]) + " and " + words[-1]


def _span(key, pair):
    return f"{objects.CALLED[key]} {round(pair[0], 4):g} to {_given(key, pair[1])}"


def _grouped(known, word):
    """width 36 to 40 mm and weight 205 to 215 g, measured; friction 0.3 to 0.8, guessed"""
    by = {}
    for n in known:
        by.setdefault(n["basis"], []).append(_span(n["key"], (n["low"], n["high"])))
    if len(by) == 1 and next(iter(by)) == word:
        return _listed(next(iter(by.values())))
    return "; ".join(f"{_listed(spans)}, {basis}" for basis, spans in by.items())


def _split(key, runs):
    """How this one number separates the failures from the passes among the runs: dict(side, fails, passes, clean).
    side "low": the failures lie at the low end. fails: the value nearest the passes at which a run failed; passes: the
    value nearest the failures at which a run passed. clean: every run on the failing side of the gap failed."""
    bad = [s[key] for s, ok in runs if not ok]
    good = [s[key] for s, ok in runs if ok]
    if not bad or not good:
        return None
    if max(bad) < min(good):
        return dict(side="low", fails=max(bad), passes=min(good), clean=True)
    if min(bad) > max(good):
        return dict(side="high", fails=min(bad), passes=max(good), clean=True)
    # not clean: still, are all failures on one side of every pass-free stretch? Only "all failures below the highest pass" is worth saying
    if max(bad) < max(good) and min(bad) <= min(good):
        return dict(side="low", fails=max(bad), passes=None, clean=False)
    if min(bad) > min(good) and max(bad) >= max(good):
        return dict(side="high", fails=min(bad), passes=None, clean=False)
    return None


def _edge(key, cut):
    low = cut["side"] == "low"
    if cut["passes"] is None:
        return f"{_amount(key, cut['fails'])} or {'less' if low else 'more'}", ""
    fails, passes = _pair(key, cut["fails"], cut["passes"])
    return f"{fails} or {'less' if low else 'more'}", f"{passes} or {'more' if low else 'less'}"


def _tied(n, cut, known, runs):
    """The other numbers that sat in one half of their range in every failed run. Then this number's clean split shows
    nothing about it alone: the failures may need the other one too."""
    bad = [s for s, ok in runs if not ok]
    out = []
    for m in known:
        if m is n:
            continue
        mid = (m["low"] + m["high"]) / 2
        if all(s[m["key"]] < mid for s in bad) or all(s[m["key"]] > mid for s in bad):
            out.append(m)
    return out


def _advice(n, cut):
    """What to do about a number that decides, by where it is from."""
    name, span = objects.CALLED[n["key"]], f"{round(n['low'], 4):g} to {_given(n['key'], n['high'])}"
    need = f"{'above' if cut['side'] == 'low' else 'below'} about {_pair(n['key'], cut['fails'], cut['passes'])[1]}" if cut.get("passes") is not None else ""
    holds = f" {need[0].upper() + need[1:]} the job passed in every run." if need else ""
    if n["basis"] == "guessed":
        return f"The {name} is a guess ({span}): measure it." + holds
    if n["basis"] == "published":
        return f"The {name} is a published figure ({span}), too wide to tell: measure it on your own part." + holds
    return f"The {name} was measured as {span}, and inside that the job goes both ways: measure it more closely, or change the job." + holds


def judge(whole, wide, runs, other=(), has=None):
    """whole: the object (objects.thing, objects.own or a saved one). wide: {key: (low, high)}, the ranges the runs were
    drawn from. runs: [(settings, passed)], every run made. other: names of ranges that are not the object's (the job's
    own, like where the part starts), in words, for the sentence. has: the settings the job has, if not every number of
    the object is one (the stack has no friction): the others are left out.
    Returns None if none of the object's ranges was run, else dict(holds, passed, total, line, more, shown, decides, numbers,
    fixed, partly, unrun, and either or together if there are such): line is the sentence, more the sentences after it, decides the key
    that separates failures from passes, either the ones that each separate them so that the runs cannot tell which decides, numbers the object's numbers
    that were varied (key, value, low, high, basis), fixed the ones with one reading, partly the ones run over less
    than their whole range, unrun the ones with a range that was not run at all. shown says of each line of more whether
    the page shows it ("show") or may fold it away ("fold": what explains and does not decide)."""
    f, runs = whole["fields"], [(s, bool(ok)) for s, ok in runs]
    known, partly, fixed, unrun = [], [], [], []
    for key in ORDER:
        if key not in f or has is not None and key not in has:
            continue
        n = dict(key=key, value=f[key]["value"], low=f[key]["low"], high=f[key]["high"], basis=objects.BASIS[f[key]["kind"]])
        if not f[key].get("ranged", True) or n["low"] == n["high"]:
            fixed.append(key)
        elif key in wide and wide[key][0] <= n["low"] + 1e-9 and wide[key][1] >= n["high"] - 1e-9:
            known.append(n)
        elif key in wide:
            known.append(dict(n, low=max(n["low"], wide[key][0]), high=min(n["high"], wide[key][1]), of=(n["low"], n["high"])))
            partly.append(key)
        else:
            unrun.append(key)       # it has a range, and the runs kept it at one value
    if not known or not runs:
        return None
    name, total, passed = whole["name"], len(runs), sum(ok for _, ok in runs)
    word = "measured" if all(n["basis"] == "measured" for n in known) else "known"
    what = "what was measured" if word == "measured" else "what is known"
    out = dict(holds=passed == total, passed=passed, total=total, decides=[], numbers=known, fixed=fixed, partly=partly, unrun=unrun, more=[])
    folded = []
    fold = lambda text: (folded.append(len(out["more"])), out["more"].append(text))      # a line the page may fold away: it explains, it does not decide
    spans = _grouped(known, "measured" if word == "measured" else None)
    if out["holds"] and (partly or unrun):
        out["line"] = f"Passes everywhere it was run, which is not all of {what} of the {name}: {spans}. {passed} of {total} runs."
    elif out["holds"]:
        out["line"] = f"Passes anywhere inside {what} of the {name}: {spans}. {passed} of {total} runs, at the ends of these ranges and spread between."
    else:
        out["line"] = f"Does not pass everywhere inside {what} of the {name} ({spans}): {total - passed} of {total} runs failed."
        cuts = {n["key"]: _split(n["key"], runs) for n in known}
        clean = [n for n in known if cuts[n["key"]] and cuts[n["key"]]["clean"]]
        if not passed:
            out["more"].append("It failed in every run, so no number of the object decides: the job fails for another reason.")
        elif total - passed == 1:
            # One failure sorts cleanly by whichever number happens to be largest or smallest in it. That shows nothing.
            lone = next(s for s, ok in runs if not ok)
            out["more"].append(f"One run failed, at {_listed([f'{objects.CALLED[n["key"]]} {_given(n["key"], lone[n["key"]])}' for n in known])}. One failure does not show which number decides.")
        elif len(clean) > 1:
            # Each of several numbers sorts the failures from the passes on its own: these runs cannot say which one it is.
            out["either"] = [n["key"] for n in clean]
            out["more"].append(f"The {_listed([objects.CALLED[n['key']] for n in clean])} each separate the failures from the passes, so these runs cannot tell which of them decides. "
                               "More runs would: the page draws other points each time the seed is changed.")
        elif clean and (tied := _tied(clean[0], cuts[clean[0]["key"]], known, runs)):
            # Every failure also sat at one end of another number, so the runs cannot tell the two apart. Counted on
            # fresh runs (29 December 2026): a block that "failed at 3000 g" in runs that all had friction 0.1 was said
            # to turn on its weight alone, and 6 of 19 fresh runs under that weight failed, each with little friction.
            n = clean[0]
            both = [n] + tied
            ends = _listed([f"{objects.CALLED[m['key']]} {_given(m['key'], min(s[m['key']] for s, ok in runs if not ok))}" + ("" if min(s[m['key']] for s, ok in runs if not ok) == max(s[m['key']] for s, ok in runs if not ok)
                            else f" to {_given(m['key'], max(s[m['key']] for s, ok in runs if not ok))}") for m in both])
            out["together"] = [m["key"] for m in both]
            # For runs that would tell them apart (ranges.one_at_a_time): each number's end where the failures sat, and its other end.
            # The ends are those of the ranges that were run, which can be wider than what is known of the object.
            span = lambda m: tuple(wide[m["key"]])
            worst = lambda m: span(m)[0] if sum(s[m["key"]] for s, ok in runs if not ok) / (total - passed) < sum(span(m)) / 2 else span(m)[1]
            out["tell"] = {m["key"]: [worst(m), span(m)[1] if worst(m) == span(m)[0] else span(m)[0]] for m in both}
            out["more"].append(f"Every run that failed had {ends} at once, so these runs cannot tell which of them decides, or whether it takes them together.")
            fold(f"Runs that change one of them at a time would tell: `one at a time: {', '.join(m['key'] for m in both)} by 10 20 30 percent` under `survive:` in the job file.")
        elif clean:
            out["decides"] = [n["key"] for n in clean]
            for n in clean:
                there, safe = _edge(n["key"], cuts[n["key"]])
                out["more"].append(f"The {objects.CALLED[n['key']]} decides: every run at {there} failed and every run at {safe} passed.")
                cut = cuts[n["key"]]
                if abs(cut["passes"] - cut["fails"]) > 0.1 * (n["high"] - n["low"]):      # a wide stretch nobody ran: the limit is somewhere in it
                    a, b = sorted(_pair(n["key"], cut["fails"], cut["passes"]), key=lambda v: float(v.split()[0]))
                    fold(f"Between {a} and {b} no run was made, so where the limit lies in between is not known.")
                out["more"].append(_advice(n, cut))
            rest = [objects.CALLED[n["key"]] for n in known if n not in clean]
            if rest and len(clean) == 1:
                fold(f"The {_listed(rest)} made no difference inside {'its range' if len(rest) == 1 else 'their ranges'}: on the passing side of the {objects.CALLED[clean[0]['key']]} every run passed.")
        else:
            # No number alone. Two things were tried here and taken out again, because on fresh runs they were wrong too
            # often (29 December 2026, 71 jobs): "two numbers decide together" (3 of 12 fresh runs at the named end
            # passed) and "the number to measure first" (5 of 34 fresh runs beyond its failures failed). Twenty runs
            # do not carry a rule in two numbers. So this says only that no one number sorts them.
            out["more"].append("No one number of the object separates the failures from the passes: runs failed and passed side by side across each range.")
            if other:
                out["more"].append(f"The job also varies {_listed(list(other))}, which may be what decides.")
    if partly:
        fold("Run over part of its range only: " + _listed([f"the {objects.CALLED[n['key']]} ({round(n['low'], 4):g} to {_given(n['key'], n['high'])} of {round(n['of'][0], 4):g} to {_given(n['key'], n['of'][1])})"
                                                                           for n in known if n["key"] in partly]) + ". Outside that nothing is said.")
    if unrun:
        fold(f"The {_listed([objects.CALLED[k] for k in unrun])} {'has a range that was' if len(unrun) == 1 else 'have ranges that were'} not run: "
                           f"{'it' if len(unrun) == 1 else 'they'} stayed at one value. About the rest of {'that range' if len(unrun) == 1 else 'those ranges'} nothing is said.")
    if fixed:
        fold(f"The {_listed([objects.CALLED[k] for k in fixed])} {'has one reading and no range, so it was' if len(fixed) == 1 else 'have one reading each and no range, so they were'} run at that value only.")
    guessed = [objects.CALLED[n["key"]] for n in known if n["basis"] == "guessed"]
    if out["holds"] and guessed:
        fold(f"The range of the {_listed(guessed)} is a guess, not a measurement.")
    out["shown"] = ["fold" if i in folded else "show" for i in range(len(out["more"]))]
    return out


def find(name):
    """The object a run's config names: the library's, or one saved from the page. None if neither has it."""
    if not isinstance(name, str) or not name:
        return None
    key = objects.find(name)
    if key:
        return objects.thing(key)
    return next((t for t in objects.saved() if t["name"].lower() == name.lower()), None)


def apart(tell, runs):
    """What runs that changed one number at a time show (ranges.one_at_a_time), in sentences. tell: {key: [the end where
    the failures sat, the other end]}; runs: [(settings, passed)]. Each number was tried two ways: taken off its bad end
    while the others stayed on theirs, and put on its bad end while the others were at their good ends.
    Returns dict(line, more, decides, together): decides the numbers that fail the job alone, together the ones it takes
    at once. Says only what these runs did, with the values."""
    keys = list(tell)
    name = lambda k: objects.CALLED[k]
    at = lambda s, k: "bad" if s[k] == tell[k][0] else "good" if s[k] == tell[k][1] else "between"
    runs = [(s, bool(ok)) for s, ok in runs]
    worst = [ok for s, ok in runs if all(at(s, k) == "bad" for k in keys)]
    best = [ok for s, ok in runs if all(at(s, k) == "good" for k in keys)]
    out = dict(decides=[], together=[], more=[])
    ends = _listed([f"{name(k)} {_given(k, tell[k][0])}" for k in keys])
    if not worst or any(worst):
        out["line"] = f"With {ends} at once it passed this time, so the earlier failures do not repeat with other seeds. These runs tell nothing more."
        return out
    if best and not all(best):
        out["line"] = f"It failed with {ends} at once, and also with all of them at their other ends, so something else decides."
        return out
    alone, freed = {}, {}
    for k in keys:
        others_good = [(s[k], ok) for s, ok in runs if all(at(s, o) == "good" for o in keys if o != k) and at(s, k) != "good"]
        others_bad = [(s[k], ok) for s, ok in runs if all(at(s, o) == "bad" for o in keys if o != k) and at(s, k) != "bad"]
        alone[k] = [v for v, ok in others_good if not ok]           # values of k at which it failed though the others were at their good ends
        freed[k] = [v for v, ok in others_bad if ok]                # values of k at which it passed though the others were at their bad ends
    lone = [k for k in keys if tell[k][0] in alone[k]]
    needed = [k for k in keys if freed[k]]
    out["line"] = f"It failed with {ends} at once."
    if len(lone) == 1 and needed == lone:
        k = lone[0]
        rest = [o for o in keys if o != k]
        near = min(freed[k], key=lambda v: abs(v - tell[k][0]))
        out["decides"] = [k]
        out["more"].append(f"The {name(k)} decides: at {_given(k, tell[k][0])} it failed even with the {_listed([name(o) for o in rest])} at {'its' if len(rest) == 1 else 'their'} other end, "
                           f"and at {_given(k, near)} it passed with {'it' if len(rest) == 1 else 'them'} at {'its' if len(rest) == 1 else 'their'} worst.")
    elif not lone and len(needed) >= 2:
        out["together"] = needed
        idle = [o for o in keys if o not in needed]
        # Where it first passed as each was taken off its bad end, the others still on theirs. Counted on fresh runs
        # (30 December 2026, four jobs): of 118 runs at or beyond one of these values, 118 passed.
        near = {k: min(freed[k], key=lambda v: abs(v - tell[k][0])) for k in needed}
        once = " or ".join(f"the {name(k)} was {_given(k, near[k])} or {'less' if tell[k][0] > tell[k][1] else 'more'}" for k in needed)
        out["more"].append(f"It takes the {_listed([name(k) for k in needed])} together: with only one of them at its bad end it passed. With all of them there it passed once {once}.")
        if idle:
            out["more"].append(f"The {_listed([name(k) for k in idle])} made no difference in these runs.")
    else:
        said = []
        for k in keys:
            said.append(f"the {name(k)} alone at {_given(k, tell[k][0])} " + ("failed" if tell[k][0] in alone[k] else "passed") + ", and off its bad end with the others still on theirs it "
                        + (f"passed from {_given(k, min(freed[k], key=lambda v: abs(v - tell[k][0])))}" if freed[k] else "still failed"))
        out["more"].append("These runs do not come to one answer: " + "; ".join(said) + ".")
    return out
