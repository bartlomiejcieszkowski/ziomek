"""The voices a participant can be given, and the rule for reading a name that states more."""


def voice_parts(name: str) -> tuple[str, str | None, str | None]:
    """Split a voice name written `voice@engine/model` into (voice, engine, model).

    Both parts after `@` may be left out. A name written on its own asks the run for whatever model
    it was told to speak with, which is how every name written so far reads. A word before the slash
    that no family here answers to names no voice, and says so, because a name that cannot be
    answered should not look like one that merely has no voice yet.
    """
    from ziomek.tts.engines import family_named

    voice, _, tail = name.partition("@")
    if not tail:
        return voice, None, None
    engine, _, model = tail.partition("/")
    if family_named(engine) is None:
        raise ValueError(f"{engine} names an engine this app does not answer, so {name} names no voice")
    return voice, engine, model or None
