"""A speed run brings each family up once, then speaks its lines."""

import numpy as np

import ziomek.benchmark.speed as speed


class Family:
    engine = "fake_tts"

    def __init__(self, voices):
        self._voices = voices

    def installed(self):
        return True

    def voices(self):
        return self._voices

    def models(self):
        return ["fake-model"]

    def languages(self, model):
        return ["english"]

    def make(self, model, cache_dir=None):
        return self


class Instance(Family):
    key = "fake_tts/fake-model"
    model_name = "fake-model"
    state = "loaded"
    detail = ""
    sample_rate = 24000

    def __init__(self, voices, fail_with=None):
        super().__init__(voices)
        self.loaded = 0
        self.spoken: list[str] = []
        self._fail_with = fail_with

    @property
    def ready(self):
        return True

    def load(self, model=None, model_path=None):
        self.loaded += 1

    def voice_state(self, voice):
        return object()

    def speak(self, state, text):
        if self._fail_with:
            raise self._fail_with
        self.spoken.append(text)
        return np.ones(24000, dtype=np.float32)


def test_a_speed_run_bring_up_once_and_speaks_each_line_per_voice(monkeypatch):
    fake = Instance(["cosette"], fail_with=None)
    monkeypatch.setattr(speed, "family_named", lambda word: fake if word == "fake_tts" else None)

    result = speed.measure_speed(
        models=["fake_tts/fake-model"], voices=["cosette"], categories=["simple"], iterations=2
    )

    assert fake.loaded == 1
    assert [row["voice"] for row in result["rows"]] == ["cosette", "cosette"]
    assert len(result["bring_up"]) == 1


def test_a_family_asked_for_by_its_own_word_is_the_one_brought_up(monkeypatch):
    """A name with no engine word goes to the family it names, not to the first one here."""
    asked = Instance(["af_heart"])
    asked.engine = "other_tts"
    first_here = Instance(["cosette"])
    monkeypatch.setattr(speed, "installed_families", lambda: [first_here, asked])

    result = speed.measure_speed(models=["other_tts"], voices=["af_heart"], categories=["simple"], iterations=1)

    assert [row["voice"] for row in result["rows"]] == ["af_heart"]
    assert asked.loaded == 1
    assert first_here.loaded == 0


def test_a_bare_model_name_reaches_the_family_that_lists_it(monkeypatch):
    """A name with no engine word still goes to a family which says it holds that model."""

    class Listing(Instance):
        engine = "second_tts"
        key = "second_tts/only_here_model"

        def models(self):
            return ["only_here_model"]

    listing = Listing(["cosette"])
    first_here = Instance(["cosette"])
    monkeypatch.setattr(speed, "installed_families", lambda: [first_here, listing])

    result = speed.measure_speed(models=["only_here_model"], voices=["cosette"], categories=["simple"], iterations=1)

    assert [row["tts_model"] for row in result["rows"]][0].startswith("second_tts")
    assert listing.loaded == 1


def test_a_voice_no_family_holds_is_named_as_not_measured(monkeypatch):
    fake = Instance(["cosette"])
    monkeypatch.setattr(speed, "family_named", lambda word: fake if word == "fake_tts" else None)

    result = speed.measure_speed(
        models=["fake_tts/fake-model"],
        voices=["nobody_has_this"],
        categories=["simple"],
        iterations=1,
    )

    assert result["rows"] == []
    assert result["not_measured"] == [
        {
            "tts_model": "fake_tts/fake-model",
            "voice": "nobody_has_this",
            "state": "failed",
            "detail": "no such voice name in fake_tts",
        }
    ]


def test_a_voice_the_family_reports_as_a_record_is_still_spoken(monkeypatch):
    """A family answers voices() with records, while a run is asked for a voice by name."""
    from ziomek.tts.engines import Voice

    holding = Instance([Voice(name="cosette", engine="fake_tts", model="fake-model")])
    monkeypatch.setattr(speed, "family_named", lambda word: holding if word == "fake_tts" else None)

    result = speed.measure_speed(
        models=["fake_tts/fake-model"], voices=["cosette"], categories=["simple"], iterations=1
    )

    assert [row["voice"] for row in result["rows"]] == ["cosette"]
    assert result["not_measured"] == []
