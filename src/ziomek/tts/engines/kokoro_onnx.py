"""The Kokoro family spoken from two files held on disk, through the `kokoro-onnx` package.

This is the one speech family here that reaches no network. It speaks from an ONNX model file and a
voices bundle — both must be present on disk, because the package neither ships them nor fetches them —
so what this family can be asked for is decided by a folder rather than by a list written in our code.

The package is imported inside `load`, never at module import, so a base install of the app can read this
file without having the extra installed.
"""

from __future__ import annotations

import logging
from importlib.util import find_spec
from pathlib import Path
from typing import Any, TypeGuard

from ziomek.tts.engines import (
    FAILED,
    LOADING,
    NOT_INSTALLED,
    READY,
    FamilyNotInstalled,
    Voice,
)

logger = logging.getLogger(__name__)

ENGINE = "kokoro_onnx"

# The rate the package reports (`kokoro_onnx.SAMPLE_RATE`). Stated here so an instance can answer a rate
# before its first play: whoever gets audio needs the number to put it in a wav file, and asking after the
# first play leaves the first caller without one.
FALLBACK_SAMPLE_RATE = 24000

MODEL_SUFFIXES = (".onnx",)
VOICE_SUFFIXES = (".bin",)

# Where a cache laid out by hand puts this family, under the app's `cache_dir`.
CACHE_FOLDER = "kokoro-onnx"


def _files(folder: Path, suffixes: tuple[str, ...]) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(item for item in folder.iterdir() if item.suffix in suffixes and item.is_file())


def holds_model_and_voices(folder: Path | None) -> TypeGuard[Path]:
    """Whether this folder holds both halves a Kokoro ONNX model needs: the model and its voices."""
    if folder is None or not folder.is_dir():
        return False
    return bool(_files(folder, MODEL_SUFFIXES)) and bool(_files(folder, VOICE_SUFFIXES))


def model_folder(
    model: str | None = None,
    model_path: str | None = None,
    cache_dir: str | None = None,
) -> Path | None:
    """The folder a Kokoro ONNX model is read from, or None when nothing here states one.

    A path stated for the run wins — whether it names the model file or the folder holding it — so a
    machine that was set up by hand can say where things are. Otherwise the app's cache folder under
    `cache_dir` is asked, which is where a folder laid out in advance puts its models.
    """
    if model_path:
        stated = Path(model_path)
        folder = stated if stated.is_dir() else stated.parent
        if holds_model_and_voices(folder):
            return folder
    if cache_dir:
        base = Path(cache_dir) / CACHE_FOLDER
        if model and holds_model_and_voices(base / model):
            return base / model
        if base.is_dir():
            for candidate in sorted(path for path in base.iterdir() if path.is_dir()):
                if holds_model_and_voices(candidate):
                    return candidate
    return None


def voice_names(folder: Path | None) -> list[str]:
    """The words the voices bundle in a folder holds, without opening the model that sits beside it.

    The names are the entries of the bundle, so they are answered by reading its index, and the file is
    mapped rather than copied into memory. That is what makes this cheap next to bringing a session up from
    the same folder: measured here, 39 ms to name 54 voices against 1670 ms to open the model. A bundle that
    cannot be understood answers nothing, since a family which cannot name its voices should add none to a
    list rather than state words it has no way to speak.
    """
    if folder is None:
        return []
    # The bundle is named for the model it belongs to (`voices-v1.0.bin`), so it is found by its ending
    # rather than by an exact name, which is also how the family decides a folder can be spoken from.
    bundles = _files(folder, VOICE_SUFFIXES)
    if not bundles:
        return []
    bundle = bundles[0]
    try:
        import numpy as np

        held = np.load(bundle, mmap_mode="r")
        names = list(held.files)
    except Exception:  # a file which is not a bundle of voices is not a list of voices, whatever else it is
        return []
    return sorted(names)


class KokoroOnnxInstance:
    """One Kokoro ONNX model a run holds, as the run asks it."""

    engine = ENGINE

    def __init__(
        self,
        model_name: str | None = None,
        session: Any = None,
        folder: Path | None = None,
        cache_dir: str | None = None,
    ) -> None:
        self.model_name = model_name
        self.state = LOADING
        self.detail = ""
        self.sample_rate = FALLBACK_SAMPLE_RATE
        self.folder = folder
        self.cache_dir = cache_dir
        # A session handed in is the package's engine object standing in for a test; nothing else here
        # reaches into it beyond the calls the package answers.
        self._session: Any = session

    @property
    def key(self) -> str:
        """What this instance is known by: the family word, with the model named after it."""
        return self.engine if self.model_name is None else f"{self.engine}/{self.model_name}"

    @property
    def ready(self) -> bool:
        """Whether this model is up and can be spoken with now."""
        return self.state == READY

    @property
    def session(self) -> Any:
        """The underlying `kokoro_onnx.Kokoro` object, for the few calls that reach through this instance."""
        return self._session

    def voices(self) -> list[Voice]:
        """The voices this model can be heard with, each naming this instance as the one that speaks it."""
        if self._session is None:
            return []
        return [Voice(name=name, engine=self.engine, model=self.model_name) for name in self._session.get_voices()]

    def voice_state(self, voice: str) -> Any:
        """What this model needs in hand to speak in one of its voices.

        The name may carry the instance it wants, as `voice@engine/model`; what follows `@` is a wish that
        was already settled by whoever routed the voice, and the package knows a voice by its name alone.
        The state is the package's own style object, handed on as it came — a copy would not be accepted
        back by `create`.
        """
        from ziomek.tts.voices import voice_parts

        name, _, _ = voice_parts(voice)
        if self._session is None:
            raise RuntimeError("TTS model not loaded")
        return self._session.get_voice_style(name)

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        """Bring this model up from the files on disk, or hand back the reason it could not be."""
        if self._session is None:
            import kokoro_onnx  # type: ignore[import-untyped]

            folder = self.folder or model_folder(
                model=model or self.model_name,
                model_path=model_path,
                cache_dir=self.cache_dir,
            )
            if folder is None:
                raise FileNotFoundError(
                    f"{ENGINE} speaks from files on disk and none were found; state where they are with"
                    " model_path or place them under cache_dir/kokoro-onnx/"
                )
            model_files = _files(folder, MODEL_SUFFIXES)
            voice_files = _files(folder, VOICE_SUFFIXES)
            if not model_files or not voice_files:
                raise FileNotFoundError(f"{folder} holds no Kokoro ONNX model and voices bundle together")

            logger.info("Loading Kokoro ONNX model from: %s", folder)
            self._session = kokoro_onnx.Kokoro(
                model_path=str(model_files[0]),
                voices_path=str(voice_files[0]),
            )
            self.sample_rate = getattr(kokoro_onnx, "SAMPLE_RATE", FALLBACK_SAMPLE_RATE)

        self.model_name = model or self.model_name
        self.state = READY
        self.detail = ""
        logger.info("Kokoro ONNX loaded: sample_rate=%d model=%s", self.sample_rate, self.key)

    def ensure_loaded(self, model: str | None = None, model_path: str | None = None) -> bool:
        """Bring the model asked for up, answering False when it could not be brought up."""
        if self._session is not None:
            return True
        try:
            self.load(model=model, model_path=model_path)
            return True
        except Exception as exc:
            logger.exception("Failed to load Kokoro ONNX model")
            self.state = NOT_INSTALLED if find_spec(ENGINE) is None else FAILED
            self.detail = str(exc)
            return False

    def speak(self, state: Any, text: str) -> Any:
        """Audio for text spoken in a voice state of this model's own.

        Audio alone, as every family answers it: whoever writes the file reads the rate off the
        instance, so a rate handed back alongside the audio would be a second answer with no reader.
        """
        if not self.ready:
            raise RuntimeError("TTS model not loaded")
        audio, rate = self._session.create(text, state)  # type: ignore[union-attr]
        self.sample_rate = rate
        return audio


class KokoroOnnxFamily:
    """The Kokoro ONNX install: what files it speaks from, and what those files can say."""

    engine = ENGINE

    def __init__(
        self,
        folder: Path | None = None,
        session: Any = None,
        cache_dir: str | None = None,
    ) -> None:
        self.folder = folder
        self.cache_dir = cache_dir
        self._session: Any = session

    def installed(self) -> bool:
        """Whether the package this family is built on is here at all."""
        return find_spec(ENGINE) is not None

    def _folder(self, model: str | None = None, cache_dir: str | None = None) -> Path | None:
        # The cache the run was given outranks the one the family was built with, because it is the
        # place this start-up was told to look.
        return self.folder or model_folder(model=model, cache_dir=cache_dir or self.cache_dir)

    def voices(self) -> list[str]:
        """The voice words this family can speak, whether or not anything has been brought up.

        A session in hand answers its own names, since those are the words that model speaks with. With no
        session, the names are read from the voices bundle of the folder this family was told to speak from,
        which is what a printed list asks for and is a fraction of bringing the model up. Nothing is
        answered when there is no folder to look in, or no bundle a reader understands inside it.
        """
        if self._session is not None:
            return list(self._session.get_voices())
        return voice_names(self._folder())

    def models(self) -> list[str]:
        """The models this environment could actually load, which are the folders holding both halves."""
        folder = self._folder()
        if not holds_model_and_voices(folder):
            return []
        # The model file's name with its one extension taken off, not `Path.stem`: a file named
        # `kokoro-v1.0.onnx` is asked for as `kokoro-v1.0`, and `Path.stem` would cut at the last dot and
        # hand back `kokoro-v1`, a name nothing on disk answers to.
        model_file = _files(folder, MODEL_SUFFIXES)[0]
        return [model_file.name.removesuffix(model_file.suffix)]

    def voices_still_to_fetch(self) -> int | None:
        """Nothing to add: every voice of the bundle in hand is named, and a family with no bundle to read
        speaks no voices at all, so there is nothing here which is spoken without being named."""
        return None

    def fetch_voices(self, cache_dir: str | None = None) -> list[str] | None:
        """**None**: this family's voices are rows of one bundle file, which is either on this machine or not.

        There is no per-voice thing to fetch here, so being asked to fetch is refused rather than answered
        with an empty list, which would read as "I looked and there was nothing to get".
        """
        return None

    def languages(self, model: str | None) -> list[str]:
        """The words this model speaks text in — the one language this model was trained for."""
        return ["english"]

    def make(self, model: str | None, cache_dir: str | None = None) -> KokoroOnnxInstance:
        """One model of this family, made and not brought up yet.

        The cache the run was given decides where the files are looked for.

        Raises:
            FamilyNotInstalled: when the package this family is built on is not here at all.
        """
        if not self.installed():
            raise FamilyNotInstalled(f"{ENGINE} is not installed here")
        return KokoroOnnxInstance(
            model_name=model,
            session=self._session,
            folder=self._folder(model, cache_dir),
            cache_dir=cache_dir or self.cache_dir,
        )


FAMILY = KokoroOnnxFamily()
