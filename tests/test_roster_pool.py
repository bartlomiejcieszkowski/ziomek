"""Names and voices come from a configurable pool, with the usage rules."""

import random

from ziomek.roster import Roster


def test_join_assigns_from_the_pool_when_no_name_is_given():
    roster = Roster(pool=[("John", "alice"), ("Donald", "bob")], rng=random.Random(0))
    participant = roster.join()

    assert participant.name in ("John", "Donald")
    assert participant.voice in ("alice", "bob")


def test_used_entries_are_not_handed_out_again():
    roster = Roster(pool=[("John", "alice"), ("Donald", "bob")])
    a = roster.join()
    b = roster.join()

    assert {a.name, b.name} == {"John", "Donald"}
    assert {a.voice, b.voice} == {"alice", "bob"}


def test_a_stated_name_and_voice_are_used_as_given():
    roster = Roster(pool=[("John", "alice")], words=["compiling"])
    participant = roster.join("Mary", voice="carol")

    assert participant.name == "Mary"
    assert participant.voice == "carol"


def test_the_least_used_entry_is_given_when_every_entry_has_been_used():
    pool = [("John", "alice"), ("Donald", "bob"), ("Kate", "carol")]
    roster = Roster(pool=pool, rng=random.Random(0))

    # Usage history stays across calls, so entries used more keep a higher count.
    for _ in range(3):
        roster.join("John")
        roster.end_call()
    for _ in range(2):
        roster.join("Donald")
        roster.end_call()
    roster.join("Kate")
    roster.end_call()

    participant = roster.join()
    assert participant.name == "Kate"
    assert participant.usage == 2


def test_usage_counts_are_kept_across_calls():
    pool = [("John", "alice"), ("Donald", "bob")]
    roster = Roster(pool=pool, rng=random.Random(0))
    first = roster.join()
    used = first.name

    assert used in ("John", "Donald")
    assert roster.usage_counts[used] == 1

    roster.end_call()
    assert roster.usage_counts == {used: 1}
    assert roster.participants == []

    # In a new call nothing is present, so history decides: the other name is given.
    second = roster.join()
    assert second.name != used


def test_the_name_gets_a_word_as_the_taken_part_when_names_run_out():
    pool = [("John", "alice")]
    roster = Roster(pool=pool, words=["compiling", "reading"], rng=random.Random(0))
    first = roster.join()

    assert first.name == "John"

    # The name is taken in the call, so the second part comes from the words.
    second = roster.join()
    assert second.name.split(" ")[0] == "John"
    assert second.name.split(" ")[1] in ("compiling", "reading")
    assert second.name != first.name


def test_a_quiet_participant_is_dropped_and_its_entry_is_released():
    roster = Roster(pool=[("John", "alice")], quiet_for=3000)
    participant = roster.join()
    participant.last_seen = 0.0

    assert roster.drop_quiet(now=2999.0) == []
    dropped = roster.drop_quiet(now=3000.0)

    assert [p.name for p in dropped] == ["John"]
    assert participant.state == "left"
    assert roster.participants == []

    # The entry is free again for the next pick, and the usage history stays.
    assert roster.usage_counts == {"John": 1}
    assert roster.join().name == "John"


def test_a_participant_on_hold_is_not_counted_by_the_timer():
    roster = Roster(pool=[("John A.", "alice")], quiet_for=100)
    participant = roster.join()
    participant.last_seen = 0.0
    participant.hold()

    assert roster.drop_quiet(now=10_000.0) == []
    assert participant.state == "held"


def test_get_roster_uses_the_configured_words():
    class settings:
        roster_pool = [("John", "alice", "")]
        roster_words = ["compiling"]
        roster_avatar = "single-frame"
        roster_quiet_for = 3000
        voice = "default"

    import ziomek.roster as module

    module._roster = None
    # With no names left in the pool or the lists, the second part comes from the words.
    roster = module.build_roster(settings())
    roster.name_lists = {}
    first = roster.join()
    second = roster.join()

    assert first.name == "John"
    assert second.name == "John compiling"


def test_the_voice_for_a_combined_name_stays_on_the_pool_entry_of_its_first_part():
    roster = Roster(pool=[("John", "alice")], words=["compiling"], rng=random.Random(0))

    first = roster.join()
    assert first.name == "John"
    assert first.voice == "alice"

    second = roster.join()
    assert second.name.startswith("John")
    assert second.voice == "alice"


def test_a_voice_is_not_given_to_two_names_while_another_voice_is_free():
    roster = Roster(name_lists={"male": ["Adam", "Bob"]}, voices=["cosette", "marius"])
    first = roster.join()
    second = roster.join()

    assert {first.name, second.name} == {"Adam", "Bob"}
    assert {first.voice, second.voice} == {"cosette", "marius"}, "one voice was given to both names"


def test_a_voice_is_given_to_two_names_when_the_call_holds_every_voice():
    roster = Roster(name_lists={"male": ["Adam", "Bob", "Cyril"]}, voices=["cosette", "marius"])
    roster.join()
    roster.join()

    # Nothing is free, so a name is given a voice another name wears rather than nothing.
    assert roster.join().voice in roster.voices


def test_a_rejoining_name_keeps_the_voice_it_was_given():
    roster = Roster(name_lists={"male": ["Adam", "Bob"]}, voices=["cosette", "marius"])
    first = roster.join()
    first.leave()

    # The other voice is free, but the pair remembered for this name decides.
    assert roster.join(first.name).voice == first.voice


def test_the_voice_a_call_is_told_about_is_the_one_the_first_name_starts_with():
    roster = Roster(name_lists={"male": ["Adam"]}, voices=["marius", "cosette"], default_voice="cosette")

    assert roster.join().voice == "cosette", "the voice the call was told about was not the first one worn"


def test_a_voice_already_worn_is_not_the_one_a_second_name_starts_with():
    roster = Roster(name_lists={"male": ["Adam", "Bob"]}, voices=["cosette", "marius"], default_voice="cosette")

    first = roster.join()
    second = roster.join()

    assert first.voice == "cosette"
    assert second.voice == "marius", "two names started with the same voice"


def test_a_starting_voice_the_call_cannot_speak_is_left_out_and_a_voice_is_drawn():
    roster = Roster(name_lists={"male": ["Adam"]}, voices=["cosette"], default_voice="not_a_voice")

    assert roster.join().voice == "cosette"


def test_the_starting_voice_a_call_is_configured_with_reaches_the_names():
    class settings:
        roster_pool = [("John", "", "")]
        roster_words = []
        roster_avatar = "single-frame"
        roster_quiet_for = 3000
        voice = "cosette"

    import ziomek.roster as module

    module._roster = None
    roster = module.build_roster(settings())
    # The voices a run answers come from its models, which is not what is being read here, so the set
    # a name is drawn from is stated instead of depending on which models are installed here.
    roster.voices = ["marius", "cosette"]

    assert roster.join().voice == "cosette", "the configured voice never reached the roster"


def test_a_face_is_not_put_on_two_names_while_another_face_is_free():
    roster = Roster(name_lists={"male": ["Adam", "Bob"]}, skins=["single-frame", "melancholy"])
    first = roster.join()
    second = roster.join()

    assert {first.skin, second.skin} == {"single-frame", "melancholy"}, "one face was put on both names"


def test_a_rejoining_name_keeps_the_face_it_was_given():
    roster = Roster(name_lists={"male": ["Adam", "Bob"]}, skins=["single-frame", "melancholy"])
    first = roster.join()

    roster.release(first)
    # A face taken off a participant stays worn by the name that was given it.
    assert roster.join(first.name).skin == first.skin


def test_the_configured_face_is_used_when_nothing_can_be_drawn():
    roster = Roster(name_lists={"male": ["Adam"]}, skins=[], default_skin="single-frame")

    assert roster.join().skin == "single-frame"
