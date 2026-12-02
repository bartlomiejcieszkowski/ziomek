"""ziomek TTS API endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ziomek.tts.engines import SpeechInstance, voice_words

router = APIRouter(prefix="/api/tts", tags=["TTS"])


def cannot_speak(exc: ValueError) -> JSONResponse:
    """A voice that asks for something this app cannot speak, answered with the reason it was read.

    Every entrance that speaks answers this way, so a page told about a voice it cannot have reads the
    same words a tool reads.
    """
    return JSONResponse(status_code=400, content={"error": str(exc)})


def _languages_spoken(instance: SpeechInstance) -> list[str]:
    """The languages the family of one model says that model speaks."""
    from ziomek.tts.engines import family_named

    family = family_named(instance.engine)
    return family.languages(instance.model_name) if family is not None else []


@router.get(
    "/status",
    summary="Get TTS status",
    description="Check which models this run holds, and what each of them can do.",
)
async def tts_status() -> dict:
    """Get TTS server status, one answer per model this run holds."""
    from ziomek.server import _speech

    held = _speech.instances if _speech is not None else []
    entries = [
        {
            "engine": instance.engine,
            "model": instance.model_name,
            "key": instance.key,
            # The state word is what tells a reader what to do: `loading` asks for a moment, while
            # `not_installed` or `failed` says asking again will not help.
            "state": instance.state,
            "ready": instance.ready,
            "detail": instance.detail,
            "sample_rate": instance.sample_rate,
            "languages": _languages_spoken(instance),
        }
        for instance in held
    ]
    return {
        "ready": bool(_speech and _speech.ready),
        "instances": entries,
        "voices": _speech.voices() if _speech is not None else [],
    }


def what_can_be_spoken() -> dict:
    """What can be spoken here: every name, the one a voice written on its own reaches, and per model.

    The pages and the tools read this one answer, so a caller finding a model unavailable reads the same
    words a page does, and nothing outside a family or a run holds a voice word.
    """
    from ziomek.server import _speech

    if _speech is None:
        # No run was built here, so nothing can be spoken yet. The names the engines here answer for
        # their default model are still stated, since that is what a command prints before any weights
        # are read; which of them a voice written on its own would reach is left unstated, because no
        # model has been chosen to speak it.
        #
        # The app's own cache directory is asked about when there is an app behind this, since that is
        # the one place a page and a command can disagree about where weights live. With no settings
        # there is no configured directory, and what some default location happens to hold is not
        # offered: it could name voices the app was never pointed at.
        from ziomek.server import _settings

        return {
            "voices": voice_words(cache_dir=_settings.cache_dir if _settings else None),
            "default": "",
            "instances": [],
        }
    return {
        "voices": _speech.voices(),
        "default": _speech.default,
        "instances": [
            {
                "engine": instance.engine,
                "model": instance.model_name,
                "state": instance.state,
                "ready": instance.ready,
                "detail": instance.detail,
                # The voice words alone, since the model that speaks them is stated by the entry they
                # are under; the flat list above is where a caller writes a name from.
                "voices": [voice.name for voice in instance.voices()],
            }
            for instance in _speech.instances
        ],
    }


@router.get(
    "/voices",
    summary="List the voices this run can speak with",
    description="Every voice name this run answers, the one a voice written on its own reaches, and which model speaks what.",
)
async def list_voices() -> dict:
    """List what can be spoken with the models this run holds."""
    return what_can_be_spoken()


@router.post(
    "/generate",
    response_model=None,
    summary="Generate WAV from text",
    description="Synthesize text to WAV audio using PocketTTS. Returns base64-encoded audio.",
)
async def tts_generate(request: Request) -> dict | JSONResponse:
    """Generate WAV audio from text."""
    from ziomek.server import _settings, _speech

    # A model whose weights are not there yet is asked for here, since a page that asks to be heard
    # is not the thing that decides when the run reads them.
    if _speech is not None and not _speech.ready:
        _speech.bring_up(model_path=_settings.model_path if _settings else None)
    if _speech is None or not _speech.ready:
        return JSONResponse(status_code=503, content={"error": "TTS model not loaded"})
    body = await request.json()
    text = body.get("text", "")
    voice = body.get("voice", "default")
    from ziomek.tts.generate import generate_wav

    try:
        # Which model speaks this voice is settled once, here, so everything after asks that model
        # with its own name and hands it that model's own voice states.
        model, voice_name = _speech.find(voice)
        audio_b64, duration, sample_rate = generate_wav(model, _speech.cache_of(model), text, voice_name)
    except ValueError as exc:
        return cannot_speak(exc)
    return {
        "audio_b64": audio_b64,
        "duration": duration,
        "sample_rate": sample_rate,
        "channels": 1,
        "bit_depth": 16,
        "voice": voice,
    }


@router.post(
    "/speak",
    response_model=None,
    summary="Generate and play audio",
    description="Synthesize text to speech and start playback immediately.",
)
async def tts_speak(request: Request) -> dict | JSONResponse:
    """Generate and play audio."""
    from ziomek.server import _audio_player, _settings, _speech

    if _speech is not None and not _speech.ready:
        _speech.bring_up(model_path=_settings.model_path if _settings else None)
    if _speech is None or not _speech.ready:
        return JSONResponse(status_code=503, content={"error": "TTS not ready"})
    body = await request.json()
    text = body.get("text", "")
    voice = body.get("voice", "default")
    from ziomek.tts.generate import generate_wav

    try:
        # The model is chosen before anything is spoken, so a voice naming a model this run does not
        # hold is refused here rather than spoken with a different model quietly.
        model, voice_name = _speech.find(voice)
        audio_b64, duration, sample_rate = generate_wav(model, _speech.cache_of(model), text, voice_name)
    except ValueError as exc:
        return cannot_speak(exc)
    import base64

    wav_bytes = base64.b64decode(audio_b64)
    if _audio_player is not None:  # type: ignore[arg-type]
        _audio_player.play(wav_bytes, sample_rate)
    return {
        "status": "playing",
        "duration": duration,
        "sample_rate": sample_rate,
        "channels": 1,
        "bit_depth": 16,
        "voice": voice,
    }
