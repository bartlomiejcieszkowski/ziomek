"""What the printed voice list says about the names a family holds back.

A list of voice words is piped and grepped, so its standard output is names and nothing else. A family
which can speak more than it can name yet — because the rest live as files a repository holds, and the
package fetches one the first time it is asked for — says so where reading the list as data will not pick
the sentence up. A family which names everything it can speak says nothing at all.
"""

from ziomek.cli import list_voices_cmd


class a_family:
    """One speech family, as the command sees it: names, and a count of what it has not fetched."""

    def __init__(
        self,
        engine: str,
        names: tuple[str, ...] = (),
        still_to_fetch: int | None = None,
    ) -> None:
        self.engine = engine
        self._names = names
        self._still_to_fetch = still_to_fetch

    def installed(self) -> bool:
        return True

    def voices(self) -> list[str]:
        return list(self._names)

    def voices_still_to_fetch(self) -> int | None:
        return self._still_to_fetch


class a_command:
    """What the parser holds when the voice list is what was asked for."""

    cache_dir: str | None = None


def test_the_names_the_command_prints_stay_names_only_when_a_family_holds_more_than_it_shows(monkeypatch, capsys):
    """A list read by a pipe must not gain prose among the words it is a list of."""
    monkeypatch.setattr(
        "ziomek.tts.engines.installed_families",
        lambda cache_dir=None: [a_family("kokoro", ("af_heart",), still_to_fetch=53)],
    )

    list_voices_cmd(a_command())

    printed = capsys.readouterr().out
    assert printed.splitlines() == ["af_heart@kokoro"], (
        f"a voice list was asked for as data and got {printed!r}, which a pipe cannot read as names"
    )


def test_a_family_that_can_speak_more_than_it_names_says_so_where_a_pipe_will_not_see_it(monkeypatch, capsys):
    """One name out of fifty-four reads as a one-voice model unless the list says otherwise."""
    monkeypatch.setattr(
        "ziomek.tts.engines.installed_families",
        lambda cache_dir=None: [a_family("kokoro", ("af_heart",), still_to_fetch=53)],
    )

    list_voices_cmd(a_command())

    stated = capsys.readouterr().err.lower()
    assert "53" in stated and "kokoro" in stated and "fetch" in stated, (
        f"a family holding 53 of its voices off this machine said nothing about them: {stated!r}"
    )


def test_a_family_that_names_everything_it_can_speak_adds_no_sentence_to_the_list(monkeypatch, capsys):
    """Only a family with something held back has anything to say about it."""
    monkeypatch.setattr(
        "ziomek.tts.engines.installed_families",
        lambda cache_dir=None: [a_family("pocket_tts", ("cosette", "marius"))],
    )

    list_voices_cmd(a_command())

    captured = capsys.readouterr()
    assert captured.out.splitlines() == ["cosette@pocket_tts", "marius@pocket_tts"]
    assert captured.err == "", f"a family which hides no voices stated something: {captured.err!r}"


def test_a_family_which_names_all_it_can_speak_states_nothing_left_to_fetch():
    """The count belongs to the family that keeps its voices elsewhere, and no family invents one."""
    from ziomek.tts.engines import families

    named_all = [family for family in families() if family.engine != "kokoro"]
    assert named_all, "no family besides the torch one was here to be asked"

    still_to_fetch = {family.engine: family.voices_still_to_fetch() for family in named_all}

    assert still_to_fetch == {engine: None for engine in still_to_fetch}, (
        f"a family that names every voice it can speak claimed more to fetch: {still_to_fetch}"
    )


def test_a_family_that_cannot_ask_what_it_holds_states_no_number(monkeypatch, capsys):
    """A number which might be wrong is worse than no number, so the list stays quiet."""
    monkeypatch.setattr(
        "ziomek.tts.engines.installed_families",
        lambda cache_dir=None: [a_family("kokoro", ("af_heart",), still_to_fetch=None)],
    )

    list_voices_cmd(a_command())

    captured = capsys.readouterr()
    assert captured.out.splitlines() == ["af_heart@kokoro"]
    assert captured.err == "", f"a family which cannot ask what it holds stated a number anyway: {captured.err!r}"
