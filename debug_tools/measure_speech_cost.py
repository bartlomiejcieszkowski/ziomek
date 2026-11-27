"""One speech family, timed from a cold process: what it costs to bring up and to speak.

The point of this script is that a load time and a speak time are not one number, and that a
seconds figure alone hides whether the machine was busy or merely waiting. So each step reports
wall seconds next to the CPU seconds the process actually spent, which makes a multi-threaded step
visible: CPU above wall means several cores were used, CPU far below wall means waiting on a disk
or a download. The total is fine-grained, the split between user time and kernel time only as fine
as the C runtime's clock ticks (see `cpu_seconds`).

A run is meant to be repeated and the first repeat discarded, because the first run of a family
may fetch weights over the network, and a fetched weight is not a load time.

    uv run python debug_tools/measure_speech_cost.py --engine kokoro_onnx \
        --model kokoro-v1.0 --voice af_heart \
        --cache-dir C:/Users/Bart/AppData/Local/ziomek/cache

Answers one JSON object per line on stdout, so several runs can be gathered by a caller.

Not measured, and stated so nobody reads it as measured: retired instruction counts. Windows
exposes those only through ETW or performance counters, which this does not read. CPU seconds at
the nominal clock are printed as a derived estimate and labelled as such.
"""

from __future__ import annotations

import argparse
import importlib
import json
import os
import sys
import time

BASE_CLOCK_HZ = 2_880_000_000  # The nominal clock of this machine's CPU, read from the registry.

TEXT = "The machine stops, and the world goes quiet."

# The package each family imports when it is brought up; timed apart from the load so a slow
# import is not read as slow weights.
ENGINE_PACKAGE = {
    "pocket_tts": "pocket_tts",
    "kokoro_onnx": "kokoro_onnx",
    "kokoro": "kokoro",
}


def cpu_seconds() -> tuple[float, float, float]:
    """This process's CPU so far, as total, user and system seconds.

    Two sources, because neither alone is enough. `time.process_time()` answers the total with fine
    resolution, which is what a short step needs. `os.times()` answers user and system apart, which
    is what tells a compute-bound step from one spending its time in the kernel, but it comes from
    the C runtime at clock-tick resolution (about 15 ms here), so a step shorter than that reads 0.0
    in each and only the total shows anything.

    The kernel's own counters were tried first and are not usable from this process: calling
    `kernel32.GetProcessTimes` through ctypes ended the run there and then, with no traceback and an
    exit status of 127, whatever the argument types were stated as. That is why the split comes from
    the C runtime instead.
    """
    total = time.process_time()
    times = os.times()
    return total, times.user, times.system


class Step:
    """One stage of bringing up and using a family, timed on the wall and on the CPU."""

    def __init__(self, name: str) -> None:
        self.name = name
        self._wall_start = time.perf_counter()
        self._cpu_start = cpu_seconds()

    def answer(self, **extra: object) -> dict[str, object]:
        wall = time.perf_counter() - self._wall_start
        total_now, user_now, system_now = cpu_seconds()
        total = total_now - self._cpu_start[0]
        user = user_now - self._cpu_start[1]
        system = system_now - self._cpu_start[2]
        answer: dict[str, object] = {
            "step": self.name,
            "wall_s": round(wall, 4),
            # The fine-grained figure; the split below is at clock-tick resolution.
            "cpu_total_s": round(total, 4),
            "cpu_user_s": round(user, 4),
            "cpu_system_s": round(system, 4),
            # A number above one means more than one core was busy during this step.
            "cores_busy_mean": round(total / wall, 2) if wall > 0 else None,
        }
        answer.update(extra)
        return answer


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--engine", required=True, choices=sorted(ENGINE_PACKAGE))
    parser.add_argument("--model", default=None)
    parser.add_argument("--voice", required=True)
    parser.add_argument("--cache-dir", default=None)
    parser.add_argument("--text", default=TEXT)
    parser.add_argument("--spoken-twice", action="store_true", help="Speak once more, so a warm step is visible.")
    args = parser.parse_args()

    from ziomek.tts.engines import family_named

    steps: list[dict[str, object]] = []

    step = Step("process_start")
    family = family_named(args.engine)
    steps.append(step.answer())
    if family is None:
        print(json.dumps({"engine": args.engine, "error": "no such speech family in this app"}))
        return 1

    step = Step("import_package")
    importlib.import_module(ENGINE_PACKAGE[args.engine])
    steps.append(step.answer())

    step = Step("make_instance")
    instance = family.make(args.model, cache_dir=args.cache_dir)
    steps.append(step.answer(key=instance.key))

    step = Step("load_cold")
    # As a run brings a model up, so the figure covers the same path an entrance takes.
    instance.load(model=instance.model_name)
    steps.append(step.answer(state=instance.state, ready=bool(instance.ready)))

    step = Step("voice_state")
    state = instance.voice_state(args.voice)
    steps.append(step.answer())

    step = Step("speak_cold")
    audio = instance.speak(state, args.text)
    samples = len(audio)
    steps.append(step.answer(samples=samples, sample_rate=instance.sample_rate))

    if args.spoken_twice:
        step = Step("speak_warm")
        audio = instance.speak(state, args.text)
        steps.append(step.answer(samples=len(audio)))

    print(
        json.dumps(
            {
                "engine": args.engine,
                "model": instance.model_name,
                "voice": args.voice,
                "logical_processors": os.cpu_count(),
                "base_clock_hz": BASE_CLOCK_HZ,
                "steps": steps,
            }
        )
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
