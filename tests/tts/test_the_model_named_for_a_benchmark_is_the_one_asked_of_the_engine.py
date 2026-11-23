"""A benchmark told which model to measure measures that model, not whatever loads by default."""

from unittest.mock import patch

from ziomek.tts.accuracy import main as accuracy_main


def test_the_model_named_for_a_benchmark_is_the_one_asked_of_the_engine():
    """The word naming a model reaches the ask that loads it."""
    with patch("ziomek.tts.accuracy.PocketTTSInstance") as wrapper:
        # Nothing loads, so the run stops at the load ask and what it was asked can be read back.
        wrapper.return_value.ensure_loaded.return_value = False
        assert accuracy_main(voices=["cosette"], tts_model="english_2m_2026-10") == []
    assert wrapper.return_value.ensure_loaded.call_args.kwargs["tts_model"] == "english_2m_2026-10", (
        "a benchmark was told a model and asked for another"
    )
