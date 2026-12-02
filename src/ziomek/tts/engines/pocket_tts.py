"""The Pocket TTS speech family — the install, its models and voices, and a loaded model of it.

What this file answers used to live in `src/ziomek/tts/engine.py` as a wrapper over one model. It is
here now because a run can hold more than one family, and a family is the thing that states what it
can speak and what it can be asked for.
"""

from __future__ import annotations

import logging
from importlib.util import find_spec
from pathlib import Path
from typing import Any, Optional

import torch  # type: ignore[import-untyped]

from ziomek.tts.engines import FAILED, LOADING, NOT_INSTALLED, READY, FamilyNotInstalled, Voice

logger = logging.getLogger(__name__)

# The word a voice or a model list uses for this family. It is spelled as the package itself is
# named, because that is the word a voice names after `@`.
ENGINE = "pocket_tts"

# What Pocket TTS speaks at today. A model that states a rate of its own answers that one instead,
# which is what leaves room for a family that speaks at another rate.
FALLBACK_SAMPLE_RATE = 24000


def catalog_voices() -> list[str]:
    """Every voice Pocket TTS can speak, read from the package that would speak it.

    The package keeps a table of its voices with the clip each one is learned from, which is what the
    engine itself looks at. Nothing here writes those names down, which is how our list cannot fall
    behind theirs again.
    """
    from pocket_tts.utils.utils import _ORIGINS_OF_PREDEFINED_VOICES

    return sorted(_ORIGINS_OF_PREDEFINED_VOICES)


class PocketTTSInstance:
    """One Pocket TTS model a run holds, as the run asks it."""

    engine = ENGINE

    def __init__(self, model_name: str | None = None) -> None:
        self.model_name = model_name
        self.state = LOADING
        self.detail = ""
        self.sample_rate = FALLBACK_SAMPLE_RATE
        self._tts_model: Optional["TTSModel"] = None  # type: ignore[name-defined]  # type: ignore[name-defined]

    @property
    def key(self) -> str:
        """What this instance is known by: the family word, with the model named after it."""
        return self.engine if self.model_name is None else f"{self.engine}/{self.model_name}"

    @property
    def ready(self) -> bool:
        """Whether this model is up and can be spoken with now."""
        return self.state == READY

    @property
    def model(self):
        """The underlying Pocket TTS model, for the few calls that reach through this instance."""
        return self._tts_model

    def voices(self) -> list[Voice]:
        """The voices this model can be heard with, each naming this instance as the one that speaks it."""
        return [Voice(name=name, engine=self.engine, model=self.model_name) for name in catalog_voices()]

    def voice_state(self, voice: str) -> Any:
        """What this model needs in hand to speak in one of its voices.

        The name may carry the instance it wants, as `voice@engine/model`; what follows `@` is a wish
        that was already settled by whoever routed the voice, and the engine knows a voice by its
        name alone. The name "default" is the catalog voice this app has always started from.
        """
        from ziomek.tts.voices import voice_parts

        name, _, _ = voice_parts(voice)
        if self._tts_model is None:
            raise RuntimeError("TTS model not loaded")
        name_to_use = "cosette" if name == "default" else name
        return self._tts_model.get_state_for_audio_prompt(name_to_use)

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        """Bring this model up, asked for either by name or by a config file."""
        from pocket_tts import TTSModel  # type: ignore[import-untyped]

        if model:
            logger.info("Loading Pocket TTS model named: %s", model)
            self._tts_model = TTSModel.load_model(language=model)
        elif model_path:
            logger.info("Loading Pocket TTS model from: %s", model_path)
            self._tts_model = TTSModel.load_model(config=model_path)
        else:
            logger.info("Loading default Pocket TTS model")
            self._tts_model = TTSModel.load_model()

        self.model_name = model or (Path(model_path).stem if model_path else None) or self.model_name
        self.sample_rate = getattr(self._tts_model, "sample_rate", FALLBACK_SAMPLE_RATE)
        self.state = READY
        self.detail = ""
        logger.info(
            "Pocket TTS loaded: sample_rate=%d model=%s",
            self.sample_rate,
            type(self._tts_model).__name__,
        )

    def ensure_loaded(self, model: str | None = None, model_path: str | None = None) -> bool:
        """Bring the model asked for up, answering False when it could not be brought up."""
        if self._tts_model is not None:
            return True
        try:
            self.load(model=model, model_path=model_path)
            return True
        except Exception as exc:
            logger.exception("Failed to load TTS model")
            self.state = NOT_INSTALLED if find_spec("pocket_tts") is None else FAILED
            self.detail = str(exc)
            return False

    def speak(self, state: Any, text: str) -> torch.Tensor:  # type: ignore[name-defined]
        """Audio for text spoken in a voice state of this model's own."""
        if not self.ready:
            raise RuntimeError("TTS model not loaded")
        return self._tts_model.generate_audio(state, text)  # type: ignore[union-attr]


class PocketTTSFamily:
    """Pocket TTS as the run asks it: whether it is here, and what it can speak and be asked for."""

    engine = ENGINE

    def installed(self) -> bool:
        """Whether the package this family is built on is present in this environment."""
        return find_spec("pocket_tts") is not None

    def voices(self) -> list[str]:
        """Every voice this family can speak, from the package itself."""
        if not self.installed():
            return []
        return catalog_voices()

    def voices_still_to_fetch(self) -> int | None:
        """Nothing to add: the names this family answers are all the voices it can ever speak."""
        return None

    def fetch_voices(self, cache_dir: str | None = None) -> list[str] | None:
        """**[]**: this family keeps no voice back, so there is nothing here to bring down."""
        return []

    def models(self) -> list[str]:
        """The models this family can be asked for, in the order its own folder holds them.

        The family turns a model name into a config file of that name in its folder, so the folder is
        what states the answer. Nothing here writes the names down, which is how a model added in a
        new release of the engine is offered without a change on our side.
        """
        from pocket_tts.utils.config import CONFIGS_DIR

        return sorted(path.stem for path in CONFIGS_DIR.glob("*.yaml"))

    def languages(self, model: str | None) -> list[str]:
        """The languages a model of this family speaks, read from the word its own name begins with."""
        if model is None:
            return ["english"]
        return [model.partition("_")[0]]

    def make(self, model: str | None, cache_dir: str | None = None) -> PocketTTSInstance:
        """One model of this family, made and not brought up yet.

        Making a model and reading its weights are kept apart so a run can be built, and answered
        about, before any weights are read: the weights come when the run is asked to bring its
        models up, which is while the app comes up rather than at the first thing said.

        The cache the run was given is taken and not used: Pocket TTS keeps its own folder inside the
        package, so there is no place here to send it.
        """
        if not self.installed():
            raise FamilyNotInstalled(f"{ENGINE} is not installed here")
        return PocketTTSInstance(model_name=model)


FAMILY = PocketTTSFamily()
