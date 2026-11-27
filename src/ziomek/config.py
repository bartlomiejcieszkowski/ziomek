"""ziomek settings — with config file loading."""

from pathlib import Path
from typing import Any

from pydantic import BaseModel, Field, field_validator, model_validator

from ziomek.tts.engines import model_name_known_here


def named_tts_models(named: "str | list[str] | None") -> list[str]:
    """The models a run was told, read out of whatever shape the command line or the file gave them."""
    if named is None:
        return []
    chunks = [named] if isinstance(named, str) else list(named)
    parts = [part for chunk in chunks for part in chunk.split(",")]
    return [part.strip() for part in parts if part.strip()]


class Settings(BaseModel):
    """Application settings with optional config file loading."""

    port: int = 5004
    # The engine's model file, stated as a path. A model can be asked for by name instead, in
    # tts_model; one run states one of the two, never both.
    model_path: str | None = None
    # The models the engines are asked for by name, e.g. a smaller English one. Several can be named,
    # which is how a run can hold more than one model at once. `ziomek --list-tts-models` prints the
    # names an engine answers; leaving this unset lets each engine choose, as it did before any name
    # existed here.
    tts_model: list[str] = Field(default_factory=list)
    voice: str = "default"
    cache_dir: str | None = None
    audio_backend: str = "sounddevice"
    audio_device: str | int | None = None
    host: str = "localhost"
    no_gamepad: bool = False
    # A page is opened in the local browser only when a run asks for it, because a page a run opens on
    # its own cannot be closed by the run that opened it.
    open_browser: bool = False
    no_stt: bool = False
    stt_engine: str = "faster_whisper"
    stt_model: str = "tiny.en"
    stt_model_dir: str | None = None
    mcp_port: int = 5004
    no_mcp: bool = False
    mcp_transport: str = "http"
    # Regular skins are looked up here, relative to the directory the server runs in. The
    # default skin is read from the package resources and is found first, so it keeps a name
    # it claims.
    skins_dir: str = "skins"
    # A pool entry is a name, a voice and the skin that draws its face.
    roster_pool: list[tuple[str, str, str]] = []
    roster_words: list[str] = []
    roster_quiet_for: int = 3000
    roster_check_interval: float = 1.0
    roster_transcript_default: str = "open"
    # The skin used for a participant when its entry names none. A name that is not
    # registered draws no face, so this reads only through the registry, never as a path.
    roster_avatar: str = "single-frame"
    # The beat the run passes at, so a period named for a face ends without anyone asking.
    # A machine moved once a second shows a frame late by up to a second, so this is finer.
    state_machine_run_interval: float = 0.05

    @field_validator("tts_model", mode="before")
    def models_as_the_engines_know_them(cls, value):
        """Several models can be named in one word, which is how a command line reads, and each reads
        as the engine it names knows it; an engine this app does not answer is refused."""
        return [model_name_known_here(part) for part in named_tts_models(value)]

    @model_validator(mode="after")
    def one_model_answered(self):
        """A model named and a file named are two answers to the same question."""
        if self.tts_model and self.model_path:
            raise ValueError("tts_model names a model and model_path names a file; state one, not both")
        return self

    @field_validator("roster_transcript_default", mode="before")
    def normalize_panel_default(cls, value):
        return value if value in ("open", "closed") else "closed"

    @field_validator("roster_pool", mode="before")
    def normalize_pool_entries(cls, value):
        """A part left out of an entry is read as empty, so the default skin still applies."""
        if not value:
            return value
        normalized = []
        for entry in value:
            parts = list(entry)
            normalized.append(tuple((parts + ["", "", ""])[:3]))
        return normalized

    @classmethod
    def load(cls, config_path: str | Path | None = None) -> "Settings":
        """Load Settings from a YAML config file.

        Precedence: explicit path > ziomek_config.yaml > ziomek_server_config.yaml
        in cwd or ~/.ziomek/.
        """
        if config_path:
            result = cls._load_file(Path(config_path))
            if result is not None:
                return result
            return cls()

        # Try new name, then old name for backward compatibility
        for name in ["ziomek_config.yaml", "ziomek_server_config.yaml"]:
            for base in [Path.cwd(), Path.home() / ".ziomek"]:
                path = base / name
                result = cls._load_file(path)
                if result is not None:
                    return result
        return cls()

    @classmethod
    def _load_file(cls, path: Path) -> "Settings | None":
        path = path.resolve()
        allowed = {Path.cwd().resolve(), Path.home().resolve()}
        if not any(path.is_relative_to(a) or path == a for a in allowed):
            return None
        if not path.is_file():
            return None
        try:
            import yaml
        except ImportError:
            return None
        try:
            with open(path) as f:
                data = yaml.safe_load(f) or {}
        except OSError:
            return None
        known = {k: v for k, v in data.items() if k in cls.model_fields}
        return cls(**known)

    @classmethod
    def compose(
        cls,
        file_path: str | Path | None = None,
        env_backend: str | None = None,
        env_device: str | int | None = None,
        env_host: str | None = None,
        cli_backend: str | None = None,
        cli_device: str | int | None = None,
        cli_host: str | None = None,
        *,
        port: int | None = None,
        model_path: str | None = None,
        tts_model: str | list[str] | None = None,
        voice: str | None = None,
        cache_dir: str | None = None,
        host: str | None = None,
        open_browser: bool | None = None,
        no_gamepad: bool | None = None,
        no_stt: bool | None = None,
        stt_engine: str | None = None,
        stt_model: str | None = None,
        stt_model_dir: str | None = None,
        mcp_port: int | None = None,
        no_mcp: bool | None = None,
        mcp_transport: str | None = None,
    ) -> "Settings":
        """Compose Settings from config sources with precedence: CLI > env > file > defaults."""
        file_settings = cls.load(file_path) if file_path is not None else cls.load()
        env_backend_val = env_backend or file_settings.audio_backend
        env_device_val = env_device if env_device is not None else file_settings.audio_device
        env_host_val = env_host if env_host is not None else file_settings.host
        cli_backend_val = cli_backend or env_backend_val
        cli_device_val = cli_device if cli_device is not None else env_device_val
        cli_host_val = host if host is not None else (cli_host if cli_host is not None else env_host_val)
        open_browser_val = open_browser if open_browser is not None else file_settings.open_browser
        no_gamepad_val = no_gamepad if no_gamepad is not None else file_settings.no_gamepad
        no_stt_val = no_stt if no_stt is not None else file_settings.no_stt
        stt_engine_val = stt_engine or file_settings.stt_engine
        stt_model_val = stt_model or file_settings.stt_model
        stt_model_dir_val = stt_model_dir or file_settings.stt_model_dir
        mcp_port_val = mcp_port if mcp_port is not None else file_settings.mcp_port
        no_mcp_val = no_mcp if no_mcp is not None else file_settings.no_mcp
        mcp_transport_val = mcp_transport or file_settings.mcp_transport
        return cls(
            audio_backend=cli_backend_val,
            audio_device=cli_device_val,
            host=cli_host_val,
            port=port if port is not None else file_settings.port,
            model_path=model_path or file_settings.model_path,
            tts_model=named_tts_models(tts_model) or file_settings.tts_model,
            voice=voice or file_settings.voice,
            cache_dir=cache_dir or file_settings.cache_dir,
            open_browser=open_browser_val,
            no_gamepad=no_gamepad_val,
            no_stt=no_stt_val,
            stt_engine=stt_engine_val,
            stt_model=stt_model_val,
            stt_model_dir=stt_model_dir_val,
            mcp_port=mcp_port_val,
            no_mcp=no_mcp_val,
            mcp_transport=mcp_transport_val,
        )

    @classmethod
    def scaffold_config(cls, path: str | Path | None = None) -> Path:
        """Create a default YAML config file at the given path (default: ziomek_config.yaml)."""
        if path is None:
            path = "ziomek_config.yaml"
        content = """# ziomek configuration
# Generate with: ziomek --scaffold-config

# Server settings
# port: 5004
# model_path:
# The models the engines are asked for by name (a smaller English one, for instance), several at
# once separated by commas. `ziomek --list-tts-models` prints the names an engine answers.
# tts_model:
# The voice a participant starts with while nothing else states one and no one else wears it; a name
# here which the run cannot speak is left out. `ziomek --list-voices` prints what can be spoken.
# voice: default
# cache_dir:
# host: localhost

# Audio playback backend (sounddevice, raw_stream, raw_stream_overlap, pygame, pyaudio, playsound, noop)
# audio_backend: sounddevice

# Audio device (None/default = system default, or int index, or device name string)
# audio_device:

# Client settings
# Open the served page in the browser once the server has started (--browser on the command line)
# open_browser: false
# Do not poll gamepad buttons
# no_gamepad: false

# STT (Speech-to-Text) settings
# Do not start the STT engine
# no_stt: false
# stt_engine: faster_whisper
# stt_model: tiny.en
# stt_model_dir:

# MCP (Model Context Protocol) settings
# The tools are served unless this is set
# no_mcp: false
# mcp_transport: http  # http | stdio

# Skins
# skins_dir: skins           # directory under the current directory holding skin folders and .morda archives

# Roster (call mode) settings
# roster_pool: []            # names, voices and skins, e.g. [John, alice, single-frame]
# roster_words: []           # words used as the second part of a name
# roster_quiet_for: 3000     # seconds of quiet before a participant is dropped
# roster_check_interval: 1.0  # seconds between the quiet checks on the event loop
# roster_transcript_default: open # whether the transcript panel is open when the page loads (open | closed)
# roster_avatar: single-frame # skin for a participant when its entry names none; an unregistered name draws no face
# state_machine_run_interval: 0.05  # seconds between the runs that spend time on the machines held
"""
        p = Path(path).resolve()
        p.parent.mkdir(parents=True, exist_ok=True)
        p.write_text(content)
        return p
