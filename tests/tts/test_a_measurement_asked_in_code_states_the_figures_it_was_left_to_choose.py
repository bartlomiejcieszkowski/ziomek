"""A measurement asked for in code is not asked to measure nothing.

`ziomek benchmark run accuracy` fills in the voices, categories and repeats it was not given, but only along
the path that parses a command line. Called from code -- a notebook, another tool -- with just a voice named,
the missing figures reached the measurement as nothing at all and the run died in the middle asking
`set(None)`. These calls state what they measure over instead of dying.
"""

from pathlib import Path
from typing import Any

from ziomek.tts import accuracy


class _NoSpeech:
    """A measurement with nothing to speak: brings up no model, so no weights are touched."""

    instances: list[Any] = []

    def bring_up(self) -> list[str]:
        return []

    def cache_of(self, instance: Any) -> Any:
        raise AssertionError("nothing was brought up to speak with")


def test_a_measurement_asked_in_code_states_the_figures_it_was_left_to_choose(
    tmp_path: Path, capsys, monkeypatch
) -> None:
    monkeypatch.setattr(accuracy, "build_speech", lambda **kwargs: (_NoSpeech(), []))

    rows = accuracy.main(
        voices=["cosette"],
        tts_models=["pocket_tts/english"],
        output=str(tmp_path / "rows.csv"),
        output_dir=str(tmp_path),
        log_level="CRITICAL",
    )

    assert rows == []
    printed = capsys.readouterr().out
    assert "Categories: simple, complex, names, numbers, technical, long" in printed
    assert f"Iterations: {accuracy.SAMPLES_PER_LINE}" in printed
