"""Roster — participants in one call."""

from __future__ import annotations

import asyncio
import random
import time
from dataclasses import dataclass

from ziomek.messages import decide_time
from ziomek.names import load_name_lists
from ziomek.scheduler import forget, register
from ziomek.tts.engines import voice_words
from ziomek.tts.voices import voice_parts


@dataclass
class TextEntry:
    """A line of text belonging to a participant, with the author who wrote it."""

    text: str
    author: str

    def as_dict(self) -> dict:
        """The entry as the page reads it, with the author kept."""
        return {"text": self.text, "author": self.author}


class DuplicateNameError(ValueError):
    """A name cannot be used twice inside one call."""


class UnknownVoiceError(ValueError):
    """A voice name asks for something this app cannot speak."""


class Participant:
    """A participant in a call, holding its name, its own text, and what happened to it."""

    def __init__(
        self,
        name: str,
        roster: "Roster | None" = None,
        voice: str | None = None,
        skin: str | None = None,
        persona: str | None = None,
    ) -> None:
        self.name = name
        # The name shown on the page is fixed at join and never taken again.
        self.display_name = name
        self.voice = voice
        # The skin that draws this participant's face, taken from its pool entry.
        self.skin = skin
        # Text recorded for the participant. Nothing reads it yet, so it is only held.
        self.persona = persona
        self.texts: list[TextEntry] = []
        # What happened to this participant during the current call.
        self.events: list[dict] = []
        self.roster = roster
        self.state = "active"
        self.held_at: float | None = None
        self.last_seen = time.monotonic()
        self.usage = 1
        # Which moment this participant has read up to. Nothing is read for a name that is not
        # in the call, so this stays empty until someone is told otherwise.
        self.read_times: set[float] = set()

    def add_text(self, text: str, author: str) -> TextEntry:
        """Record a line of text and who wrote it."""
        entry = TextEntry(text=text, author=author)
        self.texts.append(entry)
        if self.roster is not None:
            self.roster.record(self.name, "text", text=text, author=author)
        return entry

    def hold(self) -> None:
        """The participant is quiet for a while, so inactivity is not counted."""
        self.state = "held"
        self.held_at = time.monotonic()
        if self.roster is not None:
            self.roster.report_change("room")
            self.roster.record(self.name, "hold")

    def resume(self) -> None:
        """Count inactivity again."""
        self.state = "active"
        self.held_at = None
        if self.roster is not None:
            self.roster.report_change("room")
        self.seen()

    def seen(self) -> None:
        """Mark the participant as active now, so the inactivity timer restarts."""
        self.last_seen = time.monotonic()

    def leave(self) -> None:
        """The participant is gone and its pool entry is released."""
        self.state = "left"
        if self.roster is not None:
            self.roster.release(self)
            self.roster.record(self.name, "leave")

    @property
    def held_seconds(self) -> int:
        """How long the participant has been quiet, in whole seconds."""
        if self.held_at is None:
            return 0
        return int(time.monotonic() - self.held_at)

    def mark_as_read(self, entries: list[dict]) -> None:
        """Say which entries this participant read.

        Only the entries it is given are recorded. A caller that read part of the record is not
        assumed to have read the rest, so an entry nobody said was read stays open."""
        for entry in entries:
            self.read_times.add(entry["time"])

    @property
    def status_text(self) -> str | None:
        """The latest line written by the agent."""
        return self._latest_written_by("agent")

    @property
    def system_text(self) -> str | None:
        """The latest line written by the system."""
        return self._latest_written_by("system")

    def _latest_written_by(self, author: str) -> str | None:
        for entry in reversed(self.texts):
            if entry.author == author:
                return entry.text
        return None


class Roster:
    """The participants taking part in one call."""

    def __init__(
        self,
        pool: list[tuple[str, str, str]] | None = None,
        words: list[str] | None = None,
        quiet_for: int = 3000,
        rng: random.Random | None = None,
        state_machine_factory=None,
        push_hook=None,
        changed=None,
        default_skin: str = "single-frame",
        default_voice: str = "",
        name_lists: dict[str, list[str]] | None = None,
        voices: list[str] | None = None,
        skins: list[str] | None = None,
        speech=None,
        cache_dir: str | None = None,
    ) -> None:
        self.pool: list[tuple[str, str, str]] = list(pool or [])
        # The voice a name starts with while nothing else states one and no one else wears it, which
        # is the configured `voice`. A name here that the run cannot speak is ignored rather than
        # refused, since which voices exist is answered by the models this call was given.
        self.default_voice = default_voice
        # Used when an entry names no skin, which is the config default.
        self.default_skin = default_skin
        self.state_machine_factory = state_machine_factory
        # The view push is attached to every machine the roster makes, so a participant's
        # expression change reaches the page instead of being polled.
        self.push_hook = push_hook
        # Which part changed is reported here, so a page can ask for that part alone. A call built
        # without this reports nothing.
        self.changed = changed
        # Words are the second part of a name when the first part is taken in the call.
        self.words: list[str] = list(words or [])
        # Name lists from the package resources, read as one pool of names.
        self.name_lists: dict[str, list[str]] = {k: list(v) for k, v in (name_lists or {}).items()}
        # The models this call speaks with, asked which voices exist at all. A call built alone has
        # no run to ask, and falls back to what the engines here answer for their default model — asked
        # at the directory the call was built with, since a family whose names live as files answers
        # nothing to a caller that does not say where they are.
        self.speech = speech
        self.cache_dir = cache_dir
        # The sets a name that is not in the pool is drawn from, at random among what no one wears.
        drawn_voices = voices if voices is not None else (speech.voices() if speech is not None else None)
        self.voices: list[str] = list(drawn_voices) if drawn_voices else voice_words(cache_dir=self.cache_dir)
        self.skins: list[str] = list(skins or [])
        self.quiet_for = quiet_for
        self.rng = rng or random.Random()
        self.participants: list[Participant] = []
        # Usage counts are kept only while the call is open.
        self.usage_counts: dict[str, int] = {}
        # The voice and the face a name was drawn with stay, so a rejoin gets the same pair.
        self.assigned: dict[str, tuple[str | None, str | None]] = {}
        # What happened during this call, kept only while it is open.
        self.events: list[dict] = []

    def join(
        self, name: str | None = None, voice: str | None = None, skin: str | None = None, persona: str | None = None
    ) -> Participant:
        if name is not None and any(p.name == name for p in self.participants):
            raise DuplicateNameError(f"duplicate name in the call: {name}")
        participant = Participant(name=name or "", roster=self, voice=voice, skin=skin, persona=persona)
        if name is None:
            participant.name = self._pick_name()
        participant.display_name = participant.name
        # The name is picked first, so the voice and the face are drawn for it.
        first = self._key(participant.name)
        if voice is None:
            participant.voice = self._pick_voice(participant.name)
        # A voice is worn for the whole call, so a name that states an engine this app does not
        # answer stops here, before a tile shows a voice that could never speak.
        if participant.voice:
            try:
                stated_engine, stated_model = voice_parts(participant.voice)[1:]
            except ValueError as exc:
                raise UnknownVoiceError(str(exc)) from exc
            # A name that says which model should speak it is answered by a run holding that model,
            # so a name naming a model this run does not hold stops here. A name written on its own
            # is left to the model to answer, as it always was, since a model can speak a voice no
            # list here mentions.
            if (
                self.speech is not None
                and (stated_engine or stated_model)
                and not self.speech.speaks(participant.voice)
            ):
                raise UnknownVoiceError(f"{participant.voice} is not a voice this run can speak")
        # What was given for a face is taken before anything is drawn for the name.
        if skin is None:
            participant.skin = self._pick_skin(participant.name)
        self.assigned[first] = (participant.voice, participant.skin)
        # Usage is tracked on the entry a name belongs to.
        participant.usage = self._count(first)
        # Each participant drives its own state machine, reading the name and text
        # areas from its own record.
        participant.state_machine = self._machine_for(participant)
        self.participants.append(participant)
        # A participant added to the call is a change to the room, and the join entry below is a
        # change to the record, so both are reported.
        self.report_change("room")
        # The join entry carries what was drawn for the name, so the record shows the assignment.
        self.record(participant.name, "join", voice=participant.voice, skin=participant.skin)
        return participant

    def drop_quiet(self, now: float) -> list[Participant]:
        """Drop participants that have been silent past the configured quiet time."""
        dropped = []
        for participant in self.participants:
            if participant.state != "active":
                continue
            if now - participant.last_seen >= self.quiet_for:
                dropped.append(participant)
        for participant in dropped:
            participant.leave()
        # A call that is already empty has no end to it, so a check that dropped nothing reports nothing.
        if dropped and not self.participants:
            self.end_call()
        return dropped

    def release(self, participant: Participant) -> None:
        """Release the pool entry; the usage history stays for the next pick."""
        if participant in self.participants:
            self.participants.remove(participant)
            # The part that built the machine is the one that knows when it stops being moved.
            forget(participant.state_machine)
            self.report_change("room")

    def report_change(self, kind: str, name: str | None = None, expression: str | None = None) -> None:
        """Report which part changed, and what the change carries when it can be drawn as it is.

        A change that states a participant and what they show is enough for a page to draw one tile, so it
        is sent with those values. A change that names only a part carries nothing, and the page asks for
        that part.

        A call that was built without anything to report to does nothing here.
        """
        if self.changed is None:
            return
        entry = {"kind": kind}
        if name is not None:
            entry["name"] = name
        if expression is not None:
            entry["expression"] = expression
        self.changed(entry)

    def _report_expression(self, record: Participant, expression: str, cycle_index: int) -> None:
        """A change of what a participant shows is not a change to the room or the record, so it is
        reported on its own, with the participant and what they show now. The view push still runs.

        A machine can answer after its participant was dropped. A change naming someone the room no
        longer holds is not reported and not pushed, since a page would be asked to draw a tile for a
        participant who is gone.
        """
        if record not in self.participants:
            return
        self.report_change("expression", record.name, expression)
        if self.push_hook is not None:
            self.push_hook(record, expression, cycle_index)

    def _count(self, name: str) -> int:
        count = self.usage_counts.get(name, 0) + 1
        self.usage_counts[name] = count
        return count

    def _machine_for(self, participant: Participant):
        """Build the state machine for one participant."""
        factory = self.state_machine_factory
        if factory is None:
            from ziomek.avatar.state_machine import AvatarStateMachine

            factory = AvatarStateMachine
        machine = factory(participant)
        # What the machine announces is reported as its own change, then passed to the view push.
        machine.on_change = self._report_expression
        # The machine is moved by the run, not by a read, so the part that built it puts it in the run.
        register(machine)
        return machine

    def _candidates(self) -> list[tuple[str, str, str]]:
        """Pool entries whose name has been used least, which is what a draw for a voice or a face picks from."""
        counts = {entry[0]: self.usage_counts.get(entry[0], 0) for entry in self.pool}
        lowest = min(counts.values()) if counts else 0
        return [entry for entry in self.pool if counts[entry[0]] == lowest]

    def _pick_name(self) -> str:
        taken = {p.name for p in self.participants}

        # A name listed in the pool comes first, otherwise a name from the loaded lists.
        free = [entry for entry in self.pool if entry[0] not in taken]
        if free:
            # Prefer an entry that has not been used, otherwise the least used one.
            unused = [entry for entry in free if self.usage_counts.get(entry[0], 0) == 0]
            if unused:
                return self.rng.choice(unused)[0]
            lowest = min(self.usage_counts.get(entry[0], 0) for entry in free)
            return self.rng.choice([e for e in free if self.usage_counts.get(e[0], 0) == lowest])[0]

        names = [name for names in self.name_lists.values() for name in names if name not in taken]
        if names:
            # Every loaded list is one pool, so a name is taken from any of them.
            unused = [name for name in names if self.usage_counts.get(name, 0) == 0]
            if unused:
                return self.rng.choice(unused)
            counts = {name: self.usage_counts.get(name, 0) for name in names}
            lowest = min(counts.values())
            return self.rng.choice([name for name in names if counts[name] == lowest])

        if not self.pool or not self.words:
            return ""

        # Every first name is in the call, so the second part comes from the words.
        base = self.rng.choice(self._candidates())[0]
        combos = [f"{base} {word}" for word in self.words if f"{base} {word}" not in taken]
        if not combos:
            return ""
        return self.rng.choice(combos)

    def _key(self, name: str) -> str:
        """The entry a name belongs to: itself when an entry holds it, otherwise its first part."""
        for entry in self.pool:
            if entry[0] == name:
                return name
        return name.split(" ")[0]

    def _draw(self, source: list[str], held: set[str]) -> str | None:
        """Take an entry of a set at random, skipping the ones held in the call."""
        if not source:
            return None
        free = [entry for entry in source if entry not in held]
        if not free:
            # Everyone in the call already holds one, so an entry is given twice rather than nothing.
            free = source
        return self.rng.choice(free)

    def _pick_voice(self, name: str) -> str | None:
        """Take the voice stated for this name, otherwise the one remembered or drawn for it."""
        first = self._key(name)
        for entry in self.pool:
            if entry[0] == first and entry[1]:
                return entry[1]
        remembered = self.assigned.get(first)
        if remembered and remembered[0]:
            return remembered[0]
        worn = {p.voice for p in self.participants if p.voice}
        # The configured voice is what a person set this run to hear, so the first name that asks for
        # no voice of its own gets it, as long as the run can speak it and no other name is wearing it.
        if self.default_voice and self.default_voice in self.voices and self.default_voice not in worn:
            return self.default_voice
        return self._draw(self.voices, worn)

    def _pick_skin(self, name: str) -> str | None:
        """Take the face stated for this name, otherwise the one remembered or drawn for it."""
        first = self._key(name)
        for entry in self.pool:
            if entry[0] == first and len(entry) > 2 and entry[2]:
                return entry[2]
        remembered = self.assigned.get(first)
        if remembered and remembered[1]:
            return remembered[1]
        drawn = self._draw(self.skins, {p.skin for p in self.participants if p.skin})
        # With no face registered there is nothing to draw from, so the configured one applies.
        return drawn or self.default_skin or None

    def record(
        self,
        name: str,
        action: str,
        text: str | None = None,
        author: str | None = None,
        voice: str | None = None,
        skin: str | None = None,
    ) -> dict:
        """Note what happened, on the call record and on the participant's own record.

        The text and its author are included only when there is something attached to the
        event, so an entry for a plain join, hold or leave stays comparable. The voice and the
        face are recorded only for a join, because that is where they are decided."""
        # The moment is kept because a place in the record cannot say what a reader has seen:
        # a place moves when something is added before it. Which moment to write is decided by one rule.
        previous_time = self.events[-1]["time"] if self.events else None
        entry = {"name": name, "action": action, "time": decide_time(previous_time, time.monotonic())}
        if text is not None:
            entry["text"] = text
        if author is not None:
            entry["author"] = author
        if voice is not None:
            entry["voice"] = voice
        if skin is not None:
            entry["skin"] = skin
        self.events.append(entry)
        self.report_change("record")
        participant = self._find(name)
        if participant is not None:
            participant.events.append(entry)
        return entry

    def _find(self, name: str) -> Participant | None:
        for participant in self.participants:
            if participant.name == name:
                return participant
        return None

    def end_call(self) -> None:
        """Drop the participants and the record; the usage history stays for the next call."""
        self.participants.clear()
        self.events.clear()
        # The record is gone, so a page that drew it has to be told this changed as well.
        self.report_change("record")


_roster: Roster | None = None


def build_roster(settings, speech=None) -> Roster:
    """Build the roster for the current call from the configured pool."""
    global _roster
    from ziomek.api import avatar_ws, roster_ws
    from ziomek.avatar.skins import get_registry

    registry = get_registry()
    _roster = Roster(
        pool=list(settings.roster_pool),
        words=list(settings.roster_words),
        name_lists=load_name_lists(),
        skins=list(registry.list()) if registry else [],
        speech=speech,
        quiet_for=settings.roster_quiet_for,
        push_hook=avatar_ws.notify_change,
        changed=roster_ws.tell_page,
        default_skin=settings.roster_avatar,
        default_voice=settings.voice,
        # Read tolerantly because a call can be built from a smaller settings than the app's own, and a
        # roster with no directory to ask falls back to asking the engines as it always did.
        cache_dir=getattr(settings, "cache_dir", None),
    )
    return _roster


def get_roster() -> Roster:
    """Get the roster for the current call.

    The call owns its roster. The caller builds it from settings with build_roster.
    """
    if _roster is None:
        raise RuntimeError("the roster for this call was not built")
    return _roster


async def quiet_check(roster: Roster, interval: float) -> None:
    """Run on the event loop, dropping participants that stay quiet too long."""
    while True:
        roster.drop_quiet(time.monotonic())
        await asyncio.sleep(interval)
