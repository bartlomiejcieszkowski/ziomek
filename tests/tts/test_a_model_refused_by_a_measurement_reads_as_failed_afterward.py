"""Whether a model that could not be brought up is left reading as failed, whoever asked.

The run's own start-up already does this right (`src/ziomek/tts/speech.py:128-131`): a `load` that raises sets
`instance.state = FAILED` and keeps the reason in `instance.detail`. A measurement does not go through the run —
`measure_bring_up` calls `instance.load` itself (src/ziomek/benchmark/speed.py:222) and records whatever state
the instance happens to be in, which for a family that refuses a missing file is still `LOADING`, set at
construction (`src/ziomek/tts/engines/kokoro_onnx.py:123`). Measured through the command, that disagreement is
printed two lines apart:

```
  bring up kokoro_onnx: loading in 0.00 s
  not measured kokoro_onnx: kokoro_onnx did not come ready
```

The state is also what `/api/tts/status` answers (`src/ziomek/api/tts.py:50`), so this is not only a printing
matter: a model refused by one caller really does read as still coming up to the next one. These tests ask for
the rule to live in one place that both callers use, rather than patched into a printer or written once per
family.
"""

from ziomek.benchmark.speed import measure_bring_up
from ziomek.tts.engines import FAILED, LOADING
from ziomek.tts.speech import Speech

REFUSAL = "kokoro_onnx speaks from files on disk and none were found; state where they are"


class _a_model_that_refuses_its_weights:
    """An instance in the shape a family answers with, which refuses when asked to read."""

    def __init__(self) -> None:
        self.engine = "kokoro_onnx"
        self.model_name: str | None = "kokoro-v1.0"
        self.key = "kokoro_onnx/kokoro-v1.0"
        self.state = LOADING
        self.detail = ""
        self.sample_rate = 0

    @property
    def ready(self) -> bool:
        return False

    def voices(self) -> list:
        return []

    def voice_state(self, voice):
        raise AssertionError("a model which never came up was asked for a voice state")

    def speak(self, state, text):
        raise AssertionError("a model which never came up was asked to speak")

    def load(self, model=None, model_path=None) -> None:
        raise FileNotFoundError(REFUSAL)


def test_a_measurement_which_cannot_read_the_weights_leaves_the_model_saying_it_failed():
    """The word a refused model answers with is read by pages and by scripts, not only by this print."""
    model = _a_model_that_refuses_its_weights()
    entry = measure_bring_up(model)
    assert entry["state"] == FAILED, f"a refused model was stated as {entry['state']}"
    assert model.state == FAILED, f"a refused model was left reading as {model.state}"
    assert REFUSAL in entry["detail"], f"the reason was not carried: {entry['detail']!r}"


def test_the_run_and_the_measurement_leave_the_same_words_on_a_refused_model():
    """One rule for what a refusal leaves behind, so the two callers cannot tell two stories."""
    asked_by_the_run = _a_model_that_refuses_its_weights()
    problems = Speech([asked_by_the_run]).bring_up()
    asked_by_a_measurement = _a_model_that_refuses_its_weights()
    entry = measure_bring_up(asked_by_a_measurement)

    assert asked_by_the_run.state == asked_by_a_measurement.state == FAILED
    assert asked_by_the_run.detail == asked_by_a_measurement.detail == REFUSAL
    assert entry["detail"] == REFUSAL
    assert problems and problems[0].endswith(REFUSAL), f"the run's own words changed: {problems}"
