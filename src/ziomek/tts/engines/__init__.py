"""ziomek speech engines — the calls a speech family answers, so a run can hold more than one.

A family is the install: it states the word it is known by, whether it is present, the voices it can
ever speak, the models it can be asked for and what those models speak. An instance is one loaded
model of a family: it answers whether it can speak now, why not when it cannot, its rate, a voice
state of its own, and audio for text spoken in that state.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Protocol

# The words an instance answers for what it is doing. `ready` alone was not enough: `false` would
# cover both "the weights are still coming up and this will speak soon" and "this one can never be
# here", which ask different things of whoever asked.
READY = "ready"
LOADING = "loading"
NOT_INSTALLED = "not_installed"
FAILED = "failed"


@dataclass(frozen=True)
class Voice:
    """One voice a run can be heard with, stated by the instance that answers it.

    Held as a thing rather than a string so no reader builds a name by hand: the flat list an API or
    a page reads is built from these, and it is the run that decides whether a name needs the engine
    and model after it.
    """

    name: str
    engine: str
    model: str | None

    @property
    def full_name(self) -> str:
        """The name as it can be written for any run, with the instance that answers it stated."""
        if self.model is None:
            return f"{self.name}@{self.engine}"
        return f"{self.name}@{self.engine}/{self.model}"

    def spoken_as(self, several_instances: bool) -> str:
        """The name to show or store: plain while one instance speaks, full when several do."""
        return self.full_name if several_instances else self.name


class FamilyNotInstalled(Exception):
    """The package a family is built on is not in this environment, so no model of it can be had."""


class VoicesNotFetched(Exception):
    """A family was asked to fetch voices and could not do it now.

    Carries `fetched`, the voices which did come down before the ask failed, because a fetch which lost two of
    three voices still changed this machine, and saying which arrived is the difference between re-running the
    command and hunting for what happened. This is kept apart from a family answering `fetch_voices` with
    **None**, which is no failure at all: it means the family has no such thing as a per-voice fetch.
    """

    def __init__(self, reason: str, fetched: "list[str] | None" = None) -> None:
        super().__init__(reason)
        self.reason = reason
        self.fetched = list(fetched or [])


class SpeechInstance(Protocol):
    """One loaded model of a family, as a run holds it."""

    engine: str
    model_name: str | None
    state: str
    detail: str
    sample_rate: int

    @property
    def key(self) -> str:
        """What this model is known by, so a voice can name the one it wants."""
        ...

    @property
    def ready(self) -> bool:
        """Whether this instance can be spoken with now."""
        ...

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        """Read the weights this model needs, asked for either by name or by a config file."""
        ...

    def voices(self) -> list[Voice]:
        """The voices this instance answers, each naming the instance that speaks it."""
        ...

    def voice_state(self, voice: str) -> Any:
        """What this instance needs in hand to speak in one of its voices."""
        ...

    def speak(self, state: Any, text: str) -> Any:
        """Audio for text spoken in a voice state of this instance's own."""
        ...


class SpeechFamily(Protocol):
    """A speech family as the run asks it: the install, its voices, its models, and a model it makes."""

    engine: str

    def installed(self) -> bool:
        """Whether the package this family is built on is present in this environment."""
        ...

    def voices(self) -> list[str]:
        """Every voice this family can ever speak, read from the family itself, not copied here."""
        ...

    def models(self) -> list[str]:
        """The models this family can be asked for, in the order the family holds them."""
        ...

    def languages(self, model: str | None) -> list[str]:
        """The languages a model of this family speaks."""
        ...

    def voices_still_to_fetch(self) -> int | None:
        """How many voices this family could speak here that it cannot yet name, or None.

        A family which names every voice it can speak answers None, which is how a printed list tells a
        family with nothing held back apart from one that keeps its voices as files elsewhere and brings one
        down the first time it is asked for. A family which cannot ask what it holds answers None too, since
        a number which might be wrong reads as a fact about the model.
        """
        ...

    def fetch_voices(self, cache_dir: str | None = None) -> list[str] | None:
        """Bring the voices this family holds back onto this machine, naming those fetched.

        Two answers and one exception, and they mean different things: **None** when this family has no such
        thing as a per-voice fetch (its voices are rows of one bundle it cannot ask for piece by piece) — a fact
        about the family, not a failure, so a command is expected to say so and go on; **[]** when it names every
        voice it can speak and so had nothing to fetch; the names fetched otherwise. When a family was asked and
        could not comply **now** — its repository would not say what it holds, or voices would not come down —
        it raises `VoicesNotFetched`, carrying whatever did come.

        This split was earned the hard way: answering None for both cases made `ziomek --fetch-voices` fetch 53
        voices and leave a failing code, because a family whose voices arrive as one bundle could never succeed.
        """
        ...

    def make(self, model: str | None, cache_dir: str | None = None) -> SpeechInstance:
        """One model of this family, made and not brought up yet, or left to the family.

        The cache the run was given travels with the request, because a family that speaks from files
        on disk looks for them under it and would otherwise say they were not found.

        Raises:
            FamilyNotInstalled: when the package this family is built on is not here at all.
        """
        ...


def families(cache_dir: str | None = None) -> list[SpeechFamily]:
    """Every speech family this app knows, in the order it would ask them.

    A directory is asked about because some families keep what they speak with as files on disk, and a
    family asked about nothing reports none of them: the printed names of a machine which holds its
    weights elsewhere would otherwise leave out the families it can actually speak with. Families which
    need no directory are answered by the same object as ever, so a caller asking about nothing pays
    nothing and sees exactly what it saw before.
    """
    from ziomek.tts.engines.kokoro import FAMILY as KOKORO_FAMILY
    from ziomek.tts.engines.kokoro import KokoroFamily
    from ziomek.tts.engines.kokoro_onnx import FAMILY as KOKORO_ONNX_FAMILY
    from ziomek.tts.engines.kokoro_onnx import KokoroOnnxFamily
    from ziomek.tts.engines.pocket_tts import FAMILY

    if cache_dir is None:
        # The order is the order a run asks them in, so Pocket TTS keeps the place it has always had.
        return [FAMILY, KOKORO_ONNX_FAMILY, KOKORO_FAMILY]
    return [FAMILY, KokoroOnnxFamily(cache_dir=cache_dir), KokoroFamily(cache_dir=cache_dir)]


def family_named(word: str) -> SpeechFamily | None:
    """The family known by this word, or None when no family here answers to it."""
    for family in families():
        if family.engine == word:
            return family
    return None


def installed_families(cache_dir: str | None = None) -> list[SpeechFamily]:
    """The families this environment could actually speak with, if asked.

    A directory travels with the ask so a family whose names live in files there is counted as having
    them; whether a package is here at all does not depend on where its weights are kept.
    """
    return [family for family in families(cache_dir=cache_dir) if family.installed()]


def voice_words(cache_dir: str | None = None) -> list[str]:
    """Every voice the families here can speak, named by the voice alone.

    This is the answer for a caller that holds no run to ask — a roster built on its own, or a command
    printed before anything is loaded. A run that exists answers its own names through `Speech`, which
    states the model as soon as more than one is held.
    """
    return [name for family in installed_families(cache_dir=cache_dir) for name in family.voices()]


def model_name_known_here(value: str) -> str:
    """A model name as it was stated, checked that the family it names is one here.

    The word before the slash states which family is asked, so one list can hold models of more than one
    family — and the word has to survive the check, because dropping it would send every name in the list
    to the first family here. A word naming no family here names no model, and says so.
    """
    engine, slash, rest = value.partition("/")
    if slash and not rest:
        raise ValueError(f"{value} states a family and names no model in it")
    if slash and family_named(engine) is None:
        raise ValueError(f"{engine} names an engine this app does not answer, so {value} names no model")
    return value
