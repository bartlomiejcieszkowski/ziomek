"""ziomek TTS voice state management."""

import os
from pathlib import Path

from ziomek.tts.engines import SpeechInstance


class VoiceStateCache:
    """Cache and load voice states for TTS."""

    def __init__(self, model: SpeechInstance, cache_dir: str | None = None):
        self._model = model
        self._cache_dir: Path | None = Path(cache_dir) if cache_dir else None
        self._states: dict[str, dict] = {}

    @property
    def cache_dir(self) -> Path | None:
        """Return the cache directory path."""
        return self._cache_dir

    def load_voice(self, voice: str) -> dict:
        """Load or retrieve the state this model needs to speak one of its voices.

        The name arrives plain, because whoever asked already settled which model speaks it: a name
        that stated a model the run does not hold never reaches here, it is refused at the door.
        """
        if voice in self._states:
            return self._states[voice]
        state = self._model.voice_state(voice)
        self._states[voice] = state
        return state
        self._states[voice_key] = state
        return state
