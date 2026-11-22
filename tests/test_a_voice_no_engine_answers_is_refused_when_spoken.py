"""A voice that asks for an engine this app does not answer cannot be spoken, and the answer says so."""

import asyncio
import json
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient
from mcp.types import TextContent

from ziomek.config import Settings
from ziomek.tts.voice import VoiceStateCache


def client_for_a_ready_model():
    """A page-ready app whose model is already up, so a voice name is the only thing left to get wrong."""
    from ziomek import server

    app = server.create_app(Settings(no_gamepad=True, no_stt=True, audio_backend="noop"))
    ready_model = MagicMock()
    ready_model.ready = True
    # A real cache over a make-believe model, so a voice name is read by the code that reads it.
    return (
        TestClient(app),
        patch("ziomek.server._tts_model", ready_model),
        patch("ziomek.server._settings", Settings()),
        patch("ziomek.server._voice_cache", VoiceStateCache(MagicMock())),
    )


BAD_VOICE = "cosette@elevenlabs"


def test_speaking_with_a_voice_no_engine_answers_is_answered_with_the_reason():
    """A page asking for a voice that cannot speak gets a stated refusal, not a crash."""
    client, model, settings, cache = client_for_a_ready_model()
    with model, settings, cache:
        answer = client.post("/api/tts/speak", json={"text": "hello", "voice": BAD_VOICE})
    assert answer.status_code == 400, "the refusal was not answered as a bad request"
    assert "elevenlabs" in answer.json()["error"], "the refusal did not name the engine it is about"


def test_generating_with_a_voice_no_engine_answers_is_answered_with_the_reason():
    """A request for the audio itself gets the same stated refusal."""
    client, model, settings, cache = client_for_a_ready_model()
    with model, settings, cache:
        answer = client.post("/api/tts/generate", json={"text": "hello", "voice": BAD_VOICE})
    assert answer.status_code == 400, "the refusal was not answered as a bad request"
    assert "elevenlabs" in answer.json()["error"], "the refusal did not name the engine it is about"


def test_playing_through_the_tools_with_a_voice_no_engine_answers_is_answered_with_the_reason():
    """An agent asking to play such a voice is told the reason instead of meeting a failure."""
    from ziomek.mcp import tools as mcp_tools_module

    ready_model = MagicMock()
    ready_model.ready = True
    with (
        patch("ziomek.server._tts_model", ready_model),
        patch("ziomek.server._settings", Settings()),
        patch("ziomek.server._voice_cache", VoiceStateCache(MagicMock())),
        patch("ziomek.server._audio_player", None),
    ):
        result = asyncio.run(mcp_tools_module._handle_play({"text": "hello", "voice": BAD_VOICE}))
    assert result.is_error is True, "a voice that cannot speak was answered as if it had spoken"
    answer = result.content[0]
    assert isinstance(answer, TextContent)
    assert "elevenlabs" in json.loads(answer.text)["error"], "the refusal did not name the engine it is about"
