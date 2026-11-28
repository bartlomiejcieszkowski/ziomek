# `ziomek benchmark run speed` — Design

**Date:** 2026-11-28
**Status:** approved in conversation, written up here for the build
**Plan:** `docs/superpowers/plans/2026-11-28-speed-benchmark-command.md`

## What is asked for

User said (m07003): **"do we have possibility to benchmark only text generation? this would be useful"** — meaning: measure how fast a speech family speaks, with no transcription in the way. Then (m07006): **"but this is part of debug tools, not bench command"**, which set the placement: this belongs to `ziomek benchmark`, not to `debug_tools`. Then (m07025): **"yes, i want cost runs kept"**, and after naming was raised, (m07034): **"`speed` it is"** with **"1st one, speaking only + one load figure per family printed beside the table"**.

The existing state that provoked it:

- `debug_tools/measure_speech_cost.py` measures with no listener, but as one line per step (`import_package`, `load_cold`, `speak_cold`, `speak_warm`) for one family per process. It is where the "Pocket TTS costs a thirtieth of Kokoro's cycles" figures came from, and it answers nothing about a page of lines.
- `benchmark run tts` starts a listener inside the same process, and its rows' `gen_time_ms` are speech-only timings polluted by whisper running between takes (Kokoro's per-line speak times moved 14.21 s → 23.24 s between two hearing models, which no voice does on its own).
- `src/ziomek/tts/benchmark.py` is a speak-only benchmark that already prints a realtime speed factor, but it imports `PocketTTSInstance` directly — it cannot measure a Kokoro family — it is not reachable from `ziomek benchmark run`, its texts are three hardcoded strings, and it stores nothing.

## Goal

`ziomek benchmark run speed` speaks the same lines an accuracy run measures over, for each named family and voice, several times, and states for each line: wall time, CPU user/system time, seconds of audio produced, and the realtime factor derived from those. One bring-up figure per family is reported beside the table. The result is stored in the existing benchmark store as a run of kind `speed`, so a later run can be compared against it.

## Non-goals

- Accuracy in any form. A speed run never transcribes, and nothing here ranks a voice by how well it was heard.
- RMS and peak amplitude (what `ziomek/tts/benchmark.py` also printed). Those are an audible-clipping check, worth their own small feature; folding them in here would make a speed run answer two unrelated questions.
- Retired instruction counts. Windows exposes them only through ETW or performance counters; this does not read them. That limitation is written into the module docstring so nobody reads CPU time as instruction counts.
- Cold-process import attribution (`debug_tools/measure_speech_cost.py` keeps that job).

## Shape

A new module `src/ziomek/benchmark/speed.py`:

```python
def lines_for(categories: list[str] | None) -> list[tuple[str, str, str]]
def measure_bring_up(instance) -> dict[str, Any]
def measure_takes(instance, voice_cache, voice: str, lines: list[tuple[str, str, str]],
                  iterations: int) -> list[dict[str, Any]]
def measure_speed(models: list[str], voices: list[str], categories: list[str] | None,
                  iterations: int, cache_dir: str | None = None) -> dict[str, Any]
def realtime_factor(rows: list[dict[str, Any]]) -> float | None
def print_speed_table(result: dict[str, Any]) -> None
def main(models=None, voices=None, categories=None, iterations=3, cache_dir=None,
         store=False, store_dir="benchmarks", log_level="WARNING") -> BenchmarkRun | None
```

`measure_speed` resolves each named word with `family_named(engine)` — one instance per named family — because the run must be able to name which family refused, and because `build_speech` resolves a bare name to the first family and truncates a list outside dev mode. A family is brought up once, then speaks each line for each voice, `iterations` times.

Wall time from `time.perf_counter()`, CPU from `os.times()` user and system. **Not** `kernel32.GetProcessTimes` through ctypes: that call ends the process there and then (exit 127, no traceback), measured earlier. A step shorter than one CPU tick reads `0.0` and is written as `0.0`, not hidden.

Row keys, exactly: `kind` (`"speed"`), `tts_model`, `voice`, `category`, `text`, `source`, `take`, `wall_s`, `cpu_user_s`, `cpu_system_s`, `audio_s`, `sample_rate`. A speaking failure carries `"failed": True` and `"detail"` and no timing keys. Seconds of audio are `samples / instance.sample_rate`; the realtime factor is audio seconds over wall seconds, **computed when printing**, never stored, so a row cannot contradict its own numbers.

Bring-up figures state `tts_model`, `state`, `wall_s`, `cpu_user_s`, `cpu_system_s` and are written into the store as rows with `"category": "bring up"` and no voice. That choice is deliberate and stated in `main`'s docstring: a load figure is a measured thing, and keeping it among the rows avoids a store field that only one kind of run fills.

## CLI

`ziomek benchmark run speed --tts-models … --voices … --categories … --iterations 3 --cache-dir … [--store] [--store-dir benchmarks] [--log-level …]`, mirroring the accuracy parser's flags exactly (`--tts-models` goes through `named_tts_models`, as in `benchmark_run_cmd`'s `tts` branch). `ziomek benchmark run` with no type prints help, which now names three kinds instead of two.

## Storage and reading

`BenchmarkRun` gains one field, `kind: str = ""`. An empty kind means an accuracy run, so every run already in `benchmarks/` keeps its meaning and its file is untouched. `create_run` takes `kind: str = ""`.

- `benchmark list` states the kind for anything that is not accuracy, and beside a speed run's models prints its realtime factor.
- `benchmark diff` refuses across kinds: `diff_runs` answers a `kind_mismatch` reason naming both runs and their kinds, and `print_diff` prints that reason instead of computing word-error deltas over nothing. Same-kind speed runs diff on wall, CPU and audio seconds.
- A combination that could not be spoken gets its own `not_measured` entry shaped `{"tts_model", "voice", "state", "detail"}` from the start. This is defect 6 of the accuracy path (`DEFECTS.md` §6), where `not_measured` is built per model only, so a voice that does not exist in a family leaves no trace; the new run gets the finer shape now, and fixing the accuracy path stays its own change.

## Errors and honesty

A family that does not come ready records its own `state` and `detail`; a name that is not a family records `"<engine> names no speech family this app answers"`; a voice a family does not hold records `"no such voice name in <engine>"`. Nothing exits non-zero because one combination failed — the run states what it did not measure, and an empty run prints `measured nothing (…)`, which is the behavior `48d8d472` established for accuracy runs.

## Testing

Red-first, one behavior per test, fakes for families and instances so no weights are needed: timing rows for a spoken line and per-take repetition; a failed speak keeping its reason and dropping its timings; bring-up measured once per family; a voice a family does not holding being named rather than silently skipped; realtime factor from summed audio over summed wall, and `None` when nothing spoke; the table naming both kinds of time and the voice; the CLI passing each name through, including `--cache-dir`; the store keeping a kind, an old run reading as accuracy, a list naming the kind, and a cross-kind diff refusing.

## Measured before it is called done

Two families, `pocket_tts/english_2m_refl_2026-10` with `cosette` and `kokoro_onnx` with `af_heart`, three categories, three iterations, offline, once with `--store`, then repeated. The tables, the realtime factors and the bring-up figures go into `benchmarks/BENCHMARK-2026-11-28.md` with wall beside CPU and a sentence naming what is machine-bound. Both the whole-suite count and the two known flakes are reported as measured, not assumed.

## Naming, settled

`speed` over `perf`: the figure is a speed, and `perf` would make flags and rows read as jargon (`kind: "perf"`). The word `cost` was dropped because it was doing two jobs — what the machine spends, and what the run measured — while the headline number is how fast it speaks.
