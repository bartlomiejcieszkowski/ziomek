"""The speech a run holds — the models it was asked for, and what can be spoken with each."""

from __future__ import annotations

import logging
from collections.abc import Sequence
from typing import Any, Callable, Never

from ziomek.tts.engines import FAILED, LOADING, NOT_INSTALLED, READY, FamilyNotInstalled, SpeechInstance, families
from ziomek.tts.voices import voice_parts

logger = logging.getLogger(__name__)


class UnloadedInstance:
    """A model a run was asked for and could not be given, kept so the difference is stated.

    A model that is missing is not hidden from the page or the tools, because the thing a reader does
    about it depends on which kind of missing it is: weights still coming up, no install here at all,
    or an error while loading.
    """

    def __init__(self, engine: str, model_name: str | None, state: str, detail: str) -> None:
        self.engine = engine
        self.model_name = model_name
        self.key = engine if model_name is None else f"{engine}/{model_name}"
        self.state = state
        self.detail = detail
        # A model that is not up speaks at no rate at all, so nothing should write audio with this.
        self.sample_rate = 0

    @property
    def ready(self) -> bool:
        """A model a run could not be given is never able to speak."""
        return False

    @property
    def model(self):
        """There is no engine behind a model a run could not be given."""
        return None

    def voices(self) -> list:
        """Nothing can be heard from a model a run could not be given."""
        return []

    def voice_state(self, voice: str) -> Any:
        raise RuntimeError(f"{self.key} is not here: {self.state}")

    def speak(self, state: Any, text: str) -> Any:
        raise RuntimeError(f"{self.key} is not here: {self.state}")

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        raise RuntimeError(f"{self.key} is not here: {self.state}")


def bring_an_instance_up(instance: SpeechInstance, model_path: str | None = None) -> str | None:
    """Read one model's weights, leaving it saying why when that fails. None when they came in.

    A refusal is recorded on the model itself — state `failed`, and the reason in its detail — because the
    state is what every reader asks, not only the caller who happened to load it. `src/ziomek/api/tts.py:50`
    answers a page with this state, and a measurement reaching weights on its own used to leave a refused
    model reading as `loading`, printed one line above the truth: `bring up kokoro_onnx: loading in 0.00 s`
    beside `not measured kokoro_onnx: kokoro_onnx did not come ready`.
    """
    try:
        instance.load(model=instance.model_name, model_path=model_path)
    except Exception as exc:
        instance.state = FAILED
        instance.detail = str(exc)
        return str(exc)
    return None


class Speech:
    """The models a run holds, as one answer about what can be spoken with them."""

    def __init__(self, instances: Sequence[SpeechInstance], cache_dir: str | None = None) -> None:
        self.instances = list(instances)
        self.cache_dir = cache_dir
        self._caches: dict[str, Any] = {}

    @property
    def ready_instances(self) -> list[SpeechInstance]:
        """The models this run can actually be heard with right now."""
        return [instance for instance in self.instances if instance.ready]

    @property
    def ready(self) -> bool:
        """Whether anything this run holds can be spoken with."""
        return bool(self.ready_instances)

    def _several_models_held(self) -> bool:
        """Whether a voice has to name its model to be answered here."""
        return len(self.instances) > 1

    def voices(self) -> list[str]:
        """Every voice this run can be heard with, each written the way it has to be written here.

        A name is written on its own while one model is held, and carries the model as soon as more
        than one is, because the same voice word can then mean two different speakers. A model a run
        could not be given answers no voice, so it adds nothing to this list.
        """
        several = self._several_models_held()
        return [voice.spoken_as(several) for instance in self.instances for voice in instance.voices()]

    @property
    def default(self) -> str:
        """The name a voice written on its own is answered by: the first model this run holds.

        The first model held rather than the first one up, because whoever picks a voice does so before
        any weights are read, and an empty answer would leave a page with nothing to show it.
        """
        for instance in self.instances:
            for voice in instance.voices():
                return voice.spoken_as(self._several_models_held())
        return ""

    def cache_of(self, instance: SpeechInstance) -> Any:
        """The voice states belonging to one model, kept apart from every other model's.

        What a model needs in hand to speak a voice is its own shape, so a state learned from one
        model is never handed to another.
        """
        cache = self._caches.get(instance.key)
        if cache is None:
            from ziomek.tts.voice import VoiceStateCache

            cache = VoiceStateCache(instance, self.cache_dir)
            self._caches[instance.key] = cache
        return cache

    def bring_up(self, model_path: str | None = None) -> list[str]:
        """Read the weights of every model this run holds that is not up yet, stating what fails.

        A model whose weights are not there is left saying why rather than dropped, so the models
        that did come up are still spoken with: a run is not stopped by one model it cannot be
        given. The reasons come back as words, which is what a start-up logs and a page shows.
        """
        problems: list[str] = []
        for instance in self.instances:
            if instance.state != LOADING:
                # A model already up has nothing to read, and one that failed says its reason once.
                continue
            reason = bring_an_instance_up(instance, model_path)
            if reason is not None:
                logger.warning("TTS model %s could not be loaded, so it speaks nothing: %s", instance.key, reason)
                problems.append(f"{instance.key} could not be loaded, so it speaks nothing: {reason}")
        return problems

    def find(self, voice_key: str) -> tuple[SpeechInstance, str]:
        """The model this run speaks this voice with, and the name to ask that model with.

        A voice can state the model it wants after `@`, and a run that holds several answers by that
        model rather than by whichever one came first. A voice that states none is answered by the
        first model that can speak at all, which is how a run holding one model still answers a plain
        name such as "default".

        Raises:
            ValueError: when nothing this run holds would speak this voice, with the reason read the
                same way the voice was said, so a page and a tool state the same thing.
        """
        voice, engine, model = voice_parts(voice_key)
        ready = self.ready_instances
        if not engine and not model:
            # A name stating nothing is answered by the first model that can speak at all, which is
            # how a run holding one model answers every voice today, including "default".
            if ready:
                return ready[0], voice
            return self._spoke_nothing(voice_key)
        for instance in ready:
            if engine and instance.engine != engine:
                continue
            if model and instance.model_name != model:
                continue
            return instance, voice
        return self._spoke_nothing(voice_key)

    def _spoke_nothing(self, voice_key: str) -> Never:
        """Stop, saying what this run does speak with, which is what a reader asks next."""
        held = ", ".join(instance.key for instance in self.ready_instances) or "nothing"
        raise ValueError(f"{voice_key} names no voice this run can speak; this run speaks with {held}")

    def speaks(self, voice_key: str) -> bool:
        """Whether this run holds a model that would speak this voice."""
        try:
            self.find(voice_key)
        except ValueError:
            return False
        return True


def _family_and_model(word: str) -> tuple[str, str | None]:
    """The family a model word states, and the model it states within that family.

    A name is written `family/model` when a person states the family first, and read back as
    `model@family` from what the lists print, so both spellings name one model of one family. A bare
    word states no family: it is either a family whose own default answers, or a model with no family
    stated, which the first family here answers.
    """
    engine, slash, rest = word.partition("/")
    if slash:
        return engine, rest or None
    model, at, suffix = word.rpartition("@")
    if at:
        return suffix, model or None
    return word, None


def build_speech(
    models: list[str],
    allow_several: bool,
    make: Callable[[str | None], SpeechInstance] | None = None,
    cache_dir: str | None = None,
) -> tuple[Speech, list[str]]:
    """The speech a run should hold, and the words about anything that could not be had.

    A model is asked of the family named in its own name, written either `family/model` or the way the
    lists print it as `model@family`, or of the first family here when no family is stated. A model that
    cannot be had is kept as an answer about what went wrong, rather than tried again for each say.
    """
    known = families()
    problems: list[str] = []

    named = list(models)
    if not allow_several and len(named) > 1:
        kept, dropped = named[:1], named[1:]
        logger.warning(
            "several models were named; a run without --dev speaks with %s, not %s",
            kept[0],
            ", ".join(dropped),
        )
        problems.append(
            f"{', '.join(dropped)} were named for a run that speaks with one model; {kept[0]} is what it speaks with"
        )
        named = kept

    held: list[SpeechInstance] = []
    for name in named or [None]:
        word = name or ""
        stated_engine, asked_for = _family_and_model(word)
        family = next((item for item in known if item.engine == stated_engine), None)
        if family is not None:
            # A word whose first or last part is a family here asks that family; stating a family and no
            # model in it leaves the family's own default to answer.
            pass
        elif "/" in word or "@" in word:
            # A name stating an engine no family file here answers is a wrong word rather than an
            # empty run: saying so stops the start-up instead of holding a model that never speaks.
            raise ValueError(f"{stated_engine} names an engine this app does not answer, so {name} names no model")
        else:
            family, asked_for = known[0], word or None
        try:
            if make is not None:
                instance = make(asked_for)
            else:
                instance = family.make(asked_for, cache_dir=cache_dir)
        except FamilyNotInstalled as exc:
            held.append(UnloadedInstance(family.engine, asked_for, NOT_INSTALLED, str(exc)))
            problems.append(f"{family.engine} is not installed here, so {name} speaks nothing")
            continue
        except Exception as exc:
            logger.warning("TTS model %s could not be loaded, so it speaks nothing: %s", name, exc)
            held.append(UnloadedInstance(family.engine, asked_for, FAILED, str(exc)))
            problems.append(f"{name} could not be loaded, so it speaks nothing: {exc}")
            continue
        if instance.state == NOT_INSTALLED:
            problems.append(f"{instance.key} is not installed here")
        held.append(instance)

    return Speech(held, cache_dir), problems
