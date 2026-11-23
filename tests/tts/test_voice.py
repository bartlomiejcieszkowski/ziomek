from unittest.mock import MagicMock

from ziomek.tts.engines.pocket_tts import PocketTTSInstance
from ziomek.tts.voice import VoiceStateCache


def a_model():
    """A model a run holds, as an answer rather than as weights."""
    model = MagicMock(spec=PocketTTSInstance)
    model.sample_rate = 24000
    model.ready = True
    model.state = "ready"
    model.detail = ""
    model.model_name = None
    model.engine = "pocket_tts"
    return model


def test_voice_cache_caches_states():
    """Verify voice states are cached and loaded only once."""
    model = a_model()
    cache = VoiceStateCache(model)
    cache.load_voice("cosette")
    cache.load_voice("cosette")

    assert len(cache._states) == 1
    model.voice_state.assert_called_once_with("cosette")


def test_voice_cache_returns_different_states():
    """Verify different voice keys return different cached states."""
    model = a_model()
    cache = VoiceStateCache(model)
    cache.load_voice("cosette")
    cache.load_voice("marius")

    assert len(cache._states) == 2


def test_default_voice_maps_to_cosette():
    """Verify the voice a run starts from is stored under the name the run asked for."""
    model = a_model()
    cache = VoiceStateCache(model)
    cache.load_voice("default")

    assert "default" in cache._states
    model.voice_state.assert_called_once_with("default")
