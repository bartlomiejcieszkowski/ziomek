"""The longest line a measurement speaks must reach past one window of the listener."""

import re

from ziomek.tts.accuracy import SAMPLE_TEXTS


def test_the_longest_line_measured_reaches_past_the_first_window():
    """A measurement that never leaves the first window measures nothing about long audio.

    The listener installed here works in 30-second windows, so a line spoken in under half a
    minute is heard as one window and the run never shows what happens at a window boundary.
    """
    longest = max(len(re.findall(r"\S+", text)) for _, text, _ in SAMPLE_TEXTS)
    assert longest > 150, f"the longest line measured was {longest} words, which the listener hears inside one window"
