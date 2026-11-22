"""ziomek TTS engine — Pocket TTS model management."""

import logging
from typing import Optional

import torch  # type: ignore[import-untyped]

logger = logging.getLogger(__name__)


class TTSModelWrapper:
    """Wrapper around pocket_tts.TTSModel."""

    def __init__(self):
        self._tts_model = None  # type: Optional["TTSModel"]  # type: ignore[name-defined]
        self.sample_rate: int = 24000
        # What this run asked the engine for, as a name. A model read from a file is named by that
        # file, and nothing stated leaves the choice to the engine, which answers as None.
        self.loaded_model_name: str | None = None

    @property
    def model(self):
        """Expose the underlying TTS model instance."""
        return self._tts_model

    def load(self, tts_model: str | None = None, model_path: str | None = None) -> None:
        """Load the Pocket TTS model, asked for either by name or by a config file."""
        from pocket_tts import TTSModel  # type: ignore[import-untyped]

        if tts_model:
            logger.info("Loading Pocket TTS model named: %s", tts_model)
            self._tts_model = TTSModel.load_model(language=tts_model)
        elif model_path:
            logger.info("Loading Pocket TTS model from: %s", model_path)
            self._tts_model = TTSModel.load_model(config=model_path)
        else:
            logger.info("Loading default Pocket TTS model")
            self._tts_model = TTSModel.load_model()

        from pathlib import Path

        self.loaded_model_name = tts_model or (Path(model_path).stem if model_path else None)

        logger.info(
            "Pocket TTS loaded: sample_rate=%d model=%s",
            self.sample_rate,
            type(self._tts_model).__name__,
        )

    def ensure_loaded(self, tts_model: str | None = None, model_path: str | None = None) -> bool:
        """Ensure the model asked for is loaded, return False if it fails."""
        if self._tts_model is not None:
            return True
        try:
            self.load(tts_model=tts_model, model_path=model_path)
            return True
        except Exception:
            logger = logging.getLogger(__name__)
            logger.exception("Failed to load TTS model")
            return False

    @property
    def ready(self) -> bool:
        """Return True if model is loaded."""
        return self._tts_model is not None

    def generate_audio(self, voice_state: dict, text: str) -> torch.Tensor:  # type: ignore[name-defined]
        """Generate audio from text and voice state."""
        if not self.ready:
            raise RuntimeError("TTS model not loaded")
        return self._tts_model.generate_audio(voice_state, text)  # type: ignore[union-attr]
