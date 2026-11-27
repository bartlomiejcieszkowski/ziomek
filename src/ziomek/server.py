"""ziomek HTTP server — FastAPI application (unified TTS + avatar + STT)."""

import asyncio
import logging
import sys
import threading
import time
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Optional

import uvicorn
from fastapi import FastAPI, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse, Response

from ziomek import __version__, event_loop
from ziomek.api import avatar_ws
from ziomek.api.avatar_ws import router as avatar_ws_router
from ziomek.api.roster_ws import router as roster_ws_router
from ziomek.api.stt_ws import router as stt_ws_router
from ziomek.avatar.skins import build_registry
from ziomek.avatar.state_machine import AvatarInput, AvatarStateMachine
from ziomek.browser import open_view_page, print_page_urls
from ziomek.config import Settings
from ziomek.dev_mode import set_dev_mode
from ziomek.gamepad import GamepadManager, handle_gamepad_input
from ziomek.logging import RequestIDMiddleware, get_log_buffer, setup_logging
from ziomek.roster import build_roster, get_roster, quiet_check
from ziomek.scheduler import keep_moving, register
from ziomek.stt import STTEngine, STTState, stt_installed
from ziomek.tts.playback import AudioPlayer
from ziomek.tts.speech import Speech, build_speech

_logger = logging.getLogger(__name__)

# Import version at module level
_version = __version__

# The icon the pages link to. A browser asks for an icon on its own when it renders an HTML
# page, so the pages point at a path this server can serve instead of the one nothing answers.
_icon_path = Path(__file__).parent / "resources" / "favicon.svg"

# Global state (initialized at startup)
_startup_time: float = time.time()
_speech: Optional[Speech] = None
_audio_player: Optional[AudioPlayer] = None
_state_machine: Optional[AvatarStateMachine] = None
_stt_engine: Optional[STTEngine] = None
_gamepad_manager: Optional[GamepadManager] = None
_gamepad_thread: Optional[threading.Thread] = None


def get_uptime() -> float:
    """Return seconds since server startup."""
    return time.time() - _startup_time


def _start_gamepad_thread() -> None:
    """Start background gamepad polling thread."""
    global _gamepad_manager, _gamepad_thread

    gm = GamepadManager()
    gm.start()
    _gamepad_manager = gm

    def poll_loop() -> None:
        while True:
            try:
                state = _gamepad_manager.poll()  # pyright: ignore[reportPossiblyUnboundVariable]
                if state.connected:
                    buttons = [{"pressed": bool(b), "value": 0.0} for b in state.buttons]
                    inp = AvatarInput(
                        buttons=buttons,
                        axes=state.axes,
                        connected=state.connected,
                        streaming=False,
                        chatFocused=False,
                        errorState=False,
                    )
                    handle_gamepad_input(inp)
            except Exception:
                _logger.exception("gamepad poll loop: unexpected error")
            time.sleep(0.01)  # 100Hz

    _gamepad_thread = threading.Thread(target=poll_loop, daemon=True)
    _gamepad_thread.start()


def _stop_gamepad_thread() -> None:
    """Stop the gamepad polling thread."""
    global _gamepad_manager, _gamepad_thread
    if _gamepad_thread:
        _gamepad_thread.join(timeout=2)
        _gamepad_thread = None
    if _gamepad_manager:
        _gamepad_manager.stop()
        _gamepad_manager = None


_settings: Settings | None = None


def create_app(
    settings: Settings | None = None,
    dev_mode: bool = False,
    verbose: bool = False,
    mcp_config_exposed: bool = False,
) -> FastAPI:
    global _speech, _audio_player, _state_machine, _settings
    if settings is None:
        settings = Settings()
    _settings = settings
    # One flag decides which parts answer only in dev mode: the debug paths and the page that states
    # values. It is set here so an app built without dev mode does not answer from a previous one.
    set_dev_mode(dev_mode)

    # The page is opened when the run was told to open it (`open_browser`), and only once the server
    # actually starts — printing the addresses is not opening them.
    @asynccontextmanager
    async def lifespan(app: FastAPI):
        # Callbacks fired from worker threads (RealtimeSTT's process, the gamepad
        # polling thread) need the loop this app runs on to be scheduled on it.
        event_loop.set_event_loop(asyncio.get_running_loop())
        if _stt_engine is not None:
            _stt_engine.set_event_loop(asyncio.get_running_loop())
        print_page_urls(settings)
        if settings.open_browser:
            open_view_page(settings)
        # Participants are dropped when they stay quiet, so this runs on the loop.
        asyncio.create_task(quiet_check(build_roster(settings, _speech), settings.roster_check_interval))
        # A period named for a face ends when its time is spent, so the run that spends it runs here.
        asyncio.create_task(keep_moving(settings.state_machine_run_interval))
        yield

    app = FastAPI(
        title="ziomek",
        version=_version,
        description="Humanize AI — TTS speech synthesis, avatar state machine, gamepad, and STT.",
        docs_url="/docs",
        redoc_url="/redoc",
        lifespan=lifespan,
    )
    # Add CORS middleware for VS Code webviews
    app.add_middleware(
        CORSMiddleware,
        allow_origin_regex=r"http://localhost:\d+",
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )
    # Add request ID tracing middleware
    app.add_middleware(RequestIDMiddleware)
    # The models this run speaks with, one per name config states. None of them is read from disk
    # here: the weights are read while the app comes up, in `run_server`, so a page asking about the
    # run can be answered about a model whose weights are still coming up. More than one model is
    # held only in dev mode; a run without it speaks with the first name and says so in the log.
    _speech, _ = build_speech(models=settings.tts_model, allow_several=dev_mode, cache_dir=settings.cache_dir)
    _audio_player = AudioPlayer(backend_name=settings.audio_backend)
    # Initialize avatar components
    _state_machine = AvatarStateMachine()
    # The state machine pushes expression changes to the view page through the
    # WebSocket route instead of being polled by it.
    _state_machine.on_change = avatar_ws.notify_change
    # The app holds this machine, so the app puts it in the run that spends time for machines.
    register(_state_machine)
    # The skins a page can draw come from the definitions found for this app, not from a copy of
    # the names kept in the code.
    build_registry(settings)
    # Initialize STT engine only when it is enabled and the optional 'stt' extra is installed
    if not settings.no_stt and stt_installed():
        global _stt_engine
        from ziomek.api.stt_ws import _stt_callback

        _stt_engine = STTEngine(
            engine_name=settings.stt_engine,
            model_name=settings.stt_model,
            model_dir=settings.stt_model_dir,
            on_transcription=_stt_callback,
            verbose=verbose,
        )
        _stt_engine.start()
        _logger.info(
            "STT engine started: %s model=%s",
            settings.stt_engine,
            settings.stt_model,
        )
    # Start gamepad polling unless it is disabled
    if not settings.no_gamepad:
        _start_gamepad_thread()
        _logger.info("Gamepad polling thread started")

    # Include routers
    from ziomek.api import avatar, debug, health, roster_view, stt, tts

    app.include_router(tts.router)
    app.include_router(stt.router)
    app.include_router(avatar.router)
    app.include_router(roster_view.router)
    app.include_router(health.router)
    app.include_router(stt_ws_router)
    app.include_router(avatar_ws_router)
    # The signal path that tells a page which part changed, next to the path for the single view.
    app.include_router(roster_ws_router)

    # The icon a page shows in its tab, served for the path the pages link to.
    @app.get("/favicon.svg")
    async def get_icon() -> Response:
        if not _icon_path.exists():
            return JSONResponse(status_code=404, content={"error": "the icon is not present"})
        return Response(content=_icon_path.read_text(encoding="utf-8"), media_type="image/svg+xml")

    # Debug endpoints (only in dev mode)
    if dev_mode:
        app.include_router(debug.router)

        # Debug page HTML
        @app.get("/debug")
        async def debug_page() -> HTMLResponse:
            html_path = Path(__file__).parent / "resources" / "debug.html"
            return HTMLResponse(content=html_path.read_text(encoding="utf-8"))

    # What the tools are reached through is stated by settings, not by a flag passed here.
    if settings.no_mcp:
        _logger.info("MCP server not started (turned off)")
    elif settings.mcp_transport == "stdio":
        import threading

        def _start_mcp() -> None:
            from ziomek.mcp import start_mcp_server

            start_mcp_server(mcp_config_exposed, dev_mode)

        mcp_thread = threading.Thread(target=_start_mcp, daemon=True)
        mcp_thread.start()
        _logger.info("MCP server started (stdio transport)")
    else:
        from ziomek.mcp.http import register_mcp_http_routes

        register_mcp_http_routes(app, mcp_config_exposed, dev_mode)
        _logger.info("MCP server started (http transport)")

    return app


def run_server(
    port: int | None = None,
    model_path: str | None = None,
    tts_model: str | None = None,
    voice: str = "default",
    cache_dir: str | None = None,
    audio_backend: str | None = None,
    audio_device: str | int | None = None,
    host: str | None = None,
    log_level: str = "INFO",
    no_gamepad: bool = False,
    open_browser: bool | None = None,
    no_stt: bool = False,
    stt_engine: str | None = None,
    stt_model: str | None = None,
    stt_model_dir: str | None = None,
    dev_mode: bool = False,
    verbose: bool = False,
    no_mcp: bool | None = None,
    mcp_transport: str | None = None,
    mcp_port: int | None = None,
    mcp_config_exposed: bool = False,
):
    """Run the unified ziomek server.

    Serves TTS, avatar state machine, gamepad polling, WebSocket relay,
    and STT transcription in a single process.

    Args:
        port: Server port (default: 5004).
        model_path: Path to TTS model file.
        tts_model: Model the TTS engine is asked for by name (see --list-tts-models).
        voice: Voice identifier (default: "default").
        cache_dir: Directory for TTS cache.
        audio_backend: Audio playback backend.
        audio_device: Audio device index, name, or "default".
        host: Host to bind (default: localhost).
        log_level: Logging level.
        no_gamepad: Do not poll gamepad buttons.
        open_browser: Open the served page once the server has started; nothing stated leaves it to the
            config file, and both answer closed.
        no_stt: Do not start the STT engine.
        stt_engine: STT engine name (faster_whisper).
        stt_model: STT model name.
        stt_model_dir: STT model download directory.
        dev_mode: Enable debug endpoints and debug page.
        verbose: Enable DEBUG logging.
        no_mcp: Do not serve the tools; the config decides when nothing is stated.
        mcp_transport: Transport to use for the tools; the config decides when nothing is stated.
        mcp_config_exposed: Expose full config via MCP (default: read-only).
    """
    # Determine effective log level
    effective_level = log_level
    if verbose:
        effective_level = "DEBUG"

    settings = Settings.compose(
        cli_backend=audio_backend,
        cli_device=audio_device,
        cli_host=host,
        port=port,
        model_path=model_path,
        tts_model=tts_model,
        voice=voice,
        cache_dir=cache_dir,
        open_browser=open_browser,
        no_gamepad=no_gamepad,
        no_stt=no_stt,
        stt_engine=stt_engine,
        stt_model=stt_model,
        stt_model_dir=stt_model_dir,
        mcp_port=mcp_port,
        no_mcp=no_mcp,
        mcp_transport=mcp_transport,
    )
    setup_logging(level=effective_level, enable_buffer=dev_mode)
    app = create_app(
        settings,
        dev_mode=dev_mode,
        verbose=verbose,
        mcp_config_exposed=mcp_config_exposed,
    )
    effective_port = port if port is not None else settings.port
    print(
        f"ziomek server listening on http://{settings.host}:{effective_port}",
        file=sys.stderr,
    )
    if dev_mode:
        print(f"  Debug mode enabled: http://{settings.host}:{effective_port}/debug", file=sys.stderr)
    if verbose:
        print("  Verbose mode enabled: DEBUG logging", file=sys.stderr)
    if settings.no_mcp:
        print("  MCP server is not serving tools (turned off)", file=sys.stderr)
    elif settings.mcp_transport == "stdio":
        print("  MCP server enabled (stdio transport)", file=sys.stderr)
        if mcp_config_exposed:
            print("  MCP config exposed: full config (default: read-only)", file=sys.stderr)
    elif settings.mcp_transport == "http":
        _mcp_port = settings.mcp_port or effective_port
        if _mcp_port == effective_port:
            print(
                f"  MCP server enabled (http transport, integrated on main port {effective_port}/mcp)", file=sys.stderr
            )
            if mcp_config_exposed:
                print("  MCP config exposed: full config (default: read-only)", file=sys.stderr)
        else:
            print(f"  MCP server enabled (http transport, separate port {_mcp_port})", file=sys.stderr)
            if mcp_config_exposed:
                print("  MCP config exposed: full config (default: read-only)", file=sys.stderr)
            import threading

            def _start_mcp_http() -> None:
                from ziomek.mcp.http import start_mcp_http_server

                start_mcp_http_server(host=settings.host, port=_mcp_port, dev_mode=dev_mode)

            mcp_thread = threading.Thread(target=_start_mcp_http, daemon=True)
            mcp_thread.start()

    # A say is not the first thing to wait for a model: the weights are read here, while nothing can
    # yet be answered, so a request that arrives is met by a voice that can already speak. A model
    # that cannot be had is stated once and leaves every other model answering.
    if _speech is not None:
        _speech.bring_up(model_path=settings.model_path)

    # The app runs on its own port whatever the tools are reached through.
    uvicorn.run(app, host=settings.host, port=effective_port)


def shutdown_server() -> None:
    """Clean up server resources (gamepad thread, STT engine)."""
    global _stt_engine
    _stop_gamepad_thread()
    if _stt_engine:
        _stt_engine.stop()
        _stt_engine = None
