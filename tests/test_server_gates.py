"""Tests for the gamepad gate and for opening the served page on successful startup."""

import asyncio
from unittest.mock import patch

import pytest
from fastapi.testclient import TestClient

from ziomek.config import Settings
from ziomek.server import create_app

# Most of these start a whole app to reach a gate or an opener, and that costs seconds each (measured: 37 s
# over 14 tests, nearly all of it setup and teardown). A simple run skips them: `-m "not long"`.
pytestmark = pytest.mark.long


@pytest.fixture
def client():
    settings = Settings(no_gamepad=True)
    app = create_app(settings)
    return TestClient(app)


class TestGamepadGate:
    """--no-gamepad gates gamepad polling; it is the only thing that flag controls now."""

    def test_gamepad_thread_not_started_when_no_gamepad(self):
        settings = Settings(no_gamepad=True)
        with patch("ziomek.server._start_gamepad_thread") as start:
            create_app(settings)
            start.assert_not_called()

    def test_gamepad_thread_started_by_default(self):
        settings = Settings(no_gamepad=True.__class__(False))  # no_gamepad=False
        with patch("ziomek.server._start_gamepad_thread") as start:
            create_app(settings)
            start.assert_called_once()


class TestBrowserOpeningOnStartup:
    """The page opens when the run was told to open it, and only after the server has started."""

    def test_no_page_is_opened_when_the_run_was_not_told_to(self):
        settings = Settings(no_gamepad=True)
        app = create_app(settings)
        with patch("webbrowser.open") as opened:
            with TestClient(app):  # entering the context fires startup handlers
                pass
            opened.assert_not_called()

    def test_the_page_is_opened_when_the_settings_asked_for_it(self):
        settings = Settings(no_gamepad=True, open_browser=True)
        app = create_app(settings)
        with patch("webbrowser.open") as opened:
            with TestClient(app):
                pass
            opened.assert_called_once_with("http://localhost:5004/roster")

    def test_the_run_passes_no_willing_for_a_page_when_nothing_was_stated(self):
        """Nothing stated on the command line leaves the decision to the config file."""
        from ziomek.server import run_server

        with (
            patch("ziomek.server.Settings.compose", return_value=Settings(no_gamepad=True)) as composed,
            patch("ziomek.server.create_app"),
            patch("ziomek.server.uvicorn.run"),
            patch("ziomek.server.setup_logging"),
        ):
            run_server(no_gamepad=True)

        assert composed.call_args.kwargs["open_browser"] is None

    def test_the_run_passes_a_willing_for_a_page_when_it_was_asked_for(self):
        from ziomek.server import run_server

        with (
            patch("ziomek.server.Settings.compose", return_value=Settings(no_gamepad=True)) as composed,
            patch("ziomek.server.create_app"),
            patch("ziomek.server.uvicorn.run"),
            patch("ziomek.server.setup_logging"),
        ):
            run_server(no_gamepad=True, open_browser=True)

        assert composed.call_args.kwargs["open_browser"] is True


class TestSttGate:
    """STT is gated by settings.no_stt, not by other flags."""

    def test_stt_not_started_when_disabled(self):
        from ziomek.config import Settings
        from ziomek.server import create_app

        settings = Settings(no_gamepad=True, no_stt=True)
        with (
            patch("ziomek.server.stt_installed", return_value=True),
            patch("ziomek.server.STTEngine") as engine,
        ):
            app = create_app(settings)

        assert app is not None
        engine.assert_not_called()

    def test_stt_started_when_enabled(self):
        from ziomek.config import Settings
        from ziomek.server import create_app

        settings = Settings(no_gamepad=True)
        with (
            patch("ziomek.server.stt_installed", return_value=True),
            patch("ziomek.server.STTEngine") as engine,
        ):
            create_app(settings)

        engine.assert_called_once()

    def test_run_server_passes_no_stt_to_settings(self):
        from ziomek.config import Settings
        from ziomek.server import run_server

        with (
            patch("ziomek.server.Settings.compose", return_value=Settings()) as compose,
            patch("ziomek.server.create_app"),
            patch("ziomek.server.uvicorn.run"),
            patch("ziomek.server.setup_logging"),
        ):
            run_server(no_stt=True)

        assert compose.call_args.kwargs["no_stt"] is True
        assert "open_browser" in compose.call_args.kwargs, "the run was told nothing about the page"


class TestEventLoopRegistration:
    """The app hands its event loop to the STT engine so worker-thread callbacks can run."""

    def test_loop_is_registered_on_startup(self):
        settings = Settings(no_gamepad=True)
        captured = {}

        with (
            patch("ziomek.server.STTEngine") as engine_cls,
            patch("ziomek.server.stt_installed", return_value=True),
        ):
            app = create_app(settings)
            engine = engine_cls.return_value

            def fake_set_event_loop(loop):
                captured["loop"] = loop

            engine.set_event_loop = fake_set_event_loop

            # Entering the TestClient context runs the startup handler.
            with TestClient(app):
                assert captured.get("loop") is not None
                assert isinstance(captured["loop"], asyncio.AbstractEventLoop)

    def test_nothing_registered_when_the_engine_was_not_created(self):
        settings = Settings(no_gamepad=True, no_stt=True)
        with patch("ziomek.server.STTEngine") as engine_cls:
            app = create_app(settings)
            engine_cls.assert_not_called()
            with TestClient(app):
                pass
