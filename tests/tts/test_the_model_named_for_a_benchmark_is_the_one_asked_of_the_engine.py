"""A benchmark told which model to measure measures that model, not whatever loads by default."""

from unittest.mock import patch

from ziomek.tts.accuracy import main as accuracy_main


class _AskedModel:
    """A speech model which never reads weights, so the ask that would read them can be read back."""

    def __init__(self) -> None:
        self.engine = "pocket_tts"
        self.model_name: str | None = None
        self.state = "loading"
        self.detail = ""
        self.key = "pocket_tts/english_2m_2026-10"
        self.sample_rate = 24000
        self.asked_loads: list[dict] = []

    @property
    def ready(self) -> bool:
        return self.state == "ready"

    def voices(self) -> list:
        return []

    def voice_state(self, voice: str):
        raise RuntimeError("no weights were read here")

    def speak(self, state, text: str):
        raise RuntimeError("no weights were read here")

    def load(self, model: str | None = None, model_path: str | None = None) -> None:
        self.asked_loads.append({"model": model, "model_path": model_path})


def test_the_model_named_for_a_benchmark_is_the_one_asked_of_the_engine(tmp_path):
    """The word naming a model reaches the ask that brings it up."""
    held = _AskedModel()

    def built(models, allow_several, make=None, cache_dir=None):
        held.model_name = models[0]
        held.key = f"pocket_tts/{models[0]}"
        return _HeldRun(held), []

    with (
        patch("ziomek.tts.accuracy.build_speech", side_effect=built),
        patch("ziomek.stt.STTEngine", side_effect=RuntimeError("no listener here")),
    ):
        rows = accuracy_main(
            voices=["cosette"],
            tts_models="english_2m_2026-10",
            output=str(tmp_path / "asked.csv"),
        )

    assert held.asked_loads, "a benchmark was told a model and never asked to bring it up"
    assert held.asked_loads[0]["model"] == "english_2m_2026-10", "a benchmark was told a model and asked for another"
    assert len(rows) == 1, "a model which spoke nothing should be stated once, for the voice it was told"
    assert rows[0]["tts_model"] == "pocket_tts/english_2m_2026-10"
    assert rows[0]["spoke"] is False


class _HeldRun:
    """One model which never came up, and the voice states asked of it."""

    def __init__(self, instance: _AskedModel) -> None:
        self.instances = [instance]

    @property
    def ready(self) -> bool:
        return False

    @property
    def cache_dir(self) -> str:
        return ""

    def bring_up(self, model_path: str | None = None) -> list[str]:
        try:
            self.instances[0].load(model=self.instances[0].model_name, model_path=model_path)
        except Exception as exc:
            self.instances[0].state = "failed"
            self.instances[0].detail = str(exc)
            return [f"{self.instances[0].key} could not be loaded"]
        return []

    def cache_of(self, instance):
        return object()

    def voices(self) -> list[str]:
        return []
