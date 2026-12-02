"""The Kokoro family spoken by the torch package, through the `kokoro` install.

This family is the one whose voice catalog is not ours to write. The torch package keeps its voices as one
file per voice inside a Hugging Face cache, and keeps its language table out of sight in `misaki`, so what
this family can speak is decided by which voice files are already on the machine — a folder we can read,
not a list we maintain. That is deliberate: a list written in our code is what let our 26 voice names fall
one behind Pocket TTS's 27.

The package is imported inside `load`, never at module import, so a base install of the app can read this
file without having the extra installed.
"""

from __future__ import annotations

import logging
import os
from importlib.util import find_spec
from pathlib import Path
from typing import Any

from ziomek.tts.engines import (
    FAILED,
    LOADING,
    NOT_INSTALLED,
    READY,
    FamilyNotInstalled,
    Voice,
    VoicesNotFetched,
)

logger = logging.getLogger(__name__)

ENGINE = "kokoro"

# The model this package speaks from. It states no other, and it is the word a voice or a flag writes
# after the engine, so `models()` has to answer it rather than anything we invent.
REPO_ID = "hexgrad/Kokoro-82M"
REPO_CACHE_FOLDER = f"models--{REPO_ID.replace('/', '--')}"

# The rate this model is built for. The package never states one — its decoder turns 600 frames a second
# into 24000 samples and does not say so anywhere — so the number has to come from us, and it comes with
# the audio instead of being looked up afterwards.
SAMPLE_RATE = 24000
FALLBACK_SAMPLE_RATE = SAMPLE_RATE

# The language this family is asked for text in. The package can be pointed at others (its table holds
# eleven codes), but wiring that here would mean a voice word and a language disagreeing in our own names,
# so English stays until that is settled.
LANGUAGE_CODE = "a"


def _package_home() -> list[Path]:
    """Where the Hugging Face side of this package puts what it downloads, whether or not we are told."""
    stated = os.environ.get("HF_HOME")
    if stated:
        return [Path(stated) / "hub", Path(stated)]
    return [Path.home() / ".cache" / "huggingface" / "hub"]


def _cache_roots(cache_dir: str | None) -> list[Path]:
    """Where to look for this model: the folder the app was given first, then the place the package
    itself downloads to.

    Both are searched even when a folder was stated, because a run which was handed one still gets its
    voices downloaded where the package puts them, and a name list read only from the stated folder would
    leave out voices that run can speak with.
    """
    if cache_dir:
        root = Path(cache_dir)
        return ([root, root / "hub"] if (root / "hub").is_dir() else [root]) + _package_home()
    return _package_home()


def downloaded_voices(cache_dir: str | None) -> list[str]:
    """The voices already on this machine for this model, as the cache lays them out.

    A voice of this model is one file, `<name>.pt`, under a snapshot of the repo in the cache, so reading
    the names needs no weights and no connection — which is what lets `ziomek --list-voices` answer them.
    """
    names: set[str] = set()
    for root in _cache_roots(cache_dir):
        for voice_file in sorted(root.glob(f"{REPO_CACHE_FOLDER}/snapshots/*/voices/*.pt")):
            names.add(voice_file.stem)
    return sorted(names)


def _is_voice_file(name: str) -> bool:
    """Whether a path of the model's repository names one voice file."""
    return name.startswith("voices/") and name.endswith(".pt")


def repo_voice_names(cache_dir: str | None = None) -> list[str] | None:
    """The voices this model's repository holds, or None when the repository cannot be asked.

    Asked of the repository rather than written down here, because a list kept in our code is how our 26
    voice names once fell one behind Pocket TTS's 27. It costs a request — measured here at 565 ms for the
    first and 170 ms for a second — so it is asked when a list is printed or voices are fetched on purpose,
    and never while text is spoken.
    """
    try:
        from huggingface_hub import list_repo_files

        files = list_repo_files(REPO_ID)
    except Exception:  # no connection, no permission, or a package which cannot be reached: no answer
        return None
    return sorted(name.removeprefix("voices/").removesuffix(".pt") for name in files if _is_voice_file(name))


def repo_voice_count(cache_dir: str | None = None) -> int | None:
    """How many voice files the model's repository holds, or None when the repository cannot be asked.

    A voice of this model is fetched the first time it is spoken, so the names on this machine grow with
    use and say nothing by themselves about how many there are to have.
    """
    names = repo_voice_names(cache_dir)
    if names is None:
        return None
    return len(names)


def _download_a_voice(name: str, where: Path | None) -> str:
    """Fetch one voice file into the cache this app would read it back from.

    Only a folder the app was given is named. The package's own default is left to it, because a path we
    guessed at could put a voice where neither this app nor the package thinks to look for one.
    """
    from huggingface_hub import hf_hub_download

    if where is None:
        return hf_hub_download(repo_id=REPO_ID, filename=f"voices/{name}.pt")
    return hf_hub_download(repo_id=REPO_ID, filename=f"voices/{name}.pt", cache_dir=str(where))


def fetch_voice(name: str, cache_dir: str | None = None) -> bool:
    """Bring one voice of this model onto this machine, answering whether it came.

    A voice which would not download is logged and answered false rather than raised: a run which asked for
    fifty voices should keep the forty-nine it got, and say which one is missing.
    """
    where = Path(cache_dir) if cache_dir else None
    try:
        _download_a_voice(name, where)
    except Exception as exc:  # no connection, no permission: the voice stays where it is, and is named
        logger.warning("voice %s of %s could not be fetched: %s", name, REPO_ID, exc)
        return False
    return True


class KokoroInstance:
    """One torch Kokoro model a run holds, as the run asks it."""

    engine = ENGINE

    def __init__(
        self,
        model_name: str | None = None,
        pipeline: Any = None,
        voice_names: list[str] | None = None,
        cache_dir: str | None = None,
    ) -> None:
        self.model_name: str | None = model_name or REPO_ID
        self.state = LOADING
        self.detail = ""
        self.sample_rate = FALLBACK_SAMPLE_RATE
        self.cache_dir = cache_dir
        self.voice_names = list(voice_names) if voice_names is not None else []
        # A pipeline handed in is the package's own standing in for a test; nothing else here reaches into
        # it beyond the calls the package answers.
        self._pipeline: Any = pipeline

    @property
    def key(self) -> str:
        """What this instance is known by: the family word, with the model named after it."""
        return self.engine if self.model_name is None else f"{self.engine}/{self.model_name}"

    @property
    def ready(self) -> bool:
        """Whether this model is up and can be spoken with now."""
        return self.state == READY

    @property
    def pipeline(self) -> Any:
        """The underlying `kokoro.KPipeline`, for the few calls that reach through this instance."""
        return self._pipeline

    def voices(self) -> list[Voice]:
        """The voices this model can be heard with, each naming this instance as the one that speaks it.

        The names are the voice files the cache held when this instance was made — the package states none
        of its own — so a voice here is a file on disk, and not a name we hoped for.
        """
        return [Voice(name=name, engine=self.engine, model=self.model_name) for name in self.voice_names]

    def voice_state(self, voice: str) -> Any:
        """What this model needs in hand to speak in one of its voices.

        The name may carry the instance it wants, as `voice@engine/model`; what follows `@` is a wish that
        was already settled by whoever routed the voice, and the package knows a voice by its file name. The
        state is the tensor the package loaded, handed on as it came — `__call__` accepts it back as it is.
        """
        from ziomek.tts.voices import voice_parts

        name, _, _ = voice_parts(voice)
        if self._pipeline is None:
            raise RuntimeError("TTS model not loaded")
        return self._pipeline.load_voice(name)

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        """Bring this model up, which for this family means reading the decoder out of the cache."""
        if self._pipeline is None:
            from kokoro import KPipeline  # type: ignore[import-untyped]

            logger.info("Loading torch Kokoro model from: %s", REPO_ID)
            self._pipeline = KPipeline(LANGUAGE_CODE, repo_id=REPO_ID, device=None)
            if not self.voice_names:
                self.voice_names = downloaded_voices(self.cache_dir)

        self.model_name = model or self.model_name
        self.sample_rate = getattr(self._pipeline, "sample_rate", FALLBACK_SAMPLE_RATE)
        self.state = READY
        self.detail = ""
        logger.info("Torch Kokoro loaded: sample_rate=%d model=%s", self.sample_rate, self.key)

    def ensure_loaded(self, model: str | None = None, model_path: str | None = None) -> bool:
        """Bring the model asked for up, answering False when it could not be brought up."""
        if self._pipeline is not None:
            return True
        try:
            self.load(model=model, model_path=model_path)
            return True
        except Exception as exc:
            logger.exception("Failed to load torch Kokoro model")
            self.state = NOT_INSTALLED if find_spec(ENGINE) is None else FAILED
            self.detail = str(exc)
            return False

    def speak(self, state: Any, text: str) -> Any:
        """Audio for text spoken in a voice state of this model's own.

        Audio alone, as every family answers it: whoever writes the file reads the rate off the
        instance, so a rate handed back alongside the audio would be a second answer with no reader.

        The pipeline yields one result per sentence of the text, and each carries audio already at this
        model's rate; the first is what a caller asked for when they handed us one sentence.
        """
        if not self.ready:
            raise RuntimeError("TTS model not loaded")
        for result in self._pipeline(text, voice=state):  # type: ignore[operator]
            audio = result.audio
            if audio is not None:
                return audio
        raise RuntimeError(f"{self.key} said nothing for the text it was given")


class KokoroFamily:
    """The torch Kokoro install: the model it speaks, and which voices are already on this machine."""

    engine = ENGINE

    def __init__(self, cache_dir: str | None = None) -> None:
        self.cache_dir = cache_dir

    def installed(self) -> bool:
        """Whether the package this family is built on is here at all."""
        return find_spec(ENGINE) is not None

    def voices(self) -> list[str]:
        """The voice words this family can speak, which are the voice files already in the cache."""
        return downloaded_voices(self.cache_dir)

    def models(self) -> list[str]:
        """The models this family can be asked for — one, named by the repo the package speaks from."""
        return [REPO_ID]

    def languages(self, model: str | None) -> list[str]:
        """The words this model speaks text in, which here is English alone."""
        return ["english"]

    def voices_still_to_fetch(self) -> int | None:
        """How many voices of this model are held by the repository and not yet by this machine.

        The package brings a voice down the first time it is asked for, so the names answered here are only
        the ones already downloaded, and a printed list of them alone reads like a one-voice model. The
        rest are counted at the repository, and nothing is said when the repository cannot be asked.
        """
        held = repo_voice_count(self.cache_dir)
        if held is None:
            return None
        return max(held - len(self.voices()), 0)

    def fetch_voices(self, cache_dir: str | None = None) -> list[str] | None:
        """Bring the voices of this model which are held at the repository onto this machine.

        A speaking brings down the voice it needs by itself, so fetching is for someone who would rather pay for
        it once, before a run rather than inside one: `ziomek --fetch-voices`. What it could not do is raised as
        `VoicesNotFetched` rather than answered: a repository which would not say what it holds, or voices which
        would not come down, are shortfalls the caller has to see, and voices which did arrive travel with the
        refusal. An empty list answers a family which already holds every voice it names.
        """
        where = cache_dir or self.cache_dir
        wanted = repo_voice_names(where)
        if wanted is None:
            raise VoicesNotFetched(f"the repository {REPO_ID} would not say what voices it holds")
        already_here = set(self.voices())
        fetched: list[str] = []
        failed: list[str] = []
        for name in wanted:
            if name in already_here:
                continue
            if fetch_voice(name, where):
                fetched.append(name)
            else:
                failed.append(name)
        if failed:
            raise VoicesNotFetched(
                f"{len(failed)} of its voices would not come down: {', '.join(sorted(failed))}",
                fetched,
            )
        return sorted(fetched)

    def make(self, model: str | None, cache_dir: str | None = None) -> KokoroInstance:
        """One model of this family, made and not brought up yet.

        The cache the run was given is where the downloaded voices are looked for; a family built with
        none of its own then reads the cache this machine keeps by default.

        Raises:
            FamilyNotInstalled: when the package this family is built on is not here at all.
        """
        if not self.installed():
            raise FamilyNotInstalled(f"{ENGINE} is not installed here")
        where = cache_dir or self.cache_dir
        return KokoroInstance(
            model_name=model or REPO_ID,
            voice_names=downloaded_voices(where),
            cache_dir=where,
        )


FAMILY = KokoroFamily()
