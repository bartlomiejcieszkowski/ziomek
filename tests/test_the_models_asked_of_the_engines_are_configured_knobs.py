"""The models a run should ask its engines for are values that can be configured, more than one at once."""

import os
import tempfile
from unittest.mock import patch

import pytest
from pydantic import ValidationError

from ziomek.config import Settings


def test_the_models_asked_of_the_engine_are_a_configured_knob():
    """Nothing stated means the engine chooses; a stated word is kept as one model asked for."""
    assert Settings().tts_model == [], "a model was chosen before anyone asked"

    content = "tts_model: english_2m_2026-10\n"
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        f.write(content)
        path = f.name
    try:
        assert Settings.load(path).tts_model == ["english_2m_2026-10"], "the written model was not read back"
    finally:
        os.unlink(path)


def test_models_named_together_in_one_word_are_read_as_the_models_each_names():
    """A run told several models as one word, which is how a command line reads, gets each of them."""
    assert Settings(tts_model="english, english_18m_2026-10").tts_model == ["english", "english_18m_2026-10"], (
        "several models named in one word were kept as one model"
    )


def test_scaffold_config_documents_the_model_that_can_be_chosen():
    """The generated config states the knob, so a reader learns it exists."""
    with tempfile.NamedTemporaryFile(mode="w", suffix=".yaml", delete=False) as f:
        path = f.name
    try:
        content = Settings.scaffold_config(path).read_text(encoding="utf-8")
        assert "# tts_model:" in content, "the generated config does not mention the model"
    finally:
        os.unlink(path)


def test_a_model_named_on_the_command_line_outweighs_the_ones_in_the_file(tmp_path):
    """The thing a run is told as it starts decides over what was written down."""
    with patch("ziomek.config.Settings.load", return_value=Settings(tts_model=["english"])):
        composed = Settings.compose(tts_model="english_2m_2026-10")
    assert composed.tts_model == ["english_2m_2026-10"], "the written models outweighed the stated one"


def test_a_model_written_with_its_engine_keeps_the_engine_it_was_written_with():
    """A line copied from what the command prints is taken as it was printed, engine word and all.

    The engine word cannot be dropped on the way in: a run is told which family to ask, and a list that
    lost the word would send every name to the first family here.
    """
    assert Settings(tts_model="pocket_tts/english_2m_2026-10").tts_model == ["pocket_tts/english_2m_2026-10"]


def test_models_written_for_two_engines_keep_which_engine_each_asks():
    """A run can be told for models of two families, and each keeps the word saying which."""
    assert Settings(tts_model="kokoro_onnx, pocket_tts/english_2m_2026-10").tts_model == [
        "kokoro_onnx",
        "pocket_tts/english_2m_2026-10",
    ], "a list holding two families lost which family each model was asked of"


def test_a_model_written_with_a_family_and_nothing_after_it_is_refused():
    """A word naming a family and no model in it is not taken as that family's default."""
    with pytest.raises(ValidationError) as raised:
        Settings(tts_model="kokoro_onnx/")
    problem = str(raised.value)
    assert "kokoro_onnx/" in problem, f"the refusal did not name what it is about: {problem}"
    assert "no model" in problem, f"the refusal did not say the word named no model: {problem}"


def test_a_model_written_for_an_engine_this_app_does_not_answer_is_refused():
    """A word that names no engine here is refused, so a run does not guess which engine was meant."""
    with pytest.raises(ValidationError) as raised:
        Settings(tts_model="elevenlabs/english")
    assert "elevenlabs" in str(raised.value), "the refusal did not name the engine it is about"


def test_a_run_is_not_asked_to_load_two_models_at_once():
    """A name and a file cannot both be asked of the engine, and the problem names both."""
    with pytest.raises(ValidationError) as raised:
        Settings(tts_model="english", model_path="C:/models/my_english.yaml")
    problem = str(raised.value)
    assert "tts_model" in problem and "model_path" in problem, "the problem did not name both parts it is about"
