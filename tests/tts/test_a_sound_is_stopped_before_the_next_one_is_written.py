"""Whether one sound is really stopped before another is written, with a stop that takes time.

`RawStreamBackend` says it plays one sound at a time ([src/ziomek/tts/backends/raw_stream.py:184]), and holds
`self._lock` around the write and the wait for the device ([raw_stream.py:201-204]) — but `stream.stop()` sits in
the `finally` **outside** that lock ([raw_stream.py:207-208]). So the first sound releases the lock and stops
afterwards, and a second sound waiting on the lock can be written in between.

That is the ordering `test_a_second_sound_waits_for_the_first_in_the_queue_form` in `tests/tts/test_raw_stream.py`
has been failing by, which this file has long recorded as "the recorder holds `['write', 'write', 'stop', 'stop']`
where the test asks for `['write', 'stop', 'write', 'stop']`" and left unsettled — "whether the lock really spans a
whole play, or the test's expectation is what needs rethinking, has not been settled here". A real device's `stop()`
is not instantaneous, so the window is not theoretical. The tests here make it one by holding a stop open on purpose:
the ordering then stops being a matter of luck.

Nothing here changes what `ziomek` does with a stream or where it holds its lock; these tests only ask for the two
things to be written in the order the class states them.
"""

import io
import threading
from unittest.mock import patch

import numpy as np
import pytest
import soundfile as sf

from ziomek.tts.backends.raw_stream import RawStreamBackend


def wav_bytes(samples, rate):
    """Encode samples as a sound file, keeping the values as they are."""
    buffer = io.BytesIO()
    sf.write(buffer, samples, rate, format="WAV", subtype="FLOAT")
    return buffer.getvalue()


class SlowStopStream:
    """A stream whose stop takes a fixed hold on the first sound to finish writing.

    A device taking its time to come off is the ordinary case; here it is timed, so that a lock released before
    the stop runs can be seen letting a second sound through.
    """

    def __init__(self, recorder, available, held_stop_for: float) -> None:
        self._recorder = recorder
        self._available = available
        self._held_stop_for = held_stop_for
        self._stopped_once = threading.Event()

    @property
    def write_available(self):
        return self._available

    def write(self, data):
        self._recorder.append(("write", len(data), threading.current_thread().name))

    def stop(self):
        name = threading.current_thread().name
        if name == "first":
            # The hold a device would take, in the shape the class leaves unguarded.
            threading.Event().wait(self._held_stop_for)
        self._recorder.append(("stop", None, name))

    def make_available(self, count):
        self._available = count


def _speak_one_sound_at_a_time(backend):
    backend.play(wav_bytes(np.ones(1, dtype=np.float32), 24000), 24000)


def test_a_second_sound_is_not_written_while_the_first_is_still_stopping():
    """One sound at a time has to include the stop, or a sound can begin inside the tail of the one before."""
    recorder = []
    held_stop_for = 0.25

    def open_a_stream(rate, device):
        return SlowStopStream(recorder, 4, held_stop_for)

    backend = RawStreamBackend()
    with patch("ziomek.tts.backends.raw_stream.open_stream", side_effect=open_a_stream):
        first = threading.Thread(target=_speak_one_sound_at_a_time, args=(backend,), name="first")
        second = threading.Thread(target=_speak_one_sound_at_a_time, args=(backend,), name="second")
        first.start()
        # The second sound arrives while the first is still stopping, which is the ordinary overlap: a caller
        # asking for the next line does not wait for a device to come off before asking.
        threading.Event().wait(0.05)
        second.start()
        first.join(5)
        second.join(5)

    written_and_stopped = [(entry[0], entry[2]) for entry in recorder]
    assert written_and_stopped == [
        ("write", "first"),
        ("stop", "first"),
        ("write", "second"),
        ("stop", "second"),
    ], f"a sound was written inside the stopping of the one before: {written_and_stopped}"


@pytest.mark.parametrize("held_stop_for", [0.05, 0.25, 0.5])
def test_the_ordering_does_not_depend_on_how_long_a_stop_takes(held_stop_for: float):
    """The stated behavior is stated without a number attached to it."""
    recorder = []

    def open_a_stream(rate, device):
        return SlowStopStream(recorder, 4, held_stop_for)

    backend = RawStreamBackend()
    with patch("ziomek.tts.backends.raw_stream.open_stream", side_effect=open_a_stream):
        first = threading.Thread(target=_speak_one_sound_at_a_time, args=(backend,), name="first")
        second = threading.Thread(target=_speak_one_sound_at_a_time, args=(backend,), name="second")
        first.start()
        second.start()
        first.join(5)
        second.join(5)

    # Nothing here promises *which* of two sounds that arrive together gets the stream; what it promises is
    # that whichever one wrote, its stop comes before another sound is written. So the question is whether
    # the two sounds interleave at all, not who went first.
    names = [entry[2] for entry in recorder]
    assert len(names) == 4, f"both sounds were not written and stopped: {names}"
    assert names[0] == names[1], f"a sound was written inside the stopping of the one before: {names}"
    assert names[2] == names[3], f"a sound was written inside the stopping of the one before: {names}"
