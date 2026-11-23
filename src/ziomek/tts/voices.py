"""The voices a participant can be given, and the rule for reading a name that states more."""

from ziomek.tts.engines.pocket_tts import ENGINE

# The names PocketTTS knows. The API, the MCP resource and the roster all read this one list,
# so the count cannot drift apart between them. A name given to a participant may also be written
# as `voice@engine/model`, which is read by `voice_parts`; nothing asks the two spellings to match.
VOICES: tuple[str, ...] = (
    "cosette",
    "marius",
    "javert",
    "alba",
    "jean",
    "anna",
    "vera",
    "fantine",
    "charles",
    "paul",
    "eponine",
    "azelma",
    "george",
    "mary",
    "jane",
    "michael",
    "eve",
    "bill_boerst",
    "peter_yearsley",
    "stuart_bell",
    "caro_davy",
    "giovanni",
    "lola",
    "juergen",
    "rafael",
    "estelle",
)

DEFAULT_VOICE = VOICES[0]


def voice_parts(name: str) -> tuple[str, str | None, str | None]:
    """Split a voice name written `voice@engine/model` into (voice, engine, model).

    Both parts after `@` may be left out. A name written on its own asks this engine for whatever
    model the run was told to speak with, which is how every name written so far reads. A word
    before the slash that names another engine names no voice here.
    """
    voice, _, tail = name.partition("@")
    if not tail:
        return voice, None, None
    engine, _, model = tail.partition("/")
    if engine != ENGINE:
        raise ValueError(f"{engine} names an engine this app does not answer, so {name} names no voice")
    return voice, engine, model or None
