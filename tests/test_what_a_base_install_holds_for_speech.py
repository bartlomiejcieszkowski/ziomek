"""What the package declares about speech families, read the way an installer reads it.

The Kokoro families are optional: an install that does not ask for them must not pull the torch
package in behind its back, and an install that does ask must be able to name what it asked for.
Both halves are answered by the package's own metadata, which is what `pip install "ziomek[...]"`
and `uv sync --extra ...` look at, so these tests read that rather than the text of the file.
"""

import re
from importlib.metadata import metadata


def declared() -> list[tuple[str, str]]:
    """Every requirement this package declares, with the group it is asked under (empty for all).

    Read from `Requires-Dist` rather than through `importlib.metadata.requires`, because the Python
    this project runs on has no `extras` argument there — and this is the same text an installer reads.
    """
    pairs: list[tuple[str, str]] = []
    for line in metadata("ziomek").get_all("Requires-Dist") or []:
        requirement, _, marker = line.partition(";")
        group = re.search(r"extra\s*==\s*['\"]([^'\"]+)['\"]", marker)
        pairs.append((requirement.strip(), group.group(1) if group else ""))
    return pairs


def lines_for(extra: str) -> list[str]:
    """The requirements asked for only by this group."""
    return [requirement for requirement, group in declared() if group == extra]


def base_lines() -> list[str]:
    """The requirements every install of this package gets, whatever it asked for."""
    return [requirement for requirement, group in declared() if group == ""]


def test_the_kokoro_speech_families_are_asked_for_separately_from_the_app():
    groups = {extra: lines_for(extra) for extra in ("kokoro", "kokoro-onnx", "tts-all")}

    assert any(line.lower().startswith("kokoro") for line in groups["kokoro"]), (
        f"the kokoro group declares nothing: {groups['kokoro']}"
    )
    assert any(line.lower().startswith("kokoro-onnx") for line in groups["kokoro-onnx"]), (
        f"the kokoro-onnx group declares nothing: {groups['kokoro-onnx']}"
    )
    assert any(line.lower().startswith("kokoro") for line in groups["tts-all"]), (
        f"tts-all asks for neither kokoro package: {groups['tts-all']}"
    )


def test_a_base_install_needs_nothing_from_the_kokoro_packages():
    """What must stay put on either side of the change: the base install reaches no kokoro package.

    Written next to the group test rather than in it, since a run that starts an app with Pocket TTS
    is not asking for torch code it never loads.
    """
    lines = base_lines()

    assert [line for line in lines if line.lower().startswith("kokoro")] == []
