"""What a model chosen in config does to the engine it is asked of."""

from unittest.mock import patch

from ziomek.tts.engines.pocket_tts import PocketTTSInstance


def test_the_model_named_for_its_size_is_asked_of_the_engine_by_that_name():
    """The word chosen in config is handed to the engine as a model, not as a path."""
    wrapper = PocketTTSInstance()
    with patch("pocket_tts.TTSModel.load_model") as loaded:
        wrapper.load(tts_model="english_2m_2026-10")
    assert loaded.call_args.kwargs["language"] == "english_2m_2026-10", "the model was not asked for by name"


def test_the_path_named_in_config_is_asked_of_the_engine_as_a_config():
    """A file named instead of a model still reaches the engine as a config file."""
    wrapper = PocketTTSInstance()
    with patch("pocket_tts.TTSModel.load_model") as loaded:
        wrapper.load(model_path="C:/models/my_english.yaml")
    assert loaded.call_args.kwargs["config"] == "C:/models/my_english.yaml", "the file was not asked for as a config"


def test_a_model_not_named_leaves_the_choice_to_the_engine():
    """Nothing stated means the engine picks, as it did before any name existed."""
    wrapper = PocketTTSInstance()
    with patch("pocket_tts.TTSModel.load_model") as loaded:
        wrapper.load()
    assert loaded.call_args.kwargs == {}, "something was asked of the engine that nothing named"


def test_a_run_that_asks_again_loads_the_model_named_in_config():
    """Asking for the model a second time cannot quietly fall back to the default."""
    wrapper = PocketTTSInstance()
    with patch("pocket_tts.TTSModel.load_model") as loaded:
        assert wrapper.ensure_loaded(tts_model="english_7m_2026-10") is True
    assert loaded.call_args.kwargs["language"] == "english_7m_2026-10", "a second ask dropped the named model"
