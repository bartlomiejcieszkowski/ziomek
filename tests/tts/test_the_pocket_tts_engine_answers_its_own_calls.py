from unittest.mock import MagicMock, patch

from ziomek.tts.engines import LOADING
from ziomek.tts.engines.pocket_tts import FAMILY, PocketTTSFamily, PocketTTSInstance


def test_engine_initialization():
    """A model a run holds starts as not able to speak, with the rate Pocket TTS speaks at."""
    instance = PocketTTSInstance()
    assert instance.ready is False
    assert instance.sample_rate == 24000


def test_generate_raises_when_not_loaded():
    """Asking a model that is not up to speak says so, rather than answering nothing."""
    instance = PocketTTSInstance()
    try:
        instance.speak({}, "test")
        assert False, "Should have raised"
    except RuntimeError as e:
        assert "not loaded" in str(e)


def test_the_pocket_tts_engine_answers_the_voices_its_own_package_knows():
    """What can be spoken is answered by the engine, so no list written here can fall behind it."""
    names = FAMILY.voices()
    assert "cosette" in names, "the voice this app has always started from was not answered"
    assert "daan" in names, "a voice the engine knows was left out, which is what a copied list does"


def test_a_newer_model_states_the_rate_it_speaks_at():
    """A model that knows its own rate is answered with that one, not the rate Pocket TTS used at."""
    with patch("pocket_tts.TTSModel") as model_class:
        model_class.load_model.return_value = MagicMock(sample_rate=16000)
        instance = PocketTTSInstance()
        instance.load(model="english_2m_refl_2026-10")

    assert instance.sample_rate == 16000, "the rate was taken from a word rather than from the model"
    assert instance.model_name == "english_2m_refl_2026-10"
    assert instance.key == "pocket_tts/english_2m_refl_2026-10"
    assert instance.ready is True


def test_a_voice_written_with_its_engine_is_asked_of_the_engine_by_its_voice_name():
    """The engine knows voices by name alone, so what was written after `@` is not asked of it."""
    engine = MagicMock()
    instance = PocketTTSInstance(model_name="english_2m_2026-10")
    instance._tts_model = engine
    instance.voice_state("cosette@pocket_tts/english_2m_2026-10")
    engine.get_state_for_audio_prompt.assert_called_once_with("cosette")


def test_the_name_default_reaches_the_engine_as_the_voice_the_engine_shipped():
    """The voice a run starts from is answered by the engine as the name it knows."""
    engine = MagicMock()
    instance = PocketTTSInstance()
    instance._tts_model = engine
    instance.voice_state("default")
    engine.get_state_for_audio_prompt.assert_called_once_with("cosette")


def test_a_model_a_family_makes_is_not_brought_up_until_the_run_asks():
    """A family making a model is not the same as loading it: the run asks for the weights."""
    made = PocketTTSFamily().make("english_2m_refl_2026-10")

    assert made.state == LOADING
    assert made.model is None
    assert made.model_name == "english_2m_refl_2026-10"
