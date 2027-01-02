"""Whether a hand still has its thing, for a job that adds up over many readings (carry, loosejar)."""


def keeps(task, m, hand, name):
    """(still has it, touches it now). A finger pressed on a thing can show no touch for a moment though nothing moves. The longest such gap
    we found was 42 ms, the shortest real letting go 172 ms. So up to four readings in a row (80 ms, about midway) may miss it. What moves
    meanwhile counts only once the touch is back."""
    missed, on = task.__dict__.setdefault("missed", {}), task.holds(m, hand, name)
    missed[hand, name] = 0 if on else missed.get((hand, name), 9) + 1
    return missed[hand, name] <= 4, on
