"""ziomek TTS API endpoints."""

from __future__ import annotations

from typing import Optional

from fastapi import APIRouter, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field

from ziomek.tts.voices import DEFAULT_VOICE, VOICES

router = APIRouter(prefix="/api/tts", tags=["TTS"])


def _cannot_speak(exc: ValueError) -> JSONResponse:
    """A voice that asks for something this app cannot speak, answered with the reason it was read."""
    return JSONResponse(status_code=400, content={"error": str(exc)})


@router.get(
    "/status",
    summary="Get TTS status",
    description="Check if the TTS model is loaded and available.",
)
async def tts_status() -> dict:
    """Get TTS server status."""
    from ziomek.server import _tts_model

    ready = _tts_model is not None and _tts_model.ready  # type: ignore[arg-type]
    return {"ready": ready, "voices": list(VOICES)}


@router.get(
    "/voices",
    summary="List available voices",
    description="Return the full list of available PocketTTS voices and the default.",
)
async def list_voices() -> dict:
    """List available voices."""
    return {"voices": list(VOICES), "default": DEFAULT_VOICE}


@router.post(
    "/generate",
    summary="Generate WAV from text",
    description="Synthesize text to WAV audio using PocketTTS. Returns base64-encoded audio.",
)
async def tts_generate(request: Request) -> dict:
    """Generate WAV audio from text."""
    from ziomek.server import _settings, _tts_model, _voice_cache

    if _tts_model is None or not _tts_model.ready:
        _tts_model.load(  # type: ignore[arg-type]
            tts_model=_settings.tts_model if _settings else None,
            model_path=_settings.model_path if _settings else None,
        )
    if _tts_model is None or not _tts_model.ready:
        return JSONResponse(status_code=503, content={"error": "TTS model not loaded"})
    body = await request.json()
    text = body.get("text", "")
    voice = body.get("voice", "default")
    from ziomek.tts.generate import generate_wav

    try:
        audio_b64, duration, sample_rate = generate_wav(_tts_model, _voice_cache, text, voice)
    except ValueError as exc:
        return _cannot_speak(exc)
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
    summary="Generate and play audio",
    description="Synthesize text to speech and start playback immediately.",
)
async def tts_speak(request: Request) -> dict:
    """Generate and play audio."""
    from ziomek.server import _audio_player, _settings, _tts_model, _voice_cache

    if _tts_model is None or not _tts_model.ready:
        _tts_model.load(  # type: ignore[arg-type]
            tts_model=_settings.tts_model if _settings else None,
            model_path=_settings.model_path if _settings else None,
        )
    if _tts_model is None or not _tts_model.ready:
        return JSONResponse(status_code=503, content={"error": "TTS not ready"})
    body = await request.json()
    text = body.get("text", "")
    voice = body.get("voice", "default")
    from ziomek.tts.generate import generate_wav

    try:
        audio_b64, duration, sample_rate = generate_wav(_tts_model, _voice_cache, text, voice)
    except ValueError as exc:
        return _cannot_speak(exc)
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
