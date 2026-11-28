"""How long a speech family takes to speak, measured with no listener in the way.

A round trip through a transcription says what a voice was heard as. This says what speaking
costed: wall time, CPU time, and the seconds of audio that came out, so the two are not confused.
No retired instruction counts here -- Windows exposes those only through ETW or performance
counters, which this does not read. CPU comes from the process's own clock, so a step which
finished inside one tick reads 0.0 and is written as such.
"""

from __future__ import annotations

import logging
import os
import time
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

KIND = "speed"


def _cpu_seconds() -> tuple[float, float]:
    """User and system CPU seconds spent by this process so far."""
    return os.times().user, os.times().system


def measure_takes(instance, voice_cache, voice: str, lines, iterations: int) -> list[dict[str, Any]]:
    """Speak each line `iterations` times and state what each speaking took.

    The voice is entered through the same cache a run enters it through, so a voice held in memory is
    not counted as part of the cost of speaking a line twice. The figures carry six decimal places,
    because rounding a speaking of forty microseconds to four writes 0.0 and a reader cannot tell that
    from a clock which never ran.
    """
    rows: list[dict[str, Any]] = []
    for category, text, source in lines:
        for take in range(1, iterations + 1):
            row: dict[str, Any] = {
                "kind": KIND,
                "tts_model": instance.key,
                "voice": voice,
                "category": category,
                "text": text,
                "source": source,
                "take": take,
            }
            started = time.perf_counter()
            cpu_before = _cpu_seconds()
            try:
                state = voice_cache.load_voice(voice)
                audio = instance.speak(state, text)
            except Exception as exc:  # a family which cannot speak this line is a figure, not a crash
                row.update({"failed": True, "detail": str(exc)})
                rows.append(row)
                continue
            audio_s = float(np.asarray(audio).shape[0]) / float(instance.sample_rate or 1)
            wall = time.perf_counter() - started
            cpu_after = _cpu_seconds()
            row.update(
                {
                    "wall_s": round(wall, 6),
                    "cpu_user_s": round(cpu_after[0] - cpu_before[0], 6),
                    "cpu_system_s": round(cpu_after[1] - cpu_before[1], 6),
                    "audio_s": round(audio_s, 4),
                    "sample_rate": int(instance.sample_rate or 0),
                }
            )
            rows.append(row)
    return rows


def measure_bring_up(instance) -> dict[str, Any]:
    """State what getting a family ready took, apart from any line it speaks.

    `load` is called whether or not the instance reads as ready, because the figure asked for is what
    it costs to bring the weights in.
    """
    entry: dict[str, Any] = {"tts_model": instance.key, "state": instance.state}
    started = time.perf_counter()
    cpu_before = _cpu_seconds()
    try:
        instance.load(model=instance.model_name)
    except Exception as exc:
        entry.update({"wall_s": 0.0, "cpu_user_s": 0.0, "cpu_system_s": 0.0, "detail": str(exc)})
        return entry
    cpu_after = _cpu_seconds()
    entry.update(
        {
            "state": instance.state,
            "wall_s": round(time.perf_counter() - started, 4),
            "cpu_user_s": round(cpu_after[0] - cpu_before[0], 4),
            "cpu_system_s": round(cpu_after[1] - cpu_before[1], 4),
        }
    )
    return entry
