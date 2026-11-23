"""A model is answered with the family that would answer it, so one list can hold several engines."""

from unittest.mock import patch

from ziomek.tts.engines import SpeechFamily, family_named


def pocket_tts_family() -> SpeechFamily:
    """The Pocket TTS family, as a run finds it among the families this app knows."""
    family = family_named("pocket_tts")
    assert family is not None, "Pocket TTS is not among the families a run knows"
    return family


def test_a_model_the_engine_shipped_is_answered_with_that_engine():
    """The family is stated next to its model, not guessed from it."""
    pocket = pocket_tts_family()
    assert ("pocket_tts", "english_2m_2026-10") in [(pocket.engine, name) for name in pocket.models()], (
        "a model was answered without naming its engine"
    )


def test_the_models_answered_follow_the_folder_the_engine_reads_rather_than_a_list_written_here(tmp_path):
    """A name the engine's folder holds is answered, and one it dropped is not."""
    (tmp_path / "made_up_model.yaml").write_text("flow_lm: {}\n", encoding="utf-8")
    pocket = pocket_tts_family()
    with patch("pocket_tts.utils.config.CONFIGS_DIR", tmp_path):
        assert pocket.models() == ["made_up_model"], "the answer came from somewhere other than the engine's folder"
