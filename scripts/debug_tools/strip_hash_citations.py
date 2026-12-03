"""Strip commit-hash citations from a Markdown file, keeping the prose around them readable.

The handoff note cited hashes for months of work; the branch is rebased, so most of them no longer resolve, and a
dead pointer is worse than none. Hashes go. The script is deliberately conservative: it rewrites nothing it is not
sure about, and every line it cannot tidy on its own is printed for a human to fix.

Run: ``python scripts/debug_tools/strip_hash_citations.py [file]`` for the report,
``--write`` to apply.

Note: this file is deliberately pure ASCII, including its comments -- the repo has had UTF-8 source written through
a Windows console code page come out invalid, and a tool which rewrites documentation is the wrong place to test it.
"""

import re
import sys
from pathlib import Path

TOKEN = re.compile(r"\s*`[0-9a-f]{7,9}`")

# Tidying applied after the tokens are gone, in order. Each rule fixes one shape of orphaned punctuation.
CLEANUP = [
    (re.compile(r"\(\s*[;,]\s*"), "("),  # "( ; ret)" -> "(ret)"
    (re.compile(r",\s*\)"), ")"),  # "one thing, )" -> "one thing)"
    (re.compile(r";\s*\)"), ")"),  # "one thing; )" -> "one thing)"
    (re.compile(r"\(\s*\)"), ""),  # empty parenthetical
    (re.compile(r"\(\s+"), "("),  # no space after an opening paren
    (re.compile(r",\s*,"), ","),  # doubled comma
    (re.compile(r";\s*;"), ";"),  # doubled semicolon
    (re.compile(r",\s*;"), ";"),  # comma then semicolon
    (re.compile(r"\bin\s+(?=[:,.)])"), ""),  # "in , " -> ""
    (re.compile(r"\bcommit\s+(?=[,.)])"), ""),  # "commit ," -> ","
    (re.compile(r"\bcommit\s+and\b"), "and"),  # "commit and x" -> "and x"
    (re.compile(r"\bas\s+(?=[:,.)])"), ""),  # "as , " -> ""
    (re.compile(r"\(\s*(\d{4}-\d{2}-\d{2})\s*,?\s*\)"), r"(\1)"),  # "(, 2026-12-01)" -> "(2026-12-01)"
    (re.compile(r"(?<=\S)\s+(?=[,.;:])"), ""),  # "word , and" -> "word, and"
    (re.compile(r"\b(?:in|at|by|since)\s+(?=[.,:)])"), ""),  # "pinned now, in ." -> "pinned now."
    (re.compile(r"(?<=[:;])\s*\(\s*(?=[A-Za-z0-9`*])"), " "),  # a list of groups after a colon reads as prose
    (re.compile(r"\)\s*,\s*\((?=[A-Za-z0-9`*])"), "; "),  # "(one), (two)" -> "one; two"
]

# A line whose tidied shape suggests its subject was the hash, so a person should look at it.
SUSPICIOUS = [
    re.compile(r"^\s*[-*]\s*(?:\*\*)?\s*(is|was|were|and|then|also|which|the|it|for)\b", re.I),
    re.compile(r"()\s*\("),  # an orphaned parenthetical opening after a removed group
    re.compile(r";\s*\)"),
    re.compile(r",\s*\)"),
    re.compile(r"\s,\s"),
    re.compile(r"\(\s*[);]"),
    re.compile(r"^\s*(?:[-*]\s*)?(?:\*\*)?\s*(?:[,.;])?\s*$"),  # the line is nearly nothing now
    re.compile(r"\b(?:fixed|written|kept|done|added|measured)\s+(?:in\s+)?[,.]"),
]


def strip(text: str) -> tuple[str, list[tuple[int, str, str]]]:
    """Return the rewritten text and (line number, old line, new line) for every line worth a human look."""
    flagged: list[tuple[int, str, str]] = []
    out: list[str] = []
    for number, line in enumerate(text.splitlines(), start=1):
        new = TOKEN.sub("", line)
        # A subject kept inside one code span with its hash in front: `a1b2c3d fix(x): what it did` -> `fix(x): what it did`
        new = re.sub(r"`[0-9a-f]{7,9} ", "`", new)
        if new == line:  # untouched lines are never tidied -- the rules above are for orphaned punctuation only
            out.append(line)
            continue
        for rule, replacement in CLEANUP:
            new = rule.sub(replacement, new)
        if any(rule.search(new) for rule in SUSPICIOUS) or new.strip() in {"", "-"}:
            flagged.append((number, line, new))
        out.append(new)
    return "\n".join(out) + "\n", flagged


def main(argv: list[str]) -> int:
    args = [arg for arg in argv if arg != "--write"]
    write = "--write" in argv
    path = Path(args[0]) if args else Path("HANDOFF.md")
    text = path.read_text(encoding="utf-8")
    result, flagged = strip(text)
    tokens_before = len(TOKEN.findall(text))
    print(f"{path}: {tokens_before} hash citations found")
    for number, before, after in flagged:
        print(f"\n--- line {number} (needs a human)\n  was: {before.strip()}\n  now: {after.strip()}")
    if write:
        path.write_text(result, encoding="utf-8")
        print(f"\n{path}: rewritten, {len(flagged)} lines left for review")
    else:
        print("\nno change written; pass --write to apply")
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv[1:]))
