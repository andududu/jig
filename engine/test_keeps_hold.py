"""A hand that misses its thing for a moment still has it; one that lets go doesn't."""
import unittest

from .tasks._keeps import keeps


class Hand:
    def __init__(self, readings):
        self.readings = iter(readings)

    def holds(self, m, hand, name):
        return next(self.readings)


def seen(text):
    """x: has it and touches it, o: has it though the touch is missing, .: let go."""
    hand = Hand(c == "x" for c in text)
    return "".join("x" if on else "o" if kept else "." for kept, on in (keeps(hand, None, 0, "handle") for _ in text))


class KeepsHold(unittest.TestCase):
    def test_four_missed_readings_are_bridged(self):
        self.assertEqual(seen("xx.xx....xx"), "xxoxxooooxx")

    def test_a_fifth_one_is_letting_go(self):
        self.assertEqual(seen("xx.....xx"), "xxoooo.xx")

    def test_nothing_is_held_before_the_first_touch(self):
        self.assertEqual(seen("...x"), "...x")


if __name__ == "__main__":
    unittest.main()
