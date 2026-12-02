from typing import Any

import pytest
from fastapi.testclient import TestClient

from ziomek.server import create_app
from ziomek.tts.engines import Voice

# Each test builds a whole app, and the app brings a listener up while it starts, which costs seconds per
# test (measured here: 60 s over 13 tests, almost all of it setup and teardown). A simple run skips them.
pytestmark = pytest.mark.long


@pytest.fixture
def client():
    from ziomek.config import Settings

    settings = Settings(no_gamepad=True)
    app = create_app(settings)
    return TestClient(app)


def test_tts_status(client):
    """Verify /api/tts/status returns ready field."""
    resp = client.get("/api/tts/status")
    assert resp.status_code == 200
    data = resp.json()
    assert "ready" in data


def test_list_voices(client):
    """Verify /api/tts/voices returns voice list."""
    resp = client.get("/api/tts/voices")
    assert resp.status_code == 200
    data = resp.json()
    assert "voices" in data
    assert "default" in data
    # The name a voice written on its own reaches is answered by the model the run holds, so which
    # name it is comes from that model, and what can be checked here is that the answer is one of
    # the names this run answers.
    assert data["default"] in data["voices"], "a default was stated that this run does not answer"


def an_answer_for_one_model(
    engine: str = "pocket_tts",
    model: str | None = None,
    state: str = "ready",
    detail: str = "",
    sample_rate: int = 24000,
):
    """One model a run holds, as the status route should see it."""

    class Held:
        def __init__(self):
            self.engine = engine
            self.model_name = model
            self.state = state
            self.detail = detail
            self.sample_rate = sample_rate

        @property
        def key(self) -> str:
            return self.engine if self.model_name is None else f"{self.engine}/{self.model_name}"

        @property
        def ready(self) -> bool:
            return self.state == "ready"

        def voices(self) -> list[Voice]:
            return [Voice(name="cosette", engine=self.engine, model=self.model_name)]

        def voice_state(self, voice: str) -> Any:
            raise RuntimeError("no weights were read here")

        def speak(self, state: Any, text: str) -> Any:
            raise RuntimeError("no weights were read here")

        def load(self, model: str | None = None, model_path: str | None = None) -> None:
            raise RuntimeError("no weights were read here")

    return Held()


def test_the_status_answer_states_every_model_the_run_holds(client, monkeypatch):
    """A run that holds several models says so per model, rather than answering once for all of them."""
    from ziomek.tts.speech import Speech

    held = [
        an_answer_for_one_model(model="english_2m_refl_2026-10"),
        an_answer_for_one_model(model="english_18m_2026-10"),
    ]
    monkeypatch.setattr("ziomek.server._speech", Speech(held))

    data = client.get("/api/tts/status").json()

    assert data["ready"] is True
    assert [(entry["engine"], entry["model"], entry["state"]) for entry in data["instances"]] == [
        ("pocket_tts", "english_2m_refl_2026-10", "ready"),
        ("pocket_tts", "english_18m_2026-10", "ready"),
    ]
    assert all(entry["ready"] is True for entry in data["instances"])
    assert data["instances"][0]["languages"] == ["english"]
    assert data["instances"][0]["sample_rate"] == 24000
    assert data["instances"][0]["detail"] == ""


def test_a_model_still_coming_up_says_it_is_loading_rather_than_absent(client, monkeypatch):
    """A model that will be there in a moment is not reported as one that cannot be had."""
    from ziomek.tts.speech import Speech

    monkeypatch.setattr("ziomek.server._speech", Speech([an_answer_for_one_model(state="loading")]))

    entry = client.get("/api/tts/status").json()["instances"][0]

    assert entry["state"] == "loading"
    assert entry["ready"] is False


def test_an_engine_that_is_not_installed_says_that_rather_than_merely_being_absent(client, monkeypatch):
    """The word and the reason a model cannot be had are what a page shows and a tool reads back."""
    from ziomek.tts.speech import Speech, UnloadedInstance

    not_here = UnloadedInstance("kokoro", None, "not_installed", "kokoro is not installed here")
    monkeypatch.setattr("ziomek.server._speech", Speech([not_here]))

    data = client.get("/api/tts/status").json()

    assert data["ready"] is False
    assert data["instances"][0]["state"] == "not_installed"
    assert "kokoro" in data["instances"][0]["detail"]


def test_generate_loads_model_and_returns_200(client):
    """Verify /api/tts/generate loads model lazily and returns audio."""
    resp = client.post("/api/tts/generate", json={"text": "test"})
    assert resp.status_code == 200
    data = resp.json()
    assert "audio_b64" in data
    assert "duration" in data
    assert "sample_rate" in data
