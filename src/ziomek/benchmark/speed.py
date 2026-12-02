"""How long a speech family takes to speak, measured with no listener in the way.

A round trip through a transcription says what a voice was heard as. This says what speaking
costed: wall time, CPU time, and the seconds of audio that came out, so the two are not confused.
No retired instruction counts here -- Windows exposes those only through ETW or performance
counters, which this does not read. CPU comes from the process's own clock, so a step which
finished inside one tick reads 0.0 and is written as such.
"""

from __future__ import annotations

import logging
import os
import time
from dataclasses import dataclass
from typing import Any

import numpy as np

from ziomek.benchmark.store import (
    BenchmarkRun,
    create_run,
    save_run,
    why_a_run_measured_nothing,
)
from ziomek.tts.engines import family_named, installed_families
from ziomek.tts.speech import bring_an_instance_up
from ziomek.tts.voice import VoiceStateCache

logger = logging.getLogger(__name__)

KIND = "speed"


@dataclass(frozen=True)
class SpeedOutcome:
    """What a speed measurement came to: the speakings it costed, and the run it kept when one was asked for.

    The speakings travel with the outcome whether or not a run was kept, because the command line has to say
    whether any figures came out at all, and a measurement which was not stored has no id a reader could be
    sent back to for them. A run which measured nothing is still a run, so keeping one is not the same as
    measuring something.
    """

    rows: list[dict[str, Any]]
    run: BenchmarkRun | None = None


def _cpu_seconds() -> tuple[float, float]:
    """User and system CPU seconds spent by this process so far."""
    return os.times().user, os.times().system


def measure_takes(instance, voice_cache, voice: str, lines, iterations: int) -> list[dict[str, Any]]:
    """Speak each line `iterations` times and state what each speaking took.

    The voice is entered through the same cache a run enters it through, so a voice held in memory is
    not counted as part of the cost of speaking a line twice. The figures carry six decimal places,
    because rounding a speaking of forty microseconds to four writes 0.0 and a reader cannot tell that
    from a clock which never ran.
    """
    rows: list[dict[str, Any]] = []
    for category, text, source in lines:
        for take in range(1, iterations + 1):
            row: dict[str, Any] = {
                "kind": KIND,
                "tts_model": instance.key,
                "voice": voice,
                "category": category,
                "text": text,
                "source": source,
                "take": take,
            }
            started = time.perf_counter()
            cpu_before = _cpu_seconds()
            try:
                state = voice_cache.load_voice(voice)
                audio = instance.speak(state, text)
            except Exception as exc:  # a family which cannot speak this line is a figure, not a crash
                row.update({"failed": True, "detail": str(exc)})
                rows.append(row)
                continue
            audio_s = float(np.asarray(audio).shape[0]) / float(instance.sample_rate or 1)
            wall = time.perf_counter() - started
            cpu_after = _cpu_seconds()
            row.update(
                {
                    "wall_s": round(wall, 6),
                    "cpu_user_s": round(cpu_after[0] - cpu_before[0], 6),
                    "cpu_system_s": round(cpu_after[1] - cpu_before[1], 6),
                    "audio_s": round(audio_s, 4),
                    "sample_rate": int(instance.sample_rate or 0),
                }
            )
            rows.append(row)
    return rows


def lines_for(categories: list[str] | None) -> list[tuple[str, str, str]]:
    """The lines to speak, taken from the same words an accuracy run measures over.

    They are read where they are written rather than copied, so a line added for accuracy is spoken here
    too. The import is inside the function because that module carries torch: a reader of a stored speed
    run should not pay for weights they did not ask to load.
    """
    from ziomek.tts.accuracy import SAMPLE_TEXTS

    if not categories:
        return list(SAMPLE_TEXTS)
    wanted = set(categories)
    return [line for line in SAMPLE_TEXTS if line[0] in wanted]


def held_voice_names(instance) -> set[str]:
    """The voice names an instance says it holds.

    An instance answers `voices()` with `Voice` records, while the names a run is asked for and the names a
    voice cache takes are plain strings, so the records are read for their names before they are compared.
    A family which answers nothing is read as holding nothing rather than refusing every name.
    """
    names: set[str] = set()
    for entry in instance.voices() or []:
        name = getattr(entry, "name", None)
        names.add(name if isinstance(name, str) else str(entry))
    return names


def family_for(word: str) -> tuple[Any, str | None]:
    """The family a spoken word names, and the model that family should build.

    A word carrying an engine word goes to that family. A bare word is tried as a family name first, so a
    run asked for `kokoro_onnx` measures Kokoro rather than whichever family happens to be installed first;
    measuring one family and printing another would put false figures in the store. A bare word which names
    no family is then tried against what each installed family says it offers, which is how a bare model
    name reaches the family holding it. Only a word matched by neither falls through to the first installed
    family, and the word is passed on as the model either way so a family can refuse it in its own words.
    """
    engine, slash, rest = word.partition("/")
    if slash:
        return family_named(engine), rest or None
    here = list(installed_families())
    named = next((item for item in here if getattr(item, "engine", None) == word), None)
    if named is not None:
        return named, None
    holding = next((item for item in here if word in (item.models() or [])), None)
    if holding is not None:
        return holding, word
    return next((item for item in here if item.installed()), None), word or None


def measure_speed(
    models: list[str],
    voices: list[str],
    categories: list[str] | None,
    iterations: int,
    cache_dir: str | None = None,
) -> dict[str, Any]:
    """Bring each family up once, speak each line for each voice, and state what it cost.

    One instance per named family, reached through `family_named`. `build_speech` is not used here even
    though a run reaches speech through it: a bare name there resolves to the first family that has one,
    and a list outside dev mode is cut down to one, so a run asked for two families would answer one and
    never say which it dropped. This must speak every family it was given and name each refusal, which
    needs the refusals to come from the family itself.
    """
    lines = lines_for(categories)
    asked = list(models)
    rows: list[dict[str, Any]] = []
    bring_up: list[dict[str, Any]] = []
    not_measured: list[dict[str, str]] = []

    for word in asked:
        engine = word.partition("/")[0]
        family, model = family_for(word)
        if family is None:
            not_measured.append(
                {
                    "tts_model": word,
                    "state": "failed",
                    "detail": f"{engine} names no speech family this app answers",
                }
            )
            continue
        instance = family.make(model, cache_dir=cache_dir)
        bring_up.append(measure_bring_up(instance))
        if not instance.ready:
            not_measured.append(
                {
                    "tts_model": instance.key,
                    "state": instance.state,
                    "detail": instance.detail or f"{instance.key} did not come ready",
                }
            )
            continue
        cache = VoiceStateCache(instance)
        held = held_voice_names(instance)
        for voice in voices:
            if held and voice not in held:
                not_measured.append(
                    {
                        "tts_model": instance.key,
                        "voice": voice,
                        "state": "failed",
                        "detail": f"no such voice name in {instance.engine}",
                    }
                )
                continue
            rows.extend(measure_takes(instance, cache, voice, lines, iterations))

    return {"rows": rows, "bring_up": bring_up, "asked": asked, "not_measured": not_measured}


def measure_bring_up(instance) -> dict[str, Any]:
    """State what getting a family ready took, apart from any line it speaks.

    `load` is called whether or not the instance reads as ready, because the figure asked for is what
    it costs to bring the weights in. A refusal goes through `bring_an_instance_up`, the same step a run
    takes, so the state written into this entry is the state the instance is left answering with.
    """
    entry: dict[str, Any] = {"tts_model": instance.key, "state": instance.state}
    started = time.perf_counter()
    cpu_before = _cpu_seconds()
    reason = bring_an_instance_up(instance)
    if reason is not None:
        entry.update(
            {
                "state": instance.state,
                "wall_s": 0.0,
                "cpu_user_s": 0.0,
                "cpu_system_s": 0.0,
                "detail": reason,
            }
        )
        return entry
    cpu_after = _cpu_seconds()
    entry.update(
        {
            "state": instance.state,
            "wall_s": round(time.perf_counter() - started, 4),
            "cpu_user_s": round(cpu_after[0] - cpu_before[0], 4),
            "cpu_system_s": round(cpu_after[1] - cpu_before[1], 4),
        }
    )
    return entry


def realtime_factor(rows: list[dict[str, Any]]) -> float | None:
    """Seconds of audio divided by seconds of wall, summed over the rows which spoke.

    None when nothing spoke, because a factor of nothing is not zero: zero would say a family spoke at no
    speed rather than not at all.
    """
    spoken = [row for row in rows if "wall_s" in row and "audio_s" in row]
    wall = sum(float(row["wall_s"]) for row in spoken)
    if not spoken or wall <= 0.0:
        return None
    return sum(float(row["audio_s"]) for row in spoken) / wall


def _print_the_speed_of_each_text_kind(spoken: list[dict[str, Any]]) -> None:
    """Print each kind of text it spoke, so the longest one does not speak for the whole run.

    One summed factor was all that was printed, while the figures per kind were stored in every kept run. A
    `long` line of 322 words carried 358 of a run's 413 audio seconds and 23.2 of its 27.1 wall seconds, so the
    single number a reader judged the measurement by described that paragraph more than anything else spoken.
    """
    for category in sorted({str(row["category"]) for row in spoken if "category" in row}):
        group = [row for row in spoken if row.get("category") == category]
        wall = sum(float(row["wall_s"]) for row in group)
        audio = sum(float(row["audio_s"]) for row in group)
        if wall <= 0.0:
            continue
        print(
            f"  {category}: {len(group)} speakings  audio {audio:.2f} s  wall {wall:.2f} s  x realtime {audio / wall:.1f}"
        )


def print_speed_table(result: dict[str, Any]) -> None:
    """Print what speaking costed: wall time beside CPU time, and speed against realtime.

    The two kinds of time are printed beside each other because a run which waits on a disk or on another
    process shows a long wall and a short cpu, and that is a different fault than speaking slowly. Bring-up
    is printed apart from the speakings, since loading weights once is not part of the cost of a line.
    """
    rows = result.get("rows", [])
    spoken = [row for row in rows if "wall_s" in row]
    factor = realtime_factor(rows)
    print(f"{len(spoken)} speakings across {len(result.get('asked', []))} families asked")
    if factor is None:
        print("nothing was spoken, so no speed is stated")
    else:
        print(f"x realtime {factor:.1f} (audio seconds per wall second, summed)")
        _print_the_speed_of_each_text_kind(spoken)
    seen: list[tuple[str, str]] = []
    for row in spoken:
        pair = (str(row["tts_model"]), str(row["voice"]))
        if pair in seen:
            continue
        seen.append(pair)
        group = [item for item in spoken if (item["tts_model"], item["voice"]) == pair]
        wall = sum(float(item["wall_s"]) for item in group)
        cpu = sum(float(item["cpu_user_s"]) + float(item["cpu_system_s"]) for item in group)
        audio = sum(float(item["audio_s"]) for item in group)
        print(
            f"  {pair[0]} voice {pair[1]}: {len(group)} speakings"
            f"  wall {wall:.2f} s  cpu {cpu:.2f} s  audio {audio:.2f} s"
        )
    for entry in result.get("bring_up", []):
        print(f"  bring up {entry['tts_model']}: {entry.get('state', '')} in {float(entry.get('wall_s', 0.0)):.2f} s")
    for row in rows:
        if "wall_s" not in row:
            print(f"  spoke nothing {row['tts_model']} voice {row.get('voice', '')}: {row.get('detail', '')}")
    for entry in result.get("not_measured", []):
        stated = entry.get("tts_model") or "a model"
        voice = f" voice {entry['voice']}" if entry.get("voice") else ""
        print(f"  not measured {stated}{voice}: {entry.get('detail') or entry.get('state', '')}")


def main(
    models: list[str] | None = None,
    voices: list[str] | None = None,
    categories: list[str] | None = None,
    iterations: int = 3,
    cache_dir: str | None = None,
    store: bool = False,
    store_dir: str = "benchmarks",
    log_level: str = "WARNING",
) -> SpeedOutcome | None:
    """Speak, print what it costed, and keep the run when asked.

    The speakings are answered whether or not a run was kept, since the caller has to be able to say whether
    figures came out; the run comes back only when it was kept, because figures which were not kept have no
    id a reader can ask for again. A run which spoke nothing is still kept and says so, since an attempt
    which failed is a fact about this machine that a reader wants before they conclude a family is fast.
    Nothing at all is answered when the ask named no voice, which was refused rather than measured.
    """
    logging.basicConfig(level=getattr(logging, log_level.upper(), logging.WARNING))

    if not voices:
        # A command line cannot get here, since `--voices` is required there. A caller in code can, and their
        # alternative is a stored run holding no speakings at all -- which would sit beside the kept runs of
        # families whose weights genuinely failed, and read the same way. Nothing is attempted and nothing is
        # kept: there was no voice to speak with.
        print("no voice was named, so there is nothing to speak; name one the family holds (ziomek --list-tts-voices)")
        return None

    result = measure_speed(
        models=list(models or []),
        voices=list(voices or []),
        categories=categories,
        iterations=iterations,
        cache_dir=cache_dir,
    )
    print_speed_table(result)
    if not store:
        return SpeedOutcome(rows=result["rows"])
    answered = sorted({str(row["tts_model"]) for row in result["rows"] if "wall_s" in row})
    run = create_run(
        results=result["rows"],
        tts_models=answered,
        stt_models=[],
        tts_voices=list(voices or []),
        speech_models_asked=list(result["asked"]),
        not_measured=list(result["not_measured"]),
        kind=KIND,
    )
    if run.measured_nothing:
        print(f"measured nothing: {why_a_run_measured_nothing(run)}")
    path = save_run(run, store_dir=store_dir)
    print(f"run stored: {run.run_id} -> {path}")
    return SpeedOutcome(rows=result["rows"], run=run)
