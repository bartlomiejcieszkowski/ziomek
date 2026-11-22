"""The models an engine can be asked for, read from the engine rather than copied here."""

# The word that states which engine answers a model. It is spelled as the package itself is
# named, because that is the word a voice will name after `@` once more than one engine answers.
ENGINE = "pocket_tts"


def model_choices() -> list[tuple[str, str]]:
    """Answer each model as (engine, model), in the order the engine's folder holds them.

    The engine turns a model name into a config file of that name in its own folder, so the
    folder is what states the answer. Nothing here writes the names down, which is how a new
    model in a new engine release is offered without a change on our side.
    """
    from pocket_tts.utils.config import CONFIGS_DIR

    return [(ENGINE, path.stem) for path in sorted(CONFIGS_DIR.glob("*.yaml"))]
