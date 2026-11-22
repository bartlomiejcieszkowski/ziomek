"""The models an engine can be asked for, read from the engine rather than copied here."""

# The word that states which engine answers a model. It is spelled as the package itself is
# named, because that is the word a voice will name after `@` once more than one engine answers.
ENGINE = "pocket_tts"


def name_without_engine(value: str) -> str:
    """Answer the name an engine knows for a model written as `engine/model`.

    The word before the slash states which engine is asked, so one list can hold models of more
    than one engine. Only this engine is answered here, so any other word names no model.
    """
    engine, _, rest = value.partition("/")
    if not rest:
        return value
    if engine != ENGINE:
        raise ValueError(f"{engine} names an engine this app does not answer, so {value} names no model")
    return rest


def model_choices() -> list[tuple[str, str]]:
    """Answer each model as (engine, model), in the order the engine's folder holds them.

    The engine turns a model name into a config file of that name in its own folder, so the
    folder is what states the answer. Nothing here writes the names down, which is how a new
    model in a new engine release is offered without a change on our side.
    """
    from pocket_tts.utils.config import CONFIGS_DIR

    return [(ENGINE, path.stem) for path in sorted(CONFIGS_DIR.glob("*.yaml"))]
