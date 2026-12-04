"""That the extras which can reach a kokoro engine hold nothing an index would refuse to publish.

Two facts pull against each other here. `misaki[en]`, which `kokoro` needs for American English, names `spacy`
but not the spacy *model*, and the first phonemizing line runs `spacy.cli.download("en_core_web_sm")` (measured:
`Downloading en-core-web-sm (12.2MiB)` … `Installed 1 package en-core-web-sm==3.8.0`) part way through a run and
outside the lock file -- so leaving it out makes an install behave differently mid-run. And the model cannot be
named in an extra at all: it is on no index under any spelling (measured: `en-core-web-sm`,
`spacy-model-en-core-web-sm` and `en_core_web_sm` all answer 404), so the only way to ask for it is its URL, and
uploading a package whose metadata names one was answered `400 Can't have direct dependency`.

So the model belongs in a dependency group, which travels in the lock file and not in the wheel. These tests
keep it there and keep the extras publishable.
"""

import importlib.metadata as metadata
import tomllib
from pathlib import Path

PYPROJECT = Path(__file__).resolve().parent.parent / "pyproject.toml"


def _requirements_of(extra: str) -> list[str]:
    """Every requirement the project declares under one extra, as written in `pyproject.toml`.

    Read from the file rather than from installed metadata, because an editable install answers no extras at
    all here — and a test which reads `[]` proves nothing about what an install would do.
    """
    with PYPROJECT.open("rb") as handle:
        declares = tomllib.load(handle)
    return list(declares["project"]["optional-dependencies"][extra])


def test_no_extra_names_a_dependency_by_url():
    """A package index refuses published metadata which carries a direct reference.

    An upload was answered:

        400 Can't have direct dependency: en-core-web-sm @
        https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl ;
        extra == "kokoro"

    so the spelling of every requirement in every extra is checked here, and a URL in any of them fails this
    test before it can fail an upload.
    """
    with PYPROJECT.open("rb") as handle:
        declares = tomllib.load(handle)
    for extra, requirements in declares["project"]["optional-dependencies"].items():
        for requirement in requirements:
            assert "@" not in requirement, (
                f"{extra} names a dependency by URL, which an index refuses to publish: {requirement}"
            )


def test_the_model_a_package_fetches_at_runtime_is_named_where_it_can_be():
    """The model is a dependency here, just not one which travels in the wheel's metadata.

    A dependency group is resolved into `uv.lock` and installed by `uv sync --group ...`, without becoming a
    `Requires-Dist` line -- which is the only place the model can be named by URL and still be publishable.
    """
    with PYPROJECT.open("rb") as handle:
        declares = tomllib.load(handle)
    groups = declares["dependency-groups"]
    assert "kokoro-models" in groups, f"the group which carries the spaCy model is missing: {sorted(groups)}"
    named = [requirement for requirement in groups["kokoro-models"] if requirement.startswith("en-core-web-sm")]
    assert named, "the group exists but no longer names the model"


def test_the_language_model_the_group_carries_is_the_one_this_family_asks_spaCy_for():
    """The family speaks `LANGUAGE_CODE`, which is American English — so the small English model is right.

    `misaki/en.py` chooses `f"en_core_web_{'trf' if trf else 'sm'}"`, and this app never asks for the
    transformer variant, so pinning the small one is what matches the code rather than a guess.

    The pin is read from the file, not from installed metadata: the checks install base and dev only, where
    the model is not installed at all (measured on a runner as
    `importlib.metadata.PackageNotFoundError: No package metadata was found for en-core-web-sm`), and what a
    pin is for is a reproducible install, which is what the file states.
    """
    from ziomek.tts.engines.kokoro import LANGUAGE_CODE

    assert LANGUAGE_CODE == "a", "the family no longer speaks the language this pin is written for"
    with PYPROJECT.open("rb") as handle:
        declares = tomllib.load(handle)
    named = [
        entry for entry in declares["dependency-groups"]["kokoro-models"] if _named_package(entry) == "en-core-web-sm"
    ]
    assert named, "the group exists but no longer names the model"
    assert "en_core_web_sm-3.8.0" in named[0], (
        f"the model is not pinned to the release this family asks for: {named[0]}"
    )


def _named_package(requirement: str) -> str:
    """The package name a written requirement asks for, without its version spellings."""
    for mark in ("@", ">=", "<=", "~=", "==", ">", "<", "="):
        requirement = requirement.split(mark)[0]
    return requirement.strip()


def test_an_extra_which_can_reach_a_kokoro_engine_names_the_module_misaki_imports():
    """Two packages install the same module under different names, and an extra can lose it.

    `misaki/espeak.py:1-4` does `import phonemizer`. The real `phonemizer` 3.6.0 reaches a venv only because
    `kokoro-onnx` depends on it, while `misaki[en]` — what the torch family needs — asks instead for
    `phonemizer-fork` 3.3.2, and neither declares the other. Measured here: syncing `--extra kokoro` alone
    into a venv which had both printed `- phonemizer==3.6.0` and left `import phonemizer` raising
    `ModuleNotFoundError`, so a run could not phonemize at all. Naming the module in every extra which can
    bring up a kokoro engine is what stops an install from depending on what was installed before.
    """
    for extra in ("kokoro", "kokoro-onnx", "tts-all"):
        requirements = _requirements_of(extra)
        named = {_named_package(requirement) for requirement in requirements}
        assert "phonemizer" in named, (
            f"{extra} can bring up a kokoro engine, and that engine phonemizes through a module no extra "
            f"here asks for: {sorted(named)}"
        )
