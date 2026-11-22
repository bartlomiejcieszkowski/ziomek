"""ziomek TTS voice state management."""

import logging
import os
from pathlib import Path

from ziomek.tts.engine import TTSModelWrapper
from ziomek.tts.voices import voice_parts

logger = logging.getLogger(__name__)


class VoiceStateCache:
    """Cache and load voice states for TTS."""

    def __init__(self, model: TTSModelWrapper, cache_dir: str | None = None):
        self._model = model
        self._cache_dir: Path | None = Path(cache_dir) if cache_dir else None
        self._states: dict[str, dict] = {}

    @property
    def cache_dir(self) -> Path | None:
        """Return the cache directory path."""
        return self._cache_dir

    def load_voice(self, voice_key: str) -> dict:
        """Load or retrieve cached voice state.

        The name may state its engine and the model it wants, as `voice@engine/model`. Uses catalog
        voice "cosette" as default when the name is "default". A name asking for a model this run
        did not ask for is still spoken, with the difference reported.
        """
        if voice_key in self._states:
            return self._states[voice_key]
        # What follows `@` states a wish, not a lookup: the engine knows voices by name alone.
        voice, _, stated_model = voice_parts(voice_key)
        spoken_with = self._model.loaded_model_name or "the model the engine chose"
        if stated_model and stated_model != self._model.loaded_model_name:
            logger.warning(
                'voice "%s" asks to be spoken with %s; this run speaks with %s, so that is what it gets',
                voice_key,
                stated_model,
                spoken_with,
            )
        # Use catalog voice "cosette" as default (same as TS pocket-tts-server.py)
        voice_to_use = voice if voice != "default" else "cosette"
        model_instance = self._model.model  # Access the underlying TTSModel instance
        state = model_instance.get_state_for_audio_prompt(voice_to_use)
        self._states[voice_key] = state
        return state
