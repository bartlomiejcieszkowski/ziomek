"""Repair the prose left behind where commit hashes used to be, in HANDOFF.md.

Companion to ``strip_hash_citations.py``: that tool removes the hash citations, and a sentence whose subject or
parenthesis was one of them needs a person's wording afterwards. Every pattern below was read from the file itself,
and every one of them asserts it fired -- a silent miss here would leave prose which still reads wrong.

Wrapping is treated as free: anchors use ``\\s+`` between phrases rather than copying the line breaks, because the
file is re-wrapped whenever a sentence gets shorter.

Run: ``python scripts/debug_tools/repair_handoff_prose.py [file]``, then ``--write`` to apply.

This file is deliberately pure ASCII, comments included -- the repo has had UTF-8 source written through a Windows
console code page come out invalid.
"""

import re
import sys
from pathlib import Path

# (pattern, replacement). Backslashes are doubled because these are plain strings, not raw ones.
RULES = [
    # The speed benchmark bullet: its whole parenthetical had been a list of hashes.
    (
        "under a new `kind` field \\(;\\s+then so a run of one kind is not listed",
        "under a new `kind` field. A run of one kind is not listed",
    ),
    (
        "for a test file that\\s+had been written and left out of git, retiring",
        "; a test file which had been written and left out of git was added, retiring",
    ),
    ("and for the figures\\)\\.", "leaving the figures to the speed run."),
    # "Whole suite at <hash>:" became "Whole suite at:" -- name the moment instead of the commit.
    ("nobody can trace\\. Whole suite at\\s*:\\s*", "nobody can trace. Whole suite then: "),
    ("weights are kept`\\. Whole suite at: ", "weights are kept`. Whole suite then: "),
    ("; at the\\s+working tree that became: ", "; and at the working tree which became the next commit: "),
    ("\\*\\*Ten commits later, at: whole suite", "**Ten commits later: whole suite"),
    ("\\*\\*Three commits later, at: whole suite", "**Three commits later: whole suite"),
    # Three commits described by what they did; their subjects had been hashes.
    ("\\(measured 2026-12-02\\)\\.\\s+gives the round-trip benchmark", "gives the round-trip benchmark"),
    ("here\\. prints the realtime figure", "here. The next prints the realtime figure"),
    ("\\n fixes a defect found on the way:", "\n  The last fixes a defect found on the way:"),
    # An enumeration of fixes which had been "(hash) thing; (hash) thing".
    ("came up; the next entry\\) moves a stream", "came up; moves a stream"),
    # A bullet whose subject was a hash, and one code span damaged by the strip tool's empty-parenthesis rule.
    (
        "^- is the printed-name-list fix that section 4 used to describe as open\\. `families`,",
        "- The printed-name-list fix which section 4 used to describe as open is in place. `families()`,",
    ),
    # Two enumerations of work, "oldest first", whose group parentheses were the hashes' wrappers.
    (
        "so that work is now,\\s+oldest first: a speech family answers one set of calls; the pool-entry type fix\\),\\s+"
        "\\(design and plan docs, including the 2026-11-18 one that was never committed; each",
        "so that work is now, oldest first: a speech family answers one set of calls; the pool-entry type fix;\n  "
        "design and plan docs, including the 2026-11-18 one that was never committed; each",
    ),
    (
        "are all six tasks in, oldest first:\\s+\\(the two kokoro extras; a kokoro family speaking from files on disk, "
        "the\\s+`kokoro_onnx` word; a kokoro family speaking with the torch package, the `kokoro` word\\),\\s+"
        "\\(a run holding models of two families: `model_name_known_here` no longer strips the family\\s+word from a "
        "name; two families answering a printed list; a run.s cache directory\\s+reaching the family it asked, and both "
        "kokoro families answering audio alone rather than a pair\\),\\s+\\(the measured numbers, written under a "
        '\\"Measured on this machine\\" heading in the design\\)\\.',
        "are all six tasks in, oldest first: the two kokoro extras; a kokoro family speaking from files on disk, the\n"
        "   `kokoro_onnx` word; a kokoro family speaking with the torch package, the `kokoro` word; a run holding models\n"
        "   of two families, where `model_name_known_here` no longer strips the family word from a name, two families\n"
        "   answer a printed list, and a run's cache directory reaches the family it asked while both kokoro families\n"
        '   answer audio alone rather than a pair; and the measured numbers, written under a "Measured on this\n'
        '   machine" heading in the design.',
    ),
    # "answered since, in `hash` and `hash`." -- both objects of that phrase had been hashes.
    ("are both answered since, in and\\s*\\.", "are both answered since."),
    ("\\*\\*The hidden spaCy model is pinned now, in\\.\\*\\*", "**The hidden spaCy model is pinned now.**"),
    # Defects which had been named by hash: "(`hash` for the module entry point, `hash` for ...)".
    (
        "could not be measured at all \\(for the module entry point, for `ziomek benchmark run tts`,",
        "could not be measured at all -- at the module entry point, and at `ziomek benchmark run tts`,",
    ),
    ("overwrote each other \\(also\\)\\. \\*\\*6 is fixed\\*\\*", "overwrote each other. **6 is fixed**"),
]

STALE_START = "- State as it stood at, kept for its hashes: HEAD,"
STALE_END = "`git push origin dev` will still fast-forward."
DANGLING = re.compile(r"^\s*is, is, is\.\s*$")


def repair(text: str) -> tuple[str, list[str]]:
    """Return the repaired text and notes on what was changed or removed."""
    notes: list[str] = []
    out = text
    for pattern, replacement in RULES:
        new, count = re.subn(pattern, replacement, out, flags=re.M)
        if count == 0:
            raise SystemExit(f"no match, and a silent miss here would leave wrong prose behind: {pattern[:60]}...")
        out = new
        notes.append(f"{count} replacement(s): {pattern[:52]}...")
    kept: list[str] = []
    skipping = False
    for line in out.splitlines(keepends=True):
        if DANGLING.match(line):
            notes.append("removed a line which was only ' is, is, is.'")
            continue
        if STALE_START in line:
            skipping = True
            continue
        if skipping:
            if STALE_END in line:
                skipping = False
                notes.append("removed the stale state snapshot which existed to keep hashes")
            continue
        kept.append(line)
    if skipping:
        raise SystemExit("the stale snapshot's end marker was never reached")
    return "".join(kept), notes


def main(argv: list[str]) -> int:
    args = [arg for arg in argv if arg != "--write"]
    path = Path(args[0]) if args else Path("HANDOFF.md")
    result, notes = repair(path.read_text(encoding="utf-8"))
    for note in notes:
        print(f"- {note}")
    if "--write" in argv:
        path.write_text(result, encoding="utf-8")
        print(f"{path}: repaired")
    else:
        print("no change written; pass --write to apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
