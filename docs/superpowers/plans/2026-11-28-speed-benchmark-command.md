# `ziomek benchmark run speed` — Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:executing-plans (inline) or superpowers:subagent-driven-development to implement this plan task by task. Steps use `- [ ]` checkboxes for tracking; commit after each task.

**Spec:** `docs/superpowers/specs/2026-11-28-speed-benchmark-command-design.md`

**Goal:** `ziomek benchmark run speed` measures how long a speech family takes to speak, with no listener in the way, and stores the result so a later run can be compared against it.

**Architecture:** a new `src/ziomek/benchmark/speed.py` builds one instance per named family with `family_named`, speaks each line once per take while recording wall and CPU time, prints a table, and hands its rows to the existing store. The store learns one new field, `kind`, so a speed run is never diffed against an accuracy run; `list` shows the kind. `ziomek/tts/benchmark.py`, which measures the same thing for Pocket TTS only, retires into it.

**Tech stack:** Python 3.12, `uv`, argparse (existing `ziomek/cli.py`), the existing benchmark store at `src/ziomek/benchmark/store.py`, pytest with plain function tests.

**Open the plan by reading:** `C:/gh/ziomek/AGENTS.md` and `C:/gh/ziomek_docs/HANDOFF.md` sections 1-2.

---

## Global Constraints

- Run everything through `uv run` (`uv run --no-sync python -m ziomek.cli …`, `uv run pytest …`, `uv run ruff …`). Bare `ruff` is not on PATH on this machine.
- Never push. The operator said (m06201): **"dont push any branches from now on till i say so."** Commit with `--signoff`, no `Co-Authored-By`.
- Tests are named as behavior sentences (`test_a_speed_run_names_the_family_its_lines_came_from`), one asserted behavior each. Write the test, run it, confirm it is red for the reason expected, then write the code.
- New or renamed test files live in `tests/` for store/CLI-level behavior and `tests/tts/` for anything touching speech families.
- Format and lint only files this plan touches: `uv run ruff format <files>` and `uv run ruff check <files>` before each commit. Do not reformat anything else; `ruff format --check .` already fails on two unrelated test files.
- Respect line endings from `.gitattributes` (LF for Python, CRLF for `.bat`/`.cmd`/`.ps1`, LF for `.sh`). Never write Python source containing non-ASCII through a bash heredoc; use the `edit` tool.
- Machine-bound numbers are not committed unless they are written into `benchmarks/*.md` notes; run JSONs stay out of git.
- Wall time and CPU time are reported beside each other everywhere. A number with neither is a bug in this plan.

**Facts this plan depends on, verified in the code today:**

- `ziomek benchmark run` branches on `args.benchmark_type` between `"tts"` and `"stt"` at `src/ziomek/cli.py:103-139`, and the subparsers are built from `src/ziomek/cli.py:305-312` (`benchmark_run_sub = benchmark_run_parser.add_subparsers(dest="benchmark_type")`).
- An instance answers `voice_state(voice)`, `speak(state, text)` with **audio alone**, and states `sample_rate`, `key`, `state`, `detail`, `model_name`. A run reaches the same door through `Speech.cache_of(instance)` (a `VoiceStateCache` per instance, [src/ziomek/tts/accuracy.py:480](file:///C:/gh/ziomek/src/ziomek/tts/accuracy.py#L480)).
- Families come from `ziomek.tts.engines.family_named(word)` and `installed_families()`; `family_named("kokoro_onnx")` answers the family and `family_named("nope")` answers None. **`build_speech` is not used here**, because it resolves a bare name to the first installed family and truncates a list outside dev mode — see Task 3.
- Lines come from `SAMPLE_TEXTS: list[tuple[str, str, str]]` (category, text, source) at `src/ziomek/tts/accuracy.py:36`, with `simple`, `complex`, `names`, `numbers`, `technical` and two entries named `long`.
- The store writes `<store_dir>/<run_id>.json` plus an index, through `def create_run(results, tts_models=None, …, speech_models_asked=None, not_measured=None, *, stt_engine_name="", …) -> BenchmarkRun` at `src/ziomek/benchmark/store.py:225`; `BenchmarkRun.to_dict()` is a plain `asdict`, and `load_run` builds from the dict.
- `list_runs` is at `src/ziomek/benchmark/store.py:392`, the printer loop in `benchmark_list_cmd` at `src/ziomek/cli.py:84-96`, and `diff_runs(run_a_id, run_b_id, store_dir="benchmarks")` at `src/ziomek/benchmark/store.py:416` keys rows on `f"{r.get('engine','')}/{r.get('model','')}/{r.get('category','')}"` while `print_diff` prints `lev_diff`/`wer_diff`.
- CPU time comes from `time.process_time()` and `os.times()`. **Do not call `kernel32.GetProcessTimes` through ctypes: it ends the process there and then with exit status 127 and no traceback.**

---

### Task 1: The store keeps which kind of run a run is

**Files:**
- Modify: `src/ziomek/benchmark/store.py` (`BenchmarkRun` at `:17-73`, `create_run` at `:225-290`)
- Test: `tests/test_the_store_keeps_which_kind_of_run_a_run_is.py` (new)

**Interfaces:**
- Consumes: nothing new.
- Produces: `BenchmarkRun.kind: str` (default `""`, meaning "an accuracy run" for every run written before this change), and `create_run(..., kind: str = "")`. A speed run will say `kind="speed"`.

- [ ] **Step 1: Write the failing tests**

```python
# tests/test_the_store_keeps_which_kind_of_run_a_run_is.py
"""A stored run states what kind of measurement it holds, so a speed run is never read as accuracy."""

from ziomek.benchmark.store import BenchmarkRun, create_run


def test_a_run_written_without_a_kind_is_read_as_accuracy():
    run = BenchmarkRun(run_id="20261128T101010Z", timestamp="2026-11-28T10:10:10+00:00")
    assert run.kind == ""


def test_a_run_kept_as_speed_keeps_that_kind_when_loaded(tmp_path):
    from ziomek.benchmark.store import save_run, load_run

    run = create_run(
        results=[{"tts_model": "pocket_tts", "voice": "cosette", "category": "simple", "wall_s": 0.2}],
        tts_models=["pocket_tts"],
        kind="speed",
    )
    save_run(run, store_dir=str(tmp_path))
    assert load_run(run.run_id, store_dir=str(tmp_path)).kind == "speed"
```

- [ ] **Step 2: Run the tests and read the red**

Run: `uv run pytest tests/test_the_store_keeps_which_kind_of_run_a_run_is.py -q`
Expected: `AttributeError: 'BenchmarkRun' object has no attribute 'kind'` on the first test, and `TypeError: create_run() got an unexpected keyword argument 'kind'` on the second. A red naming anything else means the test asked the wrong thing.

- [ ] **Step 3: Add the field**

In `src/ziomek/benchmark/store.py`, add after the `results` field of `BenchmarkRun`, with the comment stating why an old run carries no kind:

```python
    # A run states what was measured, since a figure read out of a run means nothing without knowing
    # what it was measured over. Runs written before this carry no kind and are read as accuracy.
    kind: str = ""
```

In `create_run`, add `kind: str = "",` immediately after `not_measured: list[dict[str, str]] | None = None,` and pass it through in the constructed `BenchmarkRun(...)` as `kind=kind,`.

- [ ] **Step 4: Run the tests, then the store's own group**

Run: `uv run pytest tests/test_the_store_keeps_which_kind_of_run_a_run_is.py tests/test_benchmark_store.py tests/test_a_stored_benchmark_run_is_listed_once.py -q`
Expected: all pass.

- [ ] **Step 5: Show the change is sensitive, then commit**

Delete `kind=kind,` from `create_run`, rerun, expect the second test to fail with `AssertionError: assert '' == 'speed'`; restore it. Then:

```bash
uv run ruff format src/ziomek/benchmark/store.py tests/test_the_store_keeps_which_kind_of_run_a_run_is.py
uv run ruff check src/ziomek/benchmark/store.py tests/test_the_store_keeps_which_kind_of_run_a_run_is.py
git add src/ziomek/benchmark/store.py tests/test_the_store_keeps_which_kind_of_run_a_run_is.py
git commit --signoff -m "feat(benchmark): a stored run states which kind of measurement it holds"
```

---

### Task 2: The speed engine speaks lines and states what each one cost

**Files:**
- Create: `src/ziomek/benchmark/speed.py`
- Test: `tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py` (new)

**Interfaces:**
- Consumes: `instance.voice_state(voice)` (through a small fake), `instance.speak(state, text)`, `instance.sample_rate`; Task 3 adds `family_named`, `installed_families` and `SAMPLE_TEXTS` from `ziomek.tts.accuracy`.
- Produces:
  - `def measure_takes(instance, voice_cache: VoiceStateCache, voice: str, lines: list[tuple[str, str, str]], iterations: int) -> list[dict[str, Any]]` — one row per (line, take).
  - `def measure_bring_up(instance) -> dict[str, Any]` — one entry stating what getting the instance ready took.
  - Row keys, exactly: `kind` (`"speed"`), `tts_model` (the instance's `key`), `voice`, `category`, `text`, `source`, `take`, `wall_s`, `cpu_user_s`, `cpu_system_s`, `audio_s`, `sample_rate`. A failed speak answers the same row with `"failed": True` and `"detail": str(exc)` and no timing keys.
  - Bring-up entry keys: `tts_model`, `state`, `wall_s`, `cpu_user_s`, `cpu_system_s`; a failed bring-up answers `wall_s: 0.0` and the instance's own `detail`.

- [ ] **Step 1: Write the failing test for a spoken line**

```python
# tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py
"""What a family costs to speak, measured with no listener in the way."""

import numpy as np

from ziomek.benchmark.speed import measure_takes
from ziomek.tts.voice import VoiceStateCache


class Spoken:
    """A speech instance which answers with a fixed length of audio."""

    def __init__(self, seconds=1.0, rate=24000):
        self.key = "pocket_tts/english"
        self.sample_rate = rate
        self._seconds = seconds

    def speak(self, state, text):
        return np.zeros(int(self._seconds * self.sample_rate), dtype=np.float32)


class Held:
    def load_voice(self, voice):
        return object()


def a_voice_cache():
    return VoiceStateCache(Spoken())


def test_a_spoken_line_states_the_time_it_took_and_the_audio_it_made():
    rows = measure_takes(
        Spoken(),
        a_voice_cache(),
        "cosette",
        [("simple", "Hello, how are you today?", "")],
        iterations=1,
    )

    assert len(rows) == 1
    row = rows[0]
    assert row["kind"] == "speed"
    assert row["tts_model"] == "pocket_tts/english"
    assert row["voice"] == "cosette"
    assert row["category"] == "simple"
    assert row["take"] == 1
    assert row["sample_rate"] == 24000
    assert row["audio_s"] == 1.0
    assert row["wall_s"] > 0.0
    assert row["cpu_user_s"] >= 0.0


def test_a_line_asked_for_twice_states_two_takes():
    rows = measure_takes(Spoken(), a_voice_cache(), "cosette", [("simple", "Hello there.", "")], iterations=2)

    assert [row["take"] for row in rows] == [1, 2]
```

- [ ] **Step 2: Run it and read the red**

Run: `uv run pytest tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py -q`
Expected: `ModuleNotFoundError: No module named 'ziomek.benchmark.speed'`.

- [ ] **Step 3: Write the engine**

```python
# src/ziomek/benchmark/speed.py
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

logger = logging.getLogger(__name__)

KIND = "speed"


def _cpu_seconds() -> tuple[float, float]:
    """User and system CPU seconds spent by this process so far."""
    return os.times().user, os.times().system


def measure_takes(instance, voice_cache, voice: str, lines, iterations: int) -> list[dict[str, Any]]:
    """Speak each line `iterations` times and state what each speaking took."""
    rows: list[dict[str, Any]] = []
    for category, text, source in lines:
        for take in range(1, iterations + 1):
            row = {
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
                    "wall_s": round(wall, 4),
                    "cpu_user_s": round(cpu_after[0] - cpu_before[0], 4),
                    "cpu_system_s": round(cpu_after[1] - cpu_before[1], 4),
                    "audio_s": round(audio_s, 4),
                    "sample_rate": int(instance.sample_rate or 0),
                }
            )
            rows.append(row)
    return rows


def measure_bring_up(instance) -> dict[str, Any]:
    """State what getting a family ready took, apart from any line it speaks."""
    entry = {"tts_model": instance.key, "state": instance.state}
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
```

Add `import numpy as np` at the top. `measure_bring_up` calls `load` whether or not the instance is ready, because the figure asked for is what it costs to bring weights in.

- [ ] **Step 4: Run the tests green**

Run: `uv run pytest tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py -q`
Expected: `2 passed`.

- [ ] **Step 5: Show the timing is real, not invented**

Change `Spoken.speak` to `raise RuntimeError("no weights here")` locally and add this test before restoring:

```python
def test_a_line_a_family_cannot_speak_is_kept_as_a_failure_with_its_reason():
    class Cannot:
        key = "kokoro_onnx"
        sample_rate = 24000

        def speak(self, state, text):
            raise RuntimeError("no weights here")

    rows = measure_takes(Cannot(), a_voice_cache(), "af_heart", [("simple", "Hello.", "")], iterations=1)

    assert rows[0]["failed"] is True
    assert rows[0]["detail"] == "no weights here"
    assert "wall_s" not in rows[0]
```

Run the file again: `3 passed`. Then confirm a row that failed carries no timing, by the assertion above rather than by inspection.

- [ ] **Step 6: Commit**

```bash
uv run ruff format src/ziomek/benchmark/speed.py tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py
uv run ruff check src/ziomek/benchmark/speed.py tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py
git add src/ziomek/benchmark/speed.py tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py
git commit --signoff -m "feat(benchmark): the speed engine states what speaking a line cost"
```

---

### Task 3: The engine asks speech for the models named, and keeps a bring-up figure per family

**Files:**
- Modify: `src/ziomek/benchmark/speed.py`
- Test: `tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py` (new)

**Interfaces:**
- Consumes: `VoiceStateCache`, `SAMPLE_TEXTS`, `ziomek.tts.engines.family_named` and `installed_families`.
- Produces: `def measure_speed(models: list[str], voices: list[str], categories: list[str] | None, iterations: int, cache_dir: str | None = None) -> dict[str, Any]` answering `{"rows": [...], "bring_up": [...], "asked": [...], "not_measured": [...]}`, and `def lines_for(categories: list[str] | None) -> list[tuple[str, str, str]]` filtering `SAMPLE_TEXTS` by category name (no filter means every line).

- [ ] **Step 1: Write the failing test**

```python
# tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py
"""A speed run brings each family up once, then speaks its lines."""

import numpy as np

import ziomek.benchmark.speed as speed


class Family:
    engine = "fake_tts"

    def __init__(self, voices):
        self._voices = voices

    def installed(self):
        return True

    def voices(self):
        return self._voices

    def models(self):
        return ["fake-model"]

    def languages(self, model):
        return ["english"]

    def make(self, model, cache_dir=None):
        return self


class Instance(Family):
    key = "fake_tts/fake-model"
    model_name = "fake-model"
    state = "loaded"
    detail = ""
    sample_rate = 24000

    def __init__(self, voices, fail_with=None):
        super().__init__(voices)
        self.loaded = 0
        self.spoken: list[str] = []
        self._fail_with = fail_with

    @property
    def ready(self):
        return True

    def load(self, model=None, model_path=None):
        self.loaded += 1

    def voice_state(self, voice):
        return object()

    def speak(self, state, text):
        if self._fail_with:
            raise self._fail_with
        self.spoken.append(text)
        return np.ones(24000, dtype=np.float32)


def installed(fake):
    return [fake]


def test_a_speed_run_bring_up_once_and_speaks_each_line_per_voice(monkeypatch):
    fake = Instance(["cosette"], fail_with=None)
    monkeypatch.setattr(speed, "family_named", lambda word: fake if word == "fake_tts" else None)

    result = speed.measure_speed(
        models=["fake_tts/fake-model"], voices=["cosette"], categories=["simple"], iterations=2
    )

    assert fake.loaded == 1
    assert [row["voice"] for row in result["rows"]] == ["cosette", "cosette"]
    assert len(result["bring_up"]) == 1


def test_a_voice_no_family_holds_is_named_as_not_measured(monkeypatch):
    fake = Instance(["cosette"])
    monkeypatch.setattr(speed, "family_named", lambda word: fake if word == "fake_tts" else None)

    result = speed.measure_speed(
        models=["fake_tts/fake-model"], voices=["nobody_has_this"], categories=["simple"], iterations=1
    )

    assert result["rows"] == []
    assert result["not_measured"] == [
        {
            "tts_model": "fake_tts/fake-model",
            "voice": "nobody_has_this",
            "state": "failed",
            "detail": "no such voice name in fake_tts",
        }
    ]
```

- [ ] **Step 2: Run it and read the red**

Run: `uv run pytest tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py -q`
Expected: `AttributeError: module 'ziomek.benchmark.speed' has no attribute 'measure_speed'`.

- [ ] **Step 3: Write it**

Add to `src/ziomek/benchmark/speed.py`, importing at module top — `from ziomek.tts.engines import family_named, installed_families`, `from ziomek.tts.voice import VoiceStateCache`, `from ziomek.tts.accuracy import SAMPLE_TEXTS`. `VoiceStateCache(instance).load_voice(voice)` is the door a voice name goes through in the app — the same class an accuracy run reaches through `Speech.cache_of(instance)`, built directly here because this run holds instances rather than a `Speech`. It caches per instance and calls `instance.voice_state(voice)`. A bare name with no engine word resolves through `installed_families()` inside `measure_speed`, never through `build_speech`:

```python
def lines_for(categories: list[str] | None) -> list[tuple[str, str, str]]:
    """The lines to speak, taken from the same words an accuracy run measures over."""
    if not categories:
        return list(SAMPLE_TEXTS)
    wanted = set(categories)
    return [line for line in SAMPLE_TEXTS if line[0] in wanted]


def measure_speed(
    models: list[str],
    voices: list[str],
    categories: list[str] | None,
    iterations: int,
    cache_dir: str | None = None,
) -> dict[str, Any]:
    """Bring each family up once, speak each line for each voice, and state what it cost."""
    lines = lines_for(categories)
    asked = list(models)
    rows: list[dict[str, Any]] = []
    bring_up: list[dict[str, Any]] = []
    not_measured: list[dict[str, str]] = []

    for word in asked:
        engine, slash, rest = word.partition("/")
        family = (
            family_named(engine) if slash else next((item for item in installed_families() if item.installed()), None)
        )
        if family is None:
            not_measured.append(
                {
                    "tts_model": word,
                    "state": "failed",
                    "detail": f"{engine} names no speech family this app answers",
                }
            )
            continue
        instance = family.make(rest or None, cache_dir=cache_dir)
        bring_up.append(measure_bring_up(instance))
        if not instance.ready:
            not_measured.append(
                {
                    "tts_model": instance.key,
                    "state": instance.state,
                    "detail": instance.detail or f"{instance.key} did not come ready",
                }
            )
            continue
        cache = VoiceStateCache(instance)
        held = set(instance.voices()) if hasattr(instance, "voices") else set()
        for voice in voices:
            if held and voice not in held:
                not_measured.append(
                    {
                        "tts_model": instance.key,
                        "voice": voice,
                        "state": "failed",
                        "detail": f"no such voice name in {engine}",
                    }
                )
                continue
            rows.extend(measure_takes(instance, cache, voice, lines, iterations))

    return {
        "rows": rows,
        "bring_up": bring_up,
        "asked": asked,
        "not_measured": not_measured,
    }
```

**Do not use `build_speech` here.** It resolves a bare name to the first family and truncates a list outside dev mode; this run must speak every family it was given, and it must be able to say which family refused, which needs one instance per named family. Say so in a comment on `measure_speed`.

- [ ] **Step 4: Run green, then the speech group**

Run: `uv run pytest tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py tests/tts/test_the_speed_run_states_what_each_line_costed_to_speak.py tests/tts/test_the_run_holds_the_models_it_was_asked_for.py -q` — expect all pass.

- [ ] **Step 5: Show a held voice is checked against the family, not assumed**

With `held = set()` forced (mutation), rerun the second test: expect `assert [] == [{...no such voice...}]`. Restore.

- [ ] **Step 6: Commit**

```bash
uv run ruff format src/ziomek/benchmark/speed.py tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py
uv run ruff check src/ziomek/benchmark/speed.py tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py
git add -A src/ziomek/benchmark/speed.py tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py
git commit --signoff -m "feat(benchmark): a speed run brings each family up once and speaks its lines"
```

---

### Task 4: The table a person reads, and the run kept from it

**Files:**
- Modify: `src/ziomek/benchmark/speed.py`
- Test: `tests/tts/test_the_speed_table_states_realtime_beside_wall_and_cpu.py` (new)

**Interfaces:**
- Consumes: the result of `measure_speed`.
- Produces: `def realtime_factor(rows: list[dict[str, Any]]) -> float | None` (seconds of audio divided by wall time, summed over the rows that speak, `None` when nothing spoke); `def print_speed_table(result: dict[str, Any]) -> None`; `def main(models=None, voices=None, categories=None, iterations=3, cache_dir=None, store=False, store_dir="benchmarks", log_level="WARNING") -> BenchmarkRun | None` which measures, prints, keeps the run when asked (`kind="speed"`, `tts_models` = families that answered, `speech_models_asked` = names typed) and returns it.

- [ ] **Step 1: Write the failing test**

```python
# tests/tts/test_the_speed_table_states_realtime_beside_wall_and_cpu.py
"""A speed run prints wall time beside CPU time, and how fast it spoke against realtime."""

import pytest

from ziomek.benchmark.speed import main, print_speed_table, realtime_factor


def a_result():
    return {
        "rows": [
            {
                "kind": "speed",
                "tts_model": "fake_tts/fake-model",
                "voice": "cosette",
                "category": "simple",
                "text": "Hello there.",
                "source": "",
                "take": 1,
                "wall_s": 0.2,
                "cpu_user_s": 0.15,
                "cpu_system_s": 0.01,
                "audio_s": 2.0,
                "sample_rate": 24000,
            }
        ],
        "bring_up": [{"tts_model": "fake_tts/fake-model", "state": "loaded", "wall_s": 1.25}],
        "asked": ["fake_tts/fake-model"],
        "not_measured": [],
    }


def test_the_realtime_factor_is_audio_seconds_over_wall_seconds():
    assert realtime_factor(a_result()["rows"]) == pytest.approx(10.0)


def test_a_run_which_spoke_nothing_states_no_realtime_factor():
    assert realtime_factor([{"failed": True, "detail": "no weights"}]) is None


def test_the_table_states_the_voice_and_both_kinds_of_time(capsys):
    print_speed_table(a_result())
    out = capsys.readouterr().out
    assert "cosette" in out
    assert "wall 0.20" in out
    assert "cpu" in out
    assert "x realtime 10.0" in out


def test_a_run_kept_from_a_speed_measurement_states_its_kind(tmp_path, monkeypatch):
    from ziomek.benchmark.speed import main
    from ziomek.benchmark.store import load_run

    monkeypatch.setattr("ziomek.benchmark.speed.measure_speed", lambda **kw: a_result())

    run = main(
        models=["fake_tts/fake-model"],
        voices=["cosette"],
        categories=["simple"],
        iterations=1,
        store=True,
        store_dir=str(tmp_path),
    )

    assert run is not None
    assert run.kind == "speed"
    assert load_run(run.run_id, store_dir=str(tmp_path)).kind == "speed"


def test_a_measurement_which_spoke_nothing_is_still_kept_and_named(tmp_path, monkeypatch, capsys):
    from ziomek.benchmark.speed import main

    empty = {
        "rows": [],
        "bring_up": [],
        "asked": ["kokoro_onnx"],
        "not_measured": [{"tts_model": "kokoro_onnx", "state": "failed", "detail": "no weights"}],
    }
    monkeypatch.setattr("ziomek.benchmark.speed.measure_speed", lambda **kw: empty)

    run = main(
        models=["kokoro_onnx"],
        voices=["af_heart"],
        categories=["simple"],
        iterations=1,
        store=True,
        store_dir=str(tmp_path),
    )

    assert run.measured_nothing is True
    assert "measured nothing" in capsys.readouterr().out
```

`main` prints `measured nothing (…)` itself when the rows are empty, using `why_a_run_measured_nothing` from the store, so the reading established for accuracy runs in `48d8d472` carries over without a second implementation.

- [ ] **Step 2: Run it and read the red**

Expected: `ImportError` naming `realtime_factor`, then each function as it is written.

- [ ] **Step 3: Write it**

`realtime_factor` sums `audio_s` over rows carrying the key, divides by summed `wall_s`, returns `None` if either is zero. `print_speed_table` prints one block per `(tts_model, voice)`: a header line with the model and voice, then one line per category with mean wall, summed wall, summed cpu (`user+system`), summed audio and the realtime factor for that category, then the family's bring-up line. `main` calls `measure_speed`, prints, and on `store` calls `create_run(results=result["rows"], tts_models=sorted({row["tts_model"] for row in result["rows"]}), tts_voices=sorted({row["voice"] for row in result["rows"]}), speech_models_asked=result["asked"], not_measured=result["not_measured"], kind="speed")`, saves it, and prints `saved <run_id> (speed)`. Store the bring-up entries inside each run's metadata by adding them to the `not_measured` list's sibling rather than into rows: pass them as `results`-adjacent metadata by writing them as rows with `"category": "bring up"` and no voice, so a reader of the JSON sees the load figure without a new field. **State this choice in `main`'s docstring**: a load figure is a measured thing, and putting it among rows keeps the store schema unchanged.

- [ ] **Step 4: Run green**

Run: `uv run pytest tests/tts/test_the_speed_table_states_realtime_beside_wall_and_cpu.py tests/tts/test_a_speed_run_bring_up_each_family_once_and_speaks_its_lines.py -q`.

- [ ] **Step 5: Commit**

```bash
uv run ruff format src/ziomek/benchmark/speed.py tests/tts/test_the_speed_table_states_realtime_beside_wall_and_cpu.py
uv run ruff check src/ziomek/benchmark/speed.py tests/tts/test_the_speed_table_states_realtime_beside_wall_and_cpu.py
git add src/ziomek/benchmark/speed.py tests/tts/test_the_speed_table_states_realtime_beside_wall_and_cpu.py
git commit --signoff -m "feat(benchmark): the speed run prints realtime beside wall and cpu and keeps itself"
```

---

### Task 5: The command line reaches it

**Files:**
- Modify: `src/ziomek/cli.py` (`benchmark_run_cmd` at `:103`, the `run` subparsers from `:305`, the help text in `benchmark_cmd` at `:150-157`)
- Test: `tests/tts/test_the_benchmark_command_can_ask_for_a_speed_run.py` (new)

**Interfaces:**
- Consumes: the `speed` parser's flags, `ziomek.config.named_tts_models`, `ziomek.benchmark.speed.main`.
- Produces: `ziomek benchmark run speed --tts-models … --voices … --categories … --iterations … --cache-dir … [--store] [--store-dir benchmarks] [--log-level …]`, printing help when no type is given. **No `--output`**: a speed run writes no CSV; it prints and, when asked, stores a JSON run.

- [ ] **Step 1: Write the failing test**

Follow `tests/tts/test_the_benchmark_command_can_name_where_the_weights_are.py` for the shape: patch `sys.argv`, patch the target, call `main()` from `ziomek.cli`, read the keyword back.

```python
def test_the_speed_command_passes_the_names_it_was_given(monkeypatch, ...):
    seen = {}

    def answer(**kw):
        seen.update(kw)

    monkeypatch.setattr("ziomek.benchmark.speed.main", answer)
    monkeypatch.setattr(
        sys, "argv",
        ["ziomek", "benchmark", "run", "speed", "--tts-models", "pocket_tts/english_2m_refl_2026-10",
         "--voices", "cosette", "--categories", "simple", "names", "--iterations", "2"],
    )
    main()
    assert seen["models"] == ["pocket_tts/english_2m_refl_2026-10"]
    assert seen["voices"] == ["cosette"]
    assert seen["categories"] == ["simple", "names"]
    assert seen["iterations"] == 2
```

Also add `test_a_speed_run_can_name_where_the_weights_are_held` asserting `cache_dir`, and `test_naming_a_type_that_is_not_there_prints_help` asserting the run parser's help is printed (capture stdout, look for `usage:`) when `benchmark_type` is `None`.

- [ ] **Step 2: Run it and read the red**

Expected: `SystemExit: 2` from argparse on an unknown `speed`, or a help print. Read it before writing.

- [ ] **Step 3: Wire it**

Add a branch to `benchmark_run_cmd`:

```python
    elif args.benchmark_type == "speed":
        from ziomek.benchmark.speed import main as speed_main
        from ziomek.config import named_tts_models

        speed_main(
            models=named_tts_models(args.tts_models),
            voices=args.voices,
            categories=args.categories,
            iterations=args.iterations,
            cache_dir=args.cache_dir,
            store=args.store,
            store_dir=args.store_dir,
            log_level=args.log_level,
        )
```

Build `speed_parser = benchmark_run_sub.add_parser("speed", help="Measure what speaking costs, with no listener")` and give it `--tts-models` (nargs `+`, required), `--voices` (nargs `+`, required), `--categories`, `--iterations` (int, default 3), `--cache-dir` (same help text as the accuracy parser's), `--store`, `--store-dir` (default `benchmarks`), `--log-level` — mirroring the accuracy parser exactly. Update the two help strings that say a run is "(TTS accuracy or STT quality)" to name three kinds.

- [ ] **Step 4: Run green, plus the CLI group**

Run: `uv run pytest tests/tts/test_the_benchmark_command_can_ask_for_a_speed_run.py tests/tts/test_the_benchmark_command_can_name_where_the_weights_are.py tests/test_cli.py -q`.

- [ ] **Step 5: Check the real command surface**

Run `uv run --no-sync python -m ziomek.cli benchmark run speed --help` and read every flag name against the test. Then `uv run --no-sync python -m ziomek.cli benchmark run` and confirm the printed usage lists `speed`.

- [ ] **Step 6: Commit**

```bash
uv run ruff format src/ziomek/cli.py tests/tts/test_the_benchmark_command_can_ask_for_a_speed_run.py
uv run ruff check src/ziomek/cli.py tests/tts/test_the_benchmark_command_can_ask_for_a_speed_run.py
git add src/ziomek/cli.py tests/tts/test_the_benchmark_command_can_ask_for_a_speed_run.py
git commit --signoff -m "feat(benchmark): ziomek benchmark run speed measures what speaking costs"
```

---

### Task 6: A run of one kind is not compared against a run of another

**Files:**
- Modify: `src/ziomek/benchmark/store.py` (`diff_runs` at `:416`, `print_diff` at `:472`), `src/ziomek/cli.py` (the list loop at `:84-96`)
- Test: `tests/test_a_run_of_one_kind_is_not_diffed_against_another.py` (new)

**Interfaces:**
- Consumes: two stored runs.
- Produces: `diff_runs` answering `{"kind_mismatch": "<reason>", …}` and `print_diff` printing that reason instead of word-error deltas when the two runs' kinds differ; the list printer stating the kind for anything that is not an accuracy run, and a realtime factor beside a speed run's models.

- [ ] **Step 1: Write the failing tests**

Two tests: one storing a `kind="speed"` run and a plain run and asserting `diff_runs(...)["kind_mismatch"]` names both kinds, and one asserting `benchmark_list_cmd` prints `speed` for a stored speed run. Drive the list through `ziomek.cli.benchmark_list_cmd(Namespace(store_dir=str(tmp_path)))` and read `capsys`, as in `tests/tts/test_a_measurement_that_spoke_nothing_is_still_kept_and_named.py`.

- [ ] **Step 2: Run it and read the red** — expected: `KeyError: 'kind_mismatch'`, then no `speed` in the printed line.

- [ ] **Step 3: Write it**

In `diff_runs`, before keying rows, compare `getattr(run_a, "kind", "")` against `getattr(run_b, "kind", "")`; when they differ, answer a dict carrying `"kind_mismatch": f"{run_a.run_id} is a {kind_a or 'accuracy'} run and {run_b.run_id} is a {kind_b or 'accuracy'} run"`. In `print_diff`, print that reason first and return without computing deltas. Key speed rows on `f"{row['tts_model']}/{row.get('voice','')}/{row['category']}"` — the accuracy key `engine/model/category` would collapse two voices of one family into a single entry — and have `print_diff` compare `wall_s`, `cpu_user_s + cpu_system_s` and `audio_s` sums per key for same-kind speed runs. In the list loop, state `speed` and the run's realtime factor (imported from `ziomek.benchmark.speed.realtime_factor`) when `r.kind == "speed"`.

- [ ] **Step 4: Run green, then the store group**

`uv run pytest tests/test_a_run_of_one_kind_is_not_diffed_against_another.py tests/test_benchmark_store.py tests/test_a_stored_benchmark_run_is_listed_once.py -q`.

- [ ] **Step 5: Show a same-kind diff still works**

Diff two stored speed runs in a temp store and assert no `kind_mismatch` key. Commit:

```bash
git add src/ziomek/benchmark/store.py src/ziomek/cli.py tests/test_a_run_of_one_kind_is_not_diffed_against_another.py
git commit --signoff -m "feat(benchmark): a speed run is listed as one and is not diffed against accuracy"
```

---

### Task 7: The old Pocket-TTS-only measurement retires

**Files:**
- Delete: `src/ziomek/tts/benchmark.py`, `tests/tts/test_benchmark.py`
- Modify: `README.md` (the benchmark section near `:313`) if it names the old module

**Interfaces:** nothing new. The realtime factor, categories and store now live in `ziomek.benchmark.speed`.

- [ ] **Step 1: Check what still points at it**

Run: `grep -rn "tts.benchmark\|tts/benchmark" src tests docs README.md pyproject.toml`. Any hit outside the two deleted files gets updated in Step 3, not left dangling.

- [ ] **Step 2: Confirm the new command covers what it did**

Compare its CSV columns (`voice, text, iteration, duration_s, gen_time_ms, rms, peak, sample_rate`) against a speed run's rows. State the two things it answers that a speed run does not — RMS and peak amplitude — in the commit body, so a reader who misses them knows they were never in the new command and why (`peak` over a long line is an audible clipping check; it is worth a separate small feature, not a rush job here).

- [ ] **Step 3: Delete and update references**

`git rm src/ziomek/tts/benchmark.py tests/tts/test_benchmark.py`, fix any hits from Step 1, then `uv run pytest tests/tts -q`.

- [ ] **Step 4: Commit**

```bash
git add -A src tests README.md
git commit --signoff -m "refactor(benchmark): the pocket-tts only speed measurement retires into the speed run"
```

---

### Task 8: Measure two families for real, and write it where a person will read it

**Files:**
- Modify: `benchmarks/BENCHMARK-2026-11-28.md` (new section), `C:/gh/ziomek_docs/HANDOFF.md` sections 1, 2 and 4

- [ ] **Step 1: Measure, with the run kept**

```bash
HF_HUB_OFFLINE=1 uv run --no-sync python -m ziomek.cli benchmark run speed \
  --tts-models pocket_tts/english_2m_refl_2026-10 kokoro_onnx \
  --voices cosette af_heart --categories simple names long \
  --iterations 3 --cache-dir "C:/Users/Bart/AppData/Local/ziomek/cache" --store
```

Expected: a table with a block per family and voice, a bring-up line each, and `saved <id> (speed)`. `af_heart` is not a Pocket TTS voice and `cosette` is not a Kokoro one; each must appear in the run's `not_measured` as its own entry — that is defect 6's shape, and a speed run gets it right from the start. Read the kept JSON and state its counts.

- [ ] **Step 2: Repeat it once on this machine**

Run the same command again without `--store`. Two tables side by side is the honest figure, since a second model running elsewhere moves wall time.

- [ ] **Step 3: Write it up**

A new section in `benchmarks/BENCHMARK-2026-11-28.md`: the command as typed, the two tables, seconds of audio per second of speaking per family, bring-up beside it, and a sentence saying wall and CPU mean and which is machine-bound. State plainly that this measures no listener and no transcription, so it says nothing about accuracy.

- [ ] **Step 4: Update the handoff, then commit**

`C:/gh/ziomek_docs/HANDOFF.md`: HEAD and commit count under `origin/dev`, one bullet for the new command with its flags, the measured numbers as of the date, and any open question. Docs repo: commit, do not push (it has no remote).

```bash
uv run pytest tests -q   # whole suite, note the count and seconds
git add benchmarks/BENCHMARK-2026-11-28.md
git commit --signoff -m "docs(benchmark): what two families cost to speak, measured with the new command"
```

---

## Done when

`ziomek benchmark run speed` answers a named family and voice with per-line wall time, CPU time and realtime factor; the kept run states `kind: "speed"`, names what it asked, and names each combination it could not speak; `benchmark list` says which kind a run is; `benchmark diff` refuses across kinds; the whole suite passes; both families are measured on this machine and written where they will be read. Nothing is pushed.
