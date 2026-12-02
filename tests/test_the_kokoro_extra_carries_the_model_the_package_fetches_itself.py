"""Whether the torch kokoro extra carries the language model the package otherwise fetches at runtime.

`kokoro` needs `misaki[en]` for American English, and `misaki[en]` names `spacy` but not the spacy *model*.
The first phonemizing line runs `spacy.cli.download("en_core_web_sm")` (measured: `Downloading
en-core-web-sm (12.2MiB)` … `Installed 1 package en-core-web-sm==3.8.0`, from a GitHub release URL), so a
machine installed with `uv sync --extra kokoro` behaves differently part way through its first run, and does
so from outside the lock file.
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


def test_the_kokoro_extra_carries_the_model_the_package_would_fetch_at_runtime():
    """A hidden dependency fetched mid-run is the kind of surprise an install should not contain."""
    requirements = _requirements_of("kokoro")
    assert any("en-core-web-sm" in requirement for requirement in requirements), (
        f"the kokoro extra leaves the English language model to be downloaded by spaCy at first use: {requirements}"
    )


def test_the_language_model_the_extra_carries_is_the_one_this_family_asks_spaCy_for():
    """The family speaks `LANGUAGE_CODE`, which is American English — so the small English model is right.

    `misaki/en.py` chooses `f"en_core_web_{'trf' if trf else 'sm'}"`, and this app never asks for the
    transformer variant, so pinning the small one is what matches the code rather than a guess.
    """
    from ziomek.tts.engines.kokoro import LANGUAGE_CODE

    assert LANGUAGE_CODE == "a", "the family no longer speaks the language this pin is written for"
    assert metadata.version("en-core-web-sm"), "the model named by the extra is not installed here"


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
