"""A model is answered with the engine that would answer it, so one list can hold several engines."""

from unittest.mock import patch

from ziomek.tts.model_names import model_choices


def test_a_model_the_engine_shipped_is_answered_with_that_engine():
    """The engine is stated next to its model, not guessed from it."""
    assert ("pocket_tts", "english_2m_2026-10") in model_choices(), "a model was answered without naming its engine"


def test_the_models_answered_follow_the_folder_the_engine_reads_rather_than_a_list_written_here(tmp_path):
    """A name the engine's folder holds is answered, and one it dropped is not."""
    (tmp_path / "made_up_model.yaml").write_text("flow_lm: {}\n", encoding="utf-8")
    with patch("pocket_tts.utils.config.CONFIGS_DIR", tmp_path):
        assert model_choices() == [("pocket_tts", "made_up_model")], (
            "the answer came from somewhere other than the engine's folder"
        )
