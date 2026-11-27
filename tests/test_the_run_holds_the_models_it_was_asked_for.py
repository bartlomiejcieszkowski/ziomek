"""A run holds the models it was asked for, as one answer about what can be spoken with."""

import logging
from unittest.mock import patch

import pytest

from ziomek.tts.engines import FAILED, LOADING, NOT_INSTALLED, READY, FamilyNotInstalled
from ziomek.tts.speech import build_speech


def an_instance(engine="pocket_tts", model=None):
    """A model a run could hold, as an answer rather than as weights."""

    class Instance:
        def __init__(self):
            self.engine = engine
            self.model_name = model
            self.key = engine if model is None else f"{engine}/{model}"
            self.state = READY
            self.detail = ""
            self.sample_rate = 24000

        @property
        def ready(self):
            return self.state == READY

        def load(self, model=None, model_path=None):
            self.model_name = model or self.model_name
            self.state = READY

        def voices(self):
            return []

        def voice_state(self, voice):
            return {}

        def speak(self, state, text):
            return None

    return Instance()


def test_a_model_named_makes_an_instance_the_run_holds():
    """A run asked for one model holds that one instance, keyed by its engine and model."""
    instances = [an_instance(model="english_2m_refl_2026-10")]

    def load_by(name):
        return instances.pop(0)

    speech, problems = build_speech(["english_2m_refl_2026-10"], allow_several=True, make=load_by)

    assert [instance.key for instance in speech.instances] == ["pocket_tts/english_2m_refl_2026-10"]
    assert problems == []


def test_nothing_named_holds_the_model_each_engine_chooses():
    """A run told no model still speaks, with the model each engine would have loaded anyway."""
    speech, problems = build_speech([], allow_several=True, make=lambda name: an_instance())

    assert [instance.key for instance in speech.instances] == ["pocket_tts"]
    assert problems == []


def test_a_model_the_run_could_not_be_given_is_still_answered_with_what_went_wrong():
    """An instance that cannot be spoken with is not hidden: the run says which it is and why."""

    def cannot_load(name):
        raise OSError("weights are not on this machine")

    speech, problems = build_speech(["english_24l_2026-10"], allow_several=True, make=cannot_load)

    held = speech.instances[0]
    assert held.key == "pocket_tts/english_24l_2026-10"
    assert held.state == FAILED
    assert "weights are not on this machine" in held.detail
    assert speech.ready_instances == []
    assert problems != [], "a model that could not be loaded left no word for the page to show"


def test_several_models_held_in_one_run_without_the_dev_flag_keep_the_first_and_say_so(caplog):
    """A production run is not asked to hold several models, and what it speaks with is reported."""
    caplog.set_level(logging.WARNING)
    instances = [an_instance(model="english"), an_instance(model="english_18m_2026-10")]

    def load_by(name):
        return instances.pop(0)

    speech, problems = build_speech(["english", "english_18m_2026-10"], allow_several=False, make=load_by)

    assert [instance.key for instance in speech.instances] == ["pocket_tts/english"]
    reported = " ".join(record.message for record in caplog.records if record.levelno >= logging.WARNING)
    assert "english_18m_2026-10" in reported, "the model the run dropped was not reported"


def test_a_family_this_environment_cannot_speak_with_is_answered_rather_than_guessed():
    """A model whose install is missing is not tried again for each say."""

    def not_here(name):
        raise FamilyNotInstalled("pocket_tts is not installed here")

    speech, problems = build_speech(["pocket_tts/english"], allow_several=True, make=not_here)

    assert speech.instances[0].state == NOT_INSTALLED
    assert speech.ready_instances == []


def test_a_voice_of_a_model_the_run_holds_can_be_spoken_with():
    """A run knows which of its models speaks a given voice name."""
    instances = [an_instance(model="english"), an_instance(model="english_18m_2026-10")]

    def load_by(name):
        return instances.pop(0)

    speech, _ = build_speech(["english", "english_18m_2026-10"], allow_several=True, make=load_by)

    assert speech.speaks("cosette@pocket_tts/english_18m_2026-10") is True
    assert speech.speaks("cosette@pocket_tts/kokoro_big") is False
    assert speech.speaks("cosette@elevenlabs") is False


def test_the_cache_the_run_was_given_reaches_the_family_asked_for_a_model():
    """A family asked for a model hears the cache the run was given.

    An ONNX family speaks from files held on disk, and those are looked for under the cache — a family
    that never hears it says the files were not found even when they were placed where the run was told.
    """
    asked_to: list[tuple[str | None, str | None]] = []

    class _Family:
        engine = "kokoro_onnx"

        def installed(self):
            return True

        def make(self, model, cache_dir=None):
            asked_to.append((model, cache_dir))
            return an_instance()

    with patch("ziomek.tts.speech.families", return_value=[_Family()]):
        build_speech(["kokoro_onnx/kokoro-v1.0"], allow_several=True, cache_dir="C:/cache/here")

    assert asked_to == [("kokoro-v1.0", "C:/cache/here")], (
        "the family was asked for a model without the cache the run was given, so it cannot find its files"
    )


def test_a_run_asked_for_models_of_two_families_holds_one_instance_each():
    """A run told for a model of each family holds both, each keyed by the family it was asked of."""
    from ziomek.config import Settings

    def not_here(name):
        raise FamilyNotInstalled(f"{name} is not installed here")

    asked = Settings(tts_model=["kokoro_onnx", "pocket_tts/english_2m_refl_2026-10"]).tts_model
    speech, _ = build_speech(asked, allow_several=True, make=not_here)

    assert [instance.key for instance in speech.instances] == [
        "kokoro_onnx",
        "pocket_tts/english_2m_refl_2026-10",
    ], "both families were asked for, and one of them was sent to the wrong family"


def test_a_model_naming_an_engine_no_family_answers_is_refused_rather_than_worked_around():
    """A model word that states an engine nothing here answers is a wrong word, not an empty run."""
    with pytest.raises(ValueError, match="elevenlabs"):
        build_speech(["elevenlabs/voice_1"], allow_several=True, make=lambda name: an_instance())


def test_a_say_that_arrives_before_the_models_are_up_is_not_the_thing_that_starts_them(caplog):
    """Loading happens while the app comes up, so a voice that could not be had is reported there."""
    caplog.set_level(logging.WARNING)

    def cannot_load(name):
        raise OSError("no weights")

    speech, problems = build_speech(["english"], allow_several=True, make=cannot_load)

    assert speech.ready is False
    assert speech.instances[0].state != LOADING


def a_model_coming_up(engine="pocket_tts", model=None, error=None):
    """A model a run holds whose weights are not there yet, and which says what stops it coming up."""

    class Coming:
        def __init__(self):
            self.engine = engine
            self.model_name = model
            self.key = engine if model is None else f"{engine}/{model}"
            self.state = LOADING
            self.detail = ""
            self.sample_rate = 0

        @property
        def ready(self):
            return self.state == READY

        def load(self, model=None, model_path=None):
            if error is not None:
                raise OSError(error)
            self.model_name = model or self.model_name
            self.state = READY

        def voices(self):
            return []

        def voice_state(self, voice):
            return {}

        def speak(self, state, text):
            return None

    return Coming()


def test_the_models_a_run_holds_are_brought_up_when_the_run_is_asked_to():
    """Holding a model and having its weights are two things: the run is asked to bring them up."""
    from ziomek.tts.speech import Speech

    first = a_model_coming_up(model="english_2m_refl_2026-10")
    second = a_model_coming_up(model="english_18m_2026-10")

    problems = Speech([first, second]).bring_up()

    assert problems == []
    assert [(item.state, item.model_name) for item in (first, second)] == [
        (READY, "english_2m_refl_2026-10"),
        (READY, "english_18m_2026-10"),
    ]


def test_a_model_that_cannot_come_up_is_stated_as_failed_rather_than_stopping_the_run(caplog):
    """A model whose weights are not there leaves the others answering, with its own reason stated."""
    from ziomek.tts.speech import Speech

    caplog.set_level(logging.WARNING)
    first = a_model_coming_up(model="english_2m_refl_2026-10")
    broken = a_model_coming_up(model="english_24l_2026-10", error="no weights")

    problems = Speech([first, broken]).bring_up()

    assert first.state == READY
    assert broken.state == FAILED
    assert "english_24l_2026-10" in problems[0]
    assert "no weights" in problems[0]
    assert any("could not be loaded" in record.message for record in caplog.records)


def test_a_model_written_as_it_is_printed_reaches_the_family_it_was_printed_with():
    """A name copied from the printed model list carries its family at the end, and that family answers.

    The lists print `model@family`, while a name asked of a family is written `family/model`. A word
    taken from the printed list is the same model, so it must reach the same family rather than the
    first one here.
    """
    asked_for: list[str | None] = []

    class _Family:
        engine = "kokoro_onnx"

        def installed(self):
            return True

        def make(self, model, cache_dir=None):
            asked_for.append(model)
            return an_instance(engine="kokoro_onnx", model=model)

    with patch("ziomek.tts.speech.families", return_value=[_Family()]):
        speech, _ = build_speech(["kokoro-v1.0@kokoro_onnx"], allow_several=True)

    assert asked_for == ["kokoro-v1.0"], (
        f"the ONNX family was asked for {asked_for}, so a printed name reached some other family"
    )
    assert speech.instances[0].key == "kokoro_onnx/kokoro-v1.0"


def test_a_model_written_as_it_is_printed_with_no_family_here_says_so():
    """A printed name whose family is not here is a wrong word, not a model for the first family here."""
    with pytest.raises(ValueError, match="nope names an engine this app does not answer"):
        build_speech(["something@nope"], allow_several=True)
