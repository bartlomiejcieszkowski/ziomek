"""ziomek MCP resources tests — MCP SDK 2.x API."""

from __future__ import annotations

import asyncio
import json
from unittest.mock import MagicMock, patch

import pytest
from mcp.server import Server
from mcp.types import ReadResourceRequestParams, TextResourceContents

from ziomek.mcp import resources as mcp_resources_module


class TestMcpListResources:
    """Test the list_resources MCP endpoint."""

    def test_a_client_is_shown_the_lists_it_can_read_from_the_app(self):
        """The things a client is shown as available, read as a client is shown them."""
        uris = [r.uri for r in mcp_resources_module.RESOURCES]
        assert "voices://" in uris
        assert "models://" in uris
        assert "expressions://" in uris
        assert "config://" in uris

    def test_resources_have_correct_fields(self):
        """Each resource has uri, name, and description."""
        for resource in mcp_resources_module.RESOURCES:
            assert isinstance(resource.uri, str) and len(resource.uri) > 0
            assert isinstance(resource.name, str) and len(resource.name) > 0
            assert isinstance(resource.description, str) and len(resource.description) > 0


class TestMcpReadResources:
    """Test the read_resource MCP endpoint."""

    def test_read_voices_resource(self):
        """voices:// returns list of voices."""
        result = asyncio.run(mcp_resources_module._on_read_resource(None, ReadResourceRequestParams(uri="voices://")))
        assert len(result.contents) == 1
        content = result.contents[0]
        assert isinstance(content, TextResourceContents)
        assert content.uri == "voices://"
        data = json.loads(content.text)
        assert "voices" in data
        assert "default" in data
        assert "cosette" in data["voices"]

    def test_read_models_resource(self):
        """models:// returns list of models."""
        result = asyncio.run(mcp_resources_module._on_read_resource(None, ReadResourceRequestParams(uri="models://")))
        assert len(result.contents) == 1
        content = result.contents[0]
        assert isinstance(content, TextResourceContents)
        assert content.uri == "models://"
        data = json.loads(content.text)
        assert "models" in data
        assert "default" in data
        assert "tiny" in data["models"]

    def test_read_expressions_resource(self):
        """expressions:// returns list of expressions."""
        result = asyncio.run(
            mcp_resources_module._on_read_resource(None, ReadResourceRequestParams(uri="expressions://"))
        )
        assert len(result.contents) == 1
        content = result.contents[0]
        assert isinstance(content, TextResourceContents)
        assert content.uri == "expressions://"
        data = json.loads(content.text)
        assert "expressions" in data
        assert len(data["expressions"]) > 0

    def test_read_config_resource(self):
        """config:// returns server config."""
        with patch("ziomek.server._settings", None):
            result = asyncio.run(
                mcp_resources_module._on_read_resource(None, ReadResourceRequestParams(uri="config://"))
            )
            assert len(result.contents) == 1
            content = result.contents[0]
            assert isinstance(content, TextResourceContents)
            assert content.uri == "config://"
            data = json.loads(content.text)
            assert "error" in data

    def test_read_config_resource_with_settings(self):
        """config:// returns config when settings exist."""
        from ziomek.config import Settings
        from ziomek.mcp import set_expose_full_config

        # A mock answers any name, so this has to use the real settings object: a field the
        # settings object does not have is caught here instead of on a running server.
        settings = Settings(
            host="localhost",
            port=5003,
            voice="cosette",
            cache_dir="/tmp/cache",
            stt_engine="faster_whisper",
            stt_model="tiny.en",
            stt_model_dir="/tmp/models",
        )

        set_expose_full_config(True)

        with patch("ziomek.server._settings", settings):
            result = asyncio.run(
                mcp_resources_module._on_read_resource(None, ReadResourceRequestParams(uri="config://"))
            )
            assert len(result.contents) == 1
            content = result.contents[0]
            assert isinstance(content, TextResourceContents)
            assert content.uri == "config://"
            data = json.loads(content.text)
            assert data["host"] == "localhost"
            assert data["port"] == 5003
            assert data["voice"] == "cosette"
            assert data["stt_engine"] == "faster_whisper"
            assert data["stt_model"] == "tiny.en"
            # The level a process runs at is not a settings field, so the config does not name it.
            assert "log_level" not in data


def test_a_client_reading_voices_while_a_run_is_held_is_told_which_model_speaks_each_name():
    """A client asking what can be spoken reads the same answer a page does, model by model."""
    from ziomek.tts.engines import Voice
    from ziomek.tts.speech import Speech

    class _Held:
        def __init__(self, model: str) -> None:
            self.engine = "pocket_tts"
            self.model_name: str | None = model
            self.state = "ready"
            self.detail = ""
            self.sample_rate = 24000
            self.key = f"{self.engine}/{model}"
            self.ready = True

        def voices(self) -> list[Voice]:
            return [Voice(name="cosette", engine=self.engine, model=self.model_name)]

        def voice_state(self, voice: str) -> dict:
            return {}

        def speak(self, state, text: str) -> None:
            return None

        def load(self, model: str | None = None, model_path: str | None = None) -> None:
            raise RuntimeError("no weights were read here")

    held = [_Held("english_2m_refl_2026-10"), _Held("english_18m_2026-10")]
    with patch("ziomek.server._speech", Speech(held)):
        result = asyncio.run(
            mcp_resources_module._on_read_resource(None, ReadResourceRequestParams(uri="voices://"))
        )
    data = json.loads(result.contents[0].text)
    assert data["voices"] == [
        "cosette@pocket_tts/english_2m_refl_2026-10",
        "cosette@pocket_tts/english_18m_2026-10",
    ], "a client was given names without the model that speaks them"
    assert [entry["model"] for entry in data["instances"]] == [
        "english_2m_refl_2026-10",
        "english_18m_2026-10",
    ], "a model the run holds was not stated to the client"
