"""ziomek MCP tools — say, play, transcribe, listening, avatar, status."""

from __future__ import annotations

import asyncio
import base64
import json
import logging
from typing import Any

from mcp.server.context import ServerRequestContext
from mcp.types import (
    CallToolRequestParams,
    CallToolResult,
    ListToolsResult,
    TextContent,
    Tool,
)

from ziomek import messages
from ziomek.avatar.skins import get_registry
from ziomek.roster import DuplicateNameError, Roster, get_roster

from .listening import ListeningSession

logger = logging.getLogger(__name__)

# Global listening session singleton
_listening_session: ListeningSession | None = None

# The participants taking part in one call.


def _text_payload(data: dict) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=json.dumps(data))])


def _error(text: str) -> CallToolResult:
    return CallToolResult(content=[TextContent(type="text", text=json.dumps({"error": text}))], is_error=True)


def _participant_view(participant) -> dict:
    """The fields a participant is read by.

    Both tools answer through this, so a single participant cannot be stated differently from
    the list it belongs to.
    """
    return {
        "name": participant.name,
        "state": participant.state,
        "voice": participant.voice,
        "skin": participant.skin,
        "persona": participant.persona,
    }


def _get_listening_session() -> ListeningSession:
    """Get or create the global listening session singleton."""
    global _listening_session
    if _listening_session is None:
        _listening_session = ListeningSession()
    return _listening_session


# ── Tool definitions ─────────────────────────────────────────────────────────

TOOLS = [
    Tool(
        name="say",
        description="Say text as a participant. The text is written to the record for that participant unless record is set to false.",
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Participant to say for."},
                "text": {"type": "string", "description": "Text to say."},
                "record": {"type": "boolean", "description": "Write the text to the record (default: true)."},
            },
            "required": ["name", "text"],
        },
    ),
    Tool(
        name="write",
        description="Record text for a participant without producing audio.",
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Participant who wrote the text."},
                "text": {"type": "string", "description": "Text to record."},
            },
            "required": ["name", "text"],
        },
    ),
    Tool(
        name="play",
        description="Play text with a voice without taking part in a call. Nothing is written to the record.",
        input_schema={
            "type": "object",
            "properties": {
                "text": {"type": "string", "description": "Text to play."},
                "voice": {"type": "string", "description": "Voice to use (default voice when not given)."},
            },
            "required": ["text"],
        },
    ),
    Tool(
        name="transcribe",
        description="Transcribe audio (base64 WAV) to text. One-shot transcription: send audio, get back text.",
        input_schema={
            "type": "object",
            "properties": {
                "audio_b64": {"type": "string", "description": "Base64-encoded WAV audio."},
                "sample_rate": {"type": "integer", "description": "Sample rate (default: 16000)."},
            },
            "required": ["audio_b64"],
        },
    ),
    Tool(
        name="start_listening",
        description="Start continuous listening from the microphone (hands-free mode). The server will capture audio from the default microphone and transcribe in real-time. Call get_transcription() every ~2 seconds to retrieve new results. Call stop_listening() when done.",
        input_schema={
            "type": "object",
            "properties": {
                "engine": {"type": "string", "description": "STT engine (default: faster_whisper)."},
                "model": {"type": "string", "description": "STT model (default: tiny.en)."},
            },
        },
    ),
    Tool(
        name="get_transcription",
        description="Get the latest transcription result from continuous listening. Call this every ~2 seconds after start_listening() to get new results. Returns the latest text and whether it is a final transcription.",
        input_schema={"type": "object", "properties": {}},
    ),
    Tool(
        name="stop_listening",
        description="Stop continuous listening mode. Shuts down the microphone recording thread.",
        input_schema={"type": "object", "properties": {}},
    ),
    Tool(
        name="set_expression",
        description="Set the avatar expression.",
        input_schema={
            "type": "object",
            "properties": {
                "expression": {"type": "string", "description": "Expression name (e.g. happy, sad, neutral)."},
                "duration_ms": {
                    "type": ["number", "null"],
                    "description": (
                        "How long to hold the expression, in ms. Nothing stated or null means it stays "
                        "until something else changes it."
                    ),
                },
                "name": {
                    "type": "string",
                    "description": "Participant this expression is for. Without it, the global avatar is used.",
                },
            },
            "required": ["expression"],
        },
    ),
    Tool(
        name="get_expression",
        description="Get the current avatar expression and state.",
        input_schema={
            "type": "object",
            "properties": {
                "name": {
                    "type": "string",
                    "description": "Participant to read. Without it, the global avatar is used.",
                },
            },
        },
    ),
    Tool(
        name="join",
        description="Take part in the current call. Name and voice are optional, taken from the configured pool when not given.",
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Name for this participant."},
                "voice": {"type": "string", "description": "Voice to use for this participant."},
                # Nothing reads a persona yet, so this does not say what it does with it.
                "persona": {"type": "string", "description": "Text recorded for this participant."},
                "skin": {
                    "type": "string",
                    "description": "Skin to draw this participant with. A name the server did not build is refused.",
                },
                "call_id": {"type": "string", "description": "Reserved, not used yet."},
            },
            "required": [],
        },
    ),
    Tool(
        name="read_messages",
        description=(
            "Read the messages this participant has not been answered with. Being answered does not record "
            "them as read; that is said separately."
        ),
        input_schema={
            "type": "object",
            "properties": {"name": {"type": "string", "description": "Name for this participant."}},
            "required": ["name"],
        },
    ),
    Tool(
        name="hold",
        description="Go quiet for a while, so the inactivity timer does not drop the participant.",
        input_schema={"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    ),
    Tool(
        name="resume",
        description="Count inactivity again for a participant that is held.",
        input_schema={"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    ),
    Tool(
        name="leave",
        description="Leave the current call and release the name and voice.",
        input_schema={"type": "object", "properties": {"name": {"type": "string"}}, "required": ["name"]},
    ),
    Tool(
        name="status",
        description="Get server status including TTS readiness, STT state, uptime, and audio backend. Returns comprehensive server health information.",
        input_schema={"type": "object", "properties": {}},
    ),
    Tool(
        name="read_participants",
        description="Read the participants taking part in the current call, in the order they joined.",
        input_schema={"type": "object", "properties": {}},
    ),
    Tool(
        name="read_participant",
        description="Read one participant by name, answered with the same fields as the list.",
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Participant to read."},
            },
            "required": ["name"],
        },
    ),
    Tool(
        name="mark_as_read",
        description=(
            "Say which messages a participant read. The entries given are the ones a caller was answered "
            "with; what is said here changes what the next reading answers for that participant."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "name": {"type": "string", "description": "Name for this participant."},
                "entries": {
                    "type": "array",
                    "description": "The entries a caller says it read.",
                    "items": {"type": "object"},
                },
            },
            "required": ["name", "entries"],
        },
    ),
    Tool(
        name="read_available_skins",
        description="Read the skin names the server built, from the package resources before the skins directory.",
        input_schema={"type": "object", "properties": {}},
    ),
]

# Debug tools answer only while the server runs with --dev, so they are kept apart from the tools a
# client is always shown.
DEBUG_TOOLS = [
    Tool(
        name="debug_get_render_state",
        description="The values a page reported for itself, as the last report it sent.",
        input_schema={"type": "object", "properties": {}},
    ),
]


async def _handle_write(arguments: dict) -> CallToolResult:
    """Record text for a participant without producing audio."""
    roster = get_roster()
    name = arguments.get("name")
    participant = _find_participant(roster, name)
    if participant is None:
        return _unknown_name(name)

    text = arguments.get("text", "")
    participant.add_text(text, author="agent")
    return _text_payload({"name": participant.name, "action": "text", "text": text})


async def _handle_say(arguments: dict) -> CallToolResult:
    """Say text as a participant, and write it down unless asked not to."""
    roster = get_roster()
    name = arguments.get("name")
    participant = _find_participant(roster, name)
    if participant is None:
        return _unknown_name(name)

    text = arguments.get("text", "")
    if arguments.get("record", True):
        participant.add_text(text, author="agent")
    return await _handle_play({"text": text, "voice": participant.voice})


async def _handle_play(arguments: dict) -> CallToolResult:
    """Play text with a voice without taking part in a call."""
    from ziomek.server import _audio_player, _settings, _speech

    # A model whose weights are not there yet is asked for here, as at the other entrances, so the
    # first thing said through a tool is not the thing that starts the reading.
    if _speech is not None and not _speech.ready:
        _speech.bring_up(model_path=_settings.model_path if _settings else None)
    if _speech is None or not _speech.ready:
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"error": "TTS model not loaded"}))],
            is_error=True,
        )

    from ziomek.tts.generate import generate_wav

    text = arguments.get("text", "")
    # Play does not take part in a call, so no participant is looked up here.
    voice = arguments.get("voice") or "default"
    try:
        # The model this voice belongs to is settled before anything is spoken, which is also where a
        # voice asking for a model this run does not hold is refused.
        model, voice_name = _speech.find(voice)
        audio_b64, duration, sample_rate = generate_wav(model, _speech.cache_of(model), text, voice_name)
    except ValueError as exc:
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"error": str(exc)}))],
            is_error=True,
        )
    wav_bytes = base64.b64decode(audio_b64)

    if _audio_player is not None:
        _audio_player.play(wav_bytes, sample_rate)

    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(
                    {
                        "status": "playing",
                        "duration_s": round(duration, 3),
                        "voice": voice,
                    }
                ),
            )
        ],
    )


async def _handle_transcribe(arguments: dict) -> CallToolResult:
    from ziomek.server import _stt_engine

    if _stt_engine is None:
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"error": "STT engine not initialized"}))],
            is_error=True,
        )

    audio_b64 = arguments.get("audio_b64", "")
    sample_rate = arguments.get("sample_rate", 16000)

    try:
        audio_bytes = base64.b64decode(audio_b64)
    except Exception:
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"error": "Invalid base64 audio data"}))],
            is_error=True,
        )

    result = _stt_engine.transcribe_chunk(audio_bytes, sample_rate)
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(
                    {
                        "text": result.text,
                        "is_final": result.is_final,
                    }
                ),
            )
        ],
    )


async def _handle_start_listening(arguments: dict) -> CallToolResult:
    session = _get_listening_session()
    engine = arguments.get("engine", "faster_whisper")
    model = arguments.get("model", "tiny.en")
    success = session.start(engine_name=engine, model_name=model)

    if success:
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=json.dumps(
                        {
                            "status": "listening",
                            "message": "Continuous listening started",
                        }
                    ),
                )
            ],
        )
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(
                    {
                        "status": "error",
                        "message": "Failed to start listening (already active or engine error)",
                    }
                ),
            )
        ],
        is_error=True,
    )


async def _handle_get_transcription(arguments: dict | None = None) -> CallToolResult:
    session = _get_listening_session()
    return CallToolResult(
        content=[TextContent(type="text", text=json.dumps(session.get_result()))],
    )


async def _handle_stop_listening(arguments: dict | None = None) -> CallToolResult:
    session = _get_listening_session()
    success = session.stop()

    if success:
        return CallToolResult(
            content=[
                TextContent(
                    type="text",
                    text=json.dumps(
                        {
                            "status": "stopped",
                            "state": "idle",
                        }
                    ),
                )
            ],
        )
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(
                    {
                        "status": "error",
                        "message": "No active listening session",
                    }
                ),
            )
        ],
        is_error=True,
    )


async def _handle_set_expression(arguments: dict) -> CallToolResult:
    name = arguments.get("name")
    participant = _find_participant(get_roster(), name) if name else None
    if name and participant is None:
        return _unknown_name(name)

    machine = _pick_machine(participant)
    if machine is None:
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"error": "State machine not initialized"}))],
            is_error=True,
        )

    expression = arguments.get("expression", "")
    duration_ms = arguments.get("duration_ms")
    ok = machine.setExpression(expression, duration_ms)
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(
                    {
                        "ok": ok,
                        "expression": expression,
                        "name": participant.name if participant is not None else None,
                    }
                ),
            )
        ],
    )


async def _handle_get_expression(arguments: dict | None = None) -> CallToolResult:
    name = (arguments or {}).get("name")
    participant = _find_participant(get_roster(), name) if name else None
    if name and participant is None:
        return _unknown_name(name)

    machine = _pick_machine(participant)
    if machine is None:
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"error": "State machine not initialized"}))],
            is_error=True,
        )

    # A read answers what is showing; only the run spends a machine's time.
    state = machine.getCurrentState()
    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(
                    {
                        "expression": state.expressionName,
                        "cycleIndex": state.cycleIndex,
                        "message": state.message,
                        "messageExpiry": state.messageExpiry,
                        "name": participant.name if participant is not None else None,
                    }
                ),
            )
        ],
    )


async def _handle_join(arguments: dict) -> CallToolResult:
    from ziomek.api import avatar_ws

    roster = get_roster()
    skin = arguments.get("skin")
    # A face that was not built cannot be drawn, so it is refused here instead of showing as an
    # empty box on the page.
    if skin is not None:
        registry = get_registry()
        if registry is None or registry.get(skin) is None:
            return _error(f"Unknown skin: {skin}")
    try:
        participant = roster.join(arguments.get("name"), arguments.get("voice"), skin, arguments.get("persona"))
    except DuplicateNameError as exc:
        return CallToolResult(
            content=[TextContent(type="text", text=json.dumps({"error": str(exc)}))],
            is_error=True,
        )
    # The single view shows one participant, so the first one to join is shown.
    if avatar_ws._shown is None:
        avatar_ws.show(participant)
    return _text_payload({**_participant_view(participant), "call_id": arguments.get("call_id")})


async def _handle_hold(arguments: dict) -> CallToolResult:
    roster = get_roster()
    participant = _find_participant(roster, arguments.get("name"))
    if participant is None:
        return _unknown_name(arguments.get("name"))
    participant.hold()
    return _text_payload({"name": participant.name, "state": participant.state, "quiet_for": roster.quiet_for})


async def _handle_resume(arguments: dict) -> CallToolResult:
    roster = get_roster()
    participant = _find_participant(roster, arguments.get("name"))
    if participant is None:
        return _unknown_name(arguments.get("name"))
    participant.resume()
    return _text_payload({"name": participant.name, "state": participant.state, "quiet_for": roster.quiet_for})


async def _handle_leave(arguments: dict) -> CallToolResult:
    roster = get_roster()
    participant = _find_participant(roster, arguments.get("name"))
    if participant is None:
        return _unknown_name(arguments.get("name"))
    participant.leave()
    return _text_payload({"name": participant.name, "state": participant.state})


async def _handle_read_participants(arguments: dict) -> CallToolResult:
    """A call with no one in it is a normal answer here, not an error."""
    roster = get_roster()
    return _text_payload([_participant_view(participant) for participant in roster.participants])


async def _handle_read_participant(arguments: dict) -> CallToolResult:
    participant = _find_participant(get_roster(), arguments.get("name"))
    if participant is None:
        return _unknown_name(arguments.get("name"))
    return _text_payload(_participant_view(participant))


async def _handle_mark_as_read(arguments: dict | None = None) -> CallToolResult:
    name = (arguments or {}).get("name")
    roster = get_roster()
    participant = _find_participant(roster, name) if name else None
    if participant is None:
        return _unknown_name(name)
    entries = (arguments or {}).get("entries") or []
    participant.mark_as_read(entries)
    # What was read is stored as the entries a caller said it read, so this states them back.
    return _text_payload({"name": participant.name, "recorded": [entry.get("time") for entry in entries]})


async def _handle_read_available_skins(arguments: dict) -> CallToolResult:
    registry = get_registry()
    if registry is None:
        return _error("no skin registry was built")
    return _text_payload({"skins": registry.list()})


def _pick_machine(participant):
    """The machine the named participant wears, otherwise the global avatar."""
    from ziomek.server import _state_machine

    if participant is not None and getattr(participant, "state_machine", None) is not None:
        return participant.state_machine
    return _state_machine


def _unknown_name(name: str) -> CallToolResult:
    """A name that is not in the call, stated the same way by every tool that takes one."""
    return _error(f"Unknown participant: {name}")


def _find_participant(roster: Roster, name: str):
    return next((p for p in roster.participants if p.name == name), None)


async def _handle_read_messages(arguments: dict | None = None) -> CallToolResult:
    name = (arguments or {}).get("name")
    roster = get_roster()
    participant = _find_participant(roster, name) if name else None
    if participant is None:
        return _unknown_name(name)
    # Which messages are new is answered by one definition, so this asks it rather than checking here.
    return _text_payload(
        {"name": participant.name, "messages": messages.answer_new_messages_for(participant, roster.events)}
    )


async def _handle_status(arguments: dict | None = None) -> CallToolResult:
    from ziomek.server import _audio_player, _speech, _stt_engine, get_uptime

    tts_ready = _speech is not None and _speech.ready

    stt_state = "uninitialized"
    stt_engine_name = "n/a"
    stt_model = "n/a"
    if _stt_engine is not None:
        stt_state = _stt_engine.stats.state.value
        stt_engine_name = _stt_engine.stats.engine_name
        stt_model = _stt_engine.stats.model_name

    audio_backend = "n/a"
    audio_device = "n/a"
    if _audio_player is not None:
        audio_backend = _audio_player.backend_name
        audio_device = _audio_player.device_name

    uptime_s = get_uptime()

    return CallToolResult(
        content=[
            TextContent(
                type="text",
                text=json.dumps(
                    {
                        "tts_ready": tts_ready,
                        "stt_state": stt_state,
                        "stt_engine": stt_engine_name,
                        "stt_model": stt_model,
                        "audio_backend": audio_backend,
                        "audio_device": audio_device,
                        "uptime_seconds": round(uptime_s, 1),
                    }
                ),
            )
        ],
    )


async def _handle_debug_get_render_state(arguments: dict | None = None) -> CallToolResult:
    """Answer with the last report a page sent."""
    from ziomek import debug_report
    from ziomek.mcp import get_dev_mode

    if not get_dev_mode():
        return CallToolResult(
            content=[TextContent(type="text", text="debug tools answer only when the server runs with --dev")],
            is_error=True,
        )

    report = debug_report.last()
    if report is None:
        return CallToolResult(
            content=[TextContent(type="text", text="nothing has reported, so there is nothing to answer")],
            is_error=True,
        )

    return _text_payload(report)


async def _on_list_tools(_ctx: ServerRequestContext, params: Any) -> ListToolsResult:
    from ziomek.mcp import get_dev_mode

    if get_dev_mode():
        return ListToolsResult(tools=TOOLS + DEBUG_TOOLS)
    return ListToolsResult(tools=TOOLS)


async def _on_call_tool(ctx: ServerRequestContext, params: CallToolRequestParams) -> CallToolResult:
    name = params.name
    arguments = params.arguments or {}

    handlers = {
        "say": _handle_say,
        "write": _handle_write,
        "play": _handle_play,
        "transcribe": _handle_transcribe,
        "start_listening": _handle_start_listening,
        "get_transcription": _handle_get_transcription,
        "stop_listening": _handle_stop_listening,
        "set_expression": _handle_set_expression,
        "get_expression": _handle_get_expression,
        "join": _handle_join,
        "hold": _handle_hold,
        "resume": _handle_resume,
        "leave": _handle_leave,
        "status": _handle_status,
        "read_participants": _handle_read_participants,
        "read_participant": _handle_read_participant,
        "read_messages": _handle_read_messages,
        "mark_as_read": _handle_mark_as_read,
        "read_available_skins": _handle_read_available_skins,
        "debug_get_render_state": _handle_debug_get_render_state,
    }

    handler = handlers.get(name)
    if handler:
        return await handler(arguments)
    else:
        return CallToolResult(
            content=[TextContent(type="text", text=f"Unknown tool: {name}")],
            is_error=True,
        )
