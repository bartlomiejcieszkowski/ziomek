#!/usr/bin/env python
"""ziomek TTS accuracy test — measure round-trip fidelity.

Generate WAV from TTS → transcribe back via STT → compare original text vs
transcription → measure fidelity using Levenshtein ratio and WER.

Usage:
    uv run python -m ziomek.tts.accuracy [--voices cosette default]
    uv run python -m ziomek.tts.accuracy --stt-models tiny base --output report.csv
    uv run python -m ziomek.tts.accuracy --tts-models english,english_18m_2026-10
"""

from __future__ import annotations

import argparse
import csv
import logging
import statistics
import time
from pathlib import Path
from typing import Any

import numpy as np  # type: ignore[import-untyped]
import scipy.io.wavfile as wavfile  # type: ignore[import-untyped]
import torch  # type: ignore[import-untyped]

from ziomek.tts.engines import SpeechInstance
from ziomek.tts.speech import build_speech

logger = logging.getLogger(__name__)

# Default text categories
# Each line states where its words came from, because a figure that cannot be traced to the words
# it was measured over is worth little. A line written here states nothing as its source.
SAMPLE_TEXTS: list[tuple[str, str, str]] = [
    ("simple", "Hello, how are you today?", ""),
    ("complex", "The quick brown fox jumps over the lazy dog.", ""),
    ("names", "My name is Ziomek and I am a humanize AI project.", ""),
    ("numbers", "The year is 2026 and the temperature is 23.5 degrees.", ""),
    ("technical", "The API endpoint is /api/tts/synthesize with content type application/json.", ""),
    (
        "long",
        "Ziomek is a humanize AI project that combines text-to-speech, "
        "speech-to-text, and avatar rendering into a single local-first "
        "application. It is designed to be fully offline and privacy-friendly.",
        "",
    ),
    (
        "long",
        # Public domain, read through the mirror gutenberg.pglaf.org because gutenberg.org answers
        # 503. This is the longest line here on purpose: at one minute forty-five seconds of speech
        # it passes the first window a listener works in.
        "It was thus that she opened her prison and escaped--escaped in the spirit: at least so it "
        "seems to me, ere my meditation closes. That she escapes in the body--I cannot perceive "
        "that. She struck, by chance, the switch that released the door, and the rush of foul air "
        "on her skin, the loud throbbing whispers in her ears, told her that she was facing the "
        "tunnel again, and that tremendous platform on which she had seen men fighting. They were "
        "not fighting now. Only the whispers remained, and the little whimpering groans. They were "
        "dying by hundreds out in the dark. She burst into tears. Tears answered her. They wept for "
        "humanity, those two, not for themselves. They could not bear that this should be the end. "
        "Ere silence was completed their hearts were opened, and they knew what had been important "
        "on the earth. Man, the flower of all flesh, the noblest of all creatures visible, man who "
        "had once made god in his image, and had mirrored his strength on the constellations, "
        "beautiful naked man was dying, strangled in the garments that he had woven. Century after "
        "century had he toiled, and here was his reward. Truly the garment had seemed heavenly at "
        "first, shot with the colours of culture, sewn with the threads of self-denial. And "
        "heavenly it had been so long as it was a garment and no more, so long as man could shed it "
        "at will and live by the essence that is his soul, and the essence, equally divine, that is "
        "his body. The sin against the body--it was for that they wept in chief; the centuries of "
        "wrong against the muscles and the nerves, and those five portals by which we can alone "
        "apprehend--glozing it over with talk of evolution, until the body was white pap, the home "
        "of ideas as colourless, last sloshy stirrings of a spirit that had grasped the stars.",
        'E. M. Forster, "The Machine Stops" (1909), Part II; Project Gutenberg ebook 72890',
    ),
]

# How many times each line is spoken for one figure. Measured: the same model answering the same
# sentence once gave lev 0.8367 (heard back as "Mick") and 0.9020 (heard back as "Zayamik") on two
# runs, while the gap between two Pocket TTS models on that sentence was 0.96 against 0.90. One take
# is therefore worth less than the difference a person is here to read, so each line is taken again.
SAMPLES_PER_LINE: int = 3

# What a measurement works over when it is not told. Stated once so the tool's own parser and a caller in
# code cannot drift into measuring two different things under one command.
DEFAULT_VOICES: list[str] = ["cosette", "default"]
DEFAULT_CATEGORIES: list[str] = list(dict.fromkeys(name for name, _, _ in SAMPLE_TEXTS))

# Default STT models
DEFAULT_MODELS: list[str] = [
    "tiny",
    "tiny.en",
    "base",
    "base.en",
    "small",
    "small.en",
]


def levenshtein_ratio(s1: str, s2: str) -> float:
    """Calculate Levenshtein similarity ratio (0.0–1.0)."""
    if not s1 and not s2:
        return 1.0
    if not s1 or not s2:
        return 0.0

    # Use dynamic programming for edit distance
    rows = len(s1) + 1
    cols = len(s2) + 1
    dp = [[0] * cols for _ in range(rows)]

    for i in range(rows):
        dp[i][0] = i
    for j in range(cols):
        dp[0][j] = j

    for col in range(1, cols):
        for row in range(1, rows):
            if s1[row - 1] == s2[col - 1]:
                cost = 0
            else:
                cost = 1
            dp[row][col] = min(
                dp[row - 1][col] + 1,  # deletion
                dp[row][col - 1] + 1,  # insertion
                dp[row - 1][col - 1] + cost,  # substitution
            )

    edit_distance = dp[rows - 1][cols - 1]
    max_len = max(len(s1), len(s2))
    return 1.0 - (edit_distance / max_len)


def word_error_rate(s1: str, s2: str) -> float:
    """Calculate Word Error Rate (0.0 = perfect, 1.0 = completely wrong)."""
    words1 = s1.lower().split()
    words2 = s2.lower().split()

    if not words1 and not words2:
        return 0.0
    if not words1 or not words2:
        return 1.0

    # Use Levenshtein on word sequences
    rows = len(words1) + 1
    cols = len(words2) + 1
    dp = [[0] * cols for _ in range(rows)]

    for i in range(rows):
        dp[i][0] = i
    for j in range(cols):
        dp[0][j] = j

    for col in range(1, cols):
        for row in range(1, rows):
            if words1[row - 1] == words2[col - 1]:
                cost = 0
            else:
                cost = 1
            dp[row][col] = min(
                dp[row - 1][col] + 1,
                dp[row][col - 1] + 1,
                dp[row - 1][col - 1] + cost,
            )

    edit_distance = dp[rows - 1][cols - 1]
    return edit_distance / len(words1)


def _spoken_nothing(instance: SpeechInstance, voice: str) -> dict[str, Any]:
    """A line saying this model spoke nothing, so a model that could not come up still shows in the report."""
    return {
        "voice": voice,
        "tts_model": instance.key,
        "spoke": False,
        "wav": "",
        "stt_model": "",
        "category": "",
        "text": "",
        "source": "",
        "transcribed": "",
        "iteration": 0,
        "duration_s": 0.0,
        "gen_time_ms": 0.0,
        "levenshtein": 0.0,
        "wer": 0.0,
    }


def _run_accuracy(
    instance: SpeechInstance,
    voice_cache,
    stt_engine,
    voice: str,
    stt_model: str,
    categories: list[tuple[str, str, str]],
    iterations: int,
    output_dir: str | None = None,
) -> list[dict[str, Any]]:
    """Run accuracy test for a single voice and STT model across categories."""
    results: list[dict[str, Any]] = []

    for cat_name, text, source in categories:
        for i in range(iterations):
            voice_state = voice_cache.load_voice(voice)

            if not instance.ready:
                logger.warning("Model %s is not ready, skipping", instance.key)
                continue

            # Generate WAV
            start = time.perf_counter()
            audio_tensor = instance.speak(voice_state, text)
            gen_time_ms = (time.perf_counter() - start) * 1000

            if isinstance(audio_tensor, torch.Tensor):
                audio_np = audio_tensor.detach().cpu().numpy()
            else:
                audio_np = np.array(audio_tensor)

            sample_rate = instance.sample_rate
            duration = len(audio_np) / sample_rate if hasattr(audio_np, "__len__") else 0

            # Save WAV
            wav_path = None
            if output_dir:
                # The model is part of the name, because two models speaking the same words into one
                # directory would otherwise write over each other's audio.
                stem = instance.key.replace("/", "_")
                wav_path = Path(output_dir) / f"{stem}_{voice}_{cat_name}_{stt_model}_{i + 1:02d}.wav"
                wavfile.write(wav_path, sample_rate, audio_np)

            # Transcribe back
            if stt_engine is None:
                # Nobody heard this, so there are no words to compare against. The row is kept and marked
                # unheard: an empty transcription would be read later as a speech model getting every word
                # wrong, and a figure needs two sides.
                results.append(
                    {
                        "voice": voice,
                        "tts_model": instance.key,
                        "spoke": True,
                        "wav": str(wav_path) if wav_path else "",
                        "stt_model": stt_model,
                        "category": cat_name,
                        "text": text,
                        "source": source,
                        "iteration": i + 1,
                        "duration_s": round(duration, 3),
                        "gen_time_ms": round(gen_time_ms, 1),
                        "unheard": True,
                    }
                )
                continue

            if len(audio_np) > 0:
                # Pass the float array directly — _decode_audio scales it to the
                # int16 range; casting to int16 here would truncate quiet audio
                # to silence and produce empty transcriptions.
                stt_result = stt_engine.transcribe_chunk(audio_np, sample_rate)
                transcribed = stt_result.text
            else:
                transcribed = ""

            # Calculate similarity
            lev_ratio = levenshtein_ratio(text, transcribed)
            wer = word_error_rate(text, transcribed)

            results.append(
                {
                    "voice": voice,
                    "tts_model": instance.key,
                    "spoke": True,
                    "wav": str(wav_path) if wav_path else "",
                    "stt_model": stt_model,
                    "category": cat_name,
                    "text": text,
                    "source": source,
                    "transcribed": transcribed,
                    "iteration": i + 1,
                    "duration_s": round(duration, 3),
                    "gen_time_ms": round(gen_time_ms, 1),
                    "levenshtein": round(lev_ratio, 4),
                    "wer": round(wer, 4),
                }
            )

            logger.debug(
                "  voice=%s model=%s cat=%s lev=%.4f wer=%.4f gen=%.1fms",
                voice,
                stt_model,
                cat_name,
                lev_ratio,
                wer,
                gen_time_ms,
            )

    return results


def _refused_voice_rows(refused: dict[tuple[str, str], str], heard_anything: bool) -> list[dict[str, str]]:
    """The lines saying which voices were asked for and never spoke.

    Each line names both the family and the voice, because a family which spoke with another voice is not
    itself a failure and a reader cannot tell which of the voices it was asked for never spoke. A voice which
    errored because no listener came up is not named at all: the run already states that nothing was heard,
    and repeating it per voice would read as several failures where one thing was missing.
    """
    if not heard_anything:
        return []
    return [
        {"tts_model": key, "voice": voice, "state": "failed", "detail": reason}
        for (key, voice), reason in refused.items()
    ]


def _print_summary(results: list[dict[str, Any]]) -> None:
    """Print a summary table to stdout."""
    print("\n" + "=" * 80)
    print("TTS Accuracy Round-Trip Summary")
    print("=" * 80)

    # Group by speech model + voice + hearing model. The speech model leads the name because the
    # figures for two speech models answering the same words are the whole reason to measure two.
    groups: dict[str, list[dict[str, Any]]] = {}
    for r in results:
        key = f"{r['tts_model']} -> {r['voice']}/{r['stt_model']}"
        groups.setdefault(key, []).append(r)

    for key in sorted(groups):
        group = groups[key]
        levs = [r["levenshtein"] for r in group]
        wers = [r["wer"] for r in group]
        cats = sorted(set(r["category"] for r in group))

        print(f"\n  {key}:")
        print(f"    Total generations: {len(group)}")

        for cat in cats:
            cat_results = [r for r in group if r["category"] == cat]
            # A category can hold more than one line (the `long` one holds a 61-word line and a
            # 322-word line), and their figures are the point of measuring both, so each line here
            # keeps its own figure instead of joining its category's mean. Lines are taken in the
            # order they were run, so the first printed is the first spoken.
            texts: list[str] = []
            for r in cat_results:
                if r["text"] not in texts:
                    texts.append(r["text"])
            several = len(texts) > 1
            for index, text in enumerate(texts, start=1):
                line_results = [r for r in cat_results if r["text"] == text]
                line_levs = [r["levenshtein"] for r in line_results]
                line_wers = [r["wer"] for r in line_results]
                label = f"{cat} {index}" if several else cat
                display_text = text[:80] + "..." if len(text) > 80 else text
                print(
                    f"      {label:12s}  lev={statistics.mean(line_levs):.4f}  "
                    f"wer={statistics.mean(line_wers):.4f}  ({len(line_results)} samples)\n"
                    f"      {'text:':12s} {display_text}"
                )

        print(f"      {'overall':12s}  lev={statistics.mean(levs):.4f}  wer={statistics.mean(wers):.4f}")

    print("\n" + "=" * 80)


def main(  # noqa: PLR0915 (complex function — benchmark runner)
    voices: list[str] | None = None,
    stt_models: list[str] | None = None,
    categories: list[str] | None = None,
    iterations: int | None = None,
    output: str | None = None,
    output_dir: str | None = None,
    store: bool = False,
    store_dir: str = "benchmarks",
    log_level: str = "INFO",
    tts_models: list[str] | str | None = None,
    cache_dir: str | None = None,
) -> list[dict[str, Any]]:
    import sys

    # If called from CLI (no args provided), parse from command line
    if voices is None:
        parser = argparse.ArgumentParser(description="ziomek TTS accuracy test")
        parser.add_argument(
            "--voices",
            nargs="+",
            default=list(DEFAULT_VOICES),
            help="Voices to test",
        )
        parser.add_argument(
            "--tts-models",
            nargs="+",
            default=None,
            help="TTS models to measure, asked of the engine by name, several separated by commas "
            "(ziomek --list-tts-models)",
        )
        parser.add_argument(
            "--cache-dir",
            type=str,
            default=None,
            help="Directory holding the model weights this measurement asks for, where a family that "
            "speaks from files on disk keeps them",
        )
        parser.add_argument(
            "--stt-models",
            nargs="+",
            default=DEFAULT_MODELS,
            help="STT models to test (default: all)",
        )
        parser.add_argument(
            "--categories",
            nargs="+",
            default=list(DEFAULT_CATEGORIES),
            help="Categories to test",
        )
        parser.add_argument(
            "--iterations",
            type=int,
            default=SAMPLES_PER_LINE,
            help=f"Samples per category per voice (default: {SAMPLES_PER_LINE})",
        )
        parser.add_argument(
            "--output",
            type=str,
            default=None,
            help="CSV output file path",
        )
        parser.add_argument(
            "--output-dir",
            type=str,
            default=None,
            help="Directory to save WAV files",
        )
        parser.add_argument(
            "--store",
            action="store_true",
            help="Save benchmark results to store.py",
        )
        parser.add_argument(
            "--store-dir",
            type=str,
            default="benchmarks",
            help="Benchmark store directory (default: benchmarks)",
        )
        parser.add_argument(
            "--log-level",
            default="INFO",
            help="Log level",
        )
        args = parser.parse_args()

        voices = args.voices
        stt_models = args.stt_models
        categories = args.categories
        iterations = args.iterations
        output = args.output
        output_dir = args.output_dir
        store = args.store
        store_dir = args.store_dir
        log_level = args.log_level
        tts_models = args.tts_models
        cache_dir = args.cache_dir

    # Whatever a caller left out is stated here, for both paths. Filling these in only along the path which
    # parses a command line left a call made from code asking the measurement to work over nothing at all,
    # dying at `set(None)` after it had already started bringing models up.
    if voices is None:
        voices = list(DEFAULT_VOICES)
    if stt_models is None:
        stt_models = list(DEFAULT_MODELS)
    if categories is None:
        categories = list(DEFAULT_CATEGORIES)
    if iterations is None:
        iterations = SAMPLES_PER_LINE

    logging.basicConfig(
        level=getattr(logging, log_level, logging.INFO),
        format="%(message)s",
    )

    # Filter categories
    cat_names = set(categories)
    filtered_texts = [(n, t, s) for n, t, s in SAMPLE_TEXTS if n in cat_names]

    from ziomek.config import named_tts_models

    named_speech_models = named_tts_models(tts_models)

    print(f"Voices: {', '.join(voices)}")
    print(f"TTS models: {', '.join(named_speech_models) if named_speech_models else 'the engine default'}")
    print(f"STT models: {', '.join(stt_models)}")
    print(f"Categories: {', '.join(categories)}")
    print(f"Iterations: {iterations}")
    if cache_dir:
        print(f"Cache directory: {cache_dir}")
    if output_dir:
        Path(output_dir).mkdir(parents=True, exist_ok=True)
        print(f"WAV output directory: {output_dir}")
    print()

    # The models this benchmark was asked for, brought up here rather than by a running app, since a
    # person runs this tool directly and it may name several at once on purpose. Where the weights are
    # held has to be said here: this tool reads no settings and no environment, and a family which
    # speaks from files on disk asks for that directory or reports that it has none.
    speech, _ = build_speech(models=named_speech_models, allow_several=True, cache_dir=cache_dir)
    for problem in speech.bring_up():
        logger.warning("A model named for the benchmark could not be spoken with: %s", problem)

    stt_engine = None
    # A listener which never came up is remembered rather than dropped: every model can be ready and still
    # measure nothing, and a kept run has to be able to say that the hearing never happened.
    listener_failure = ""
    try:
        from ziomek.stt import STTEngine

        stt_engine = STTEngine()
        problem = stt_engine.start_from_file()
        if problem:
            # The start warned and continued, so the object exists while no listener was built behind it. Left
            # alone, every speaking below would ask that absent listener to switch models and the run would
            # announce the same missing package once per model named.
            raise RuntimeError(problem)
    except Exception as e:
        logger.warning("STT engine failed to start: %s — running TTS-only mode", e)
        listener_failure = str(e)
        # Dropped rather than kept: the loops below ask a listener to switch models whenever one is present,
        # and an object which never built one is not a listener.
        stt_engine = None

    all_results: list[dict[str, Any]] = []
    # A voice which refused to speak, in its own words, keyed by the family and voice it was asked of. A
    # family which spoke with another voice still measured something, so the run as a whole is not marked;
    # without this the kept run would read as though only the voices which worked had been asked for.
    refused_voices: dict[tuple[str, str], str] = {}

    for instance in speech.instances:
        voice_cache = speech.cache_of(instance)
        for voice in voices:
            if not instance.ready:
                # A model which cannot speak is stated as such rather than dropped, so a run which named
                # five models and spoke with three says which two failed.
                all_results.append(_spoken_nothing(instance, voice))
                print(f"Nothing measured through {instance.key}: {instance.state}")
                continue
            for stt_model in stt_models:
                if stt_engine:
                    stt_engine.reconfigure("faster_whisper", stt_model)

                print(f"Testing tts_model={instance.key} voice={voice} stt_model={stt_model}")
                try:
                    results = _run_accuracy(
                        instance,
                        voice_cache,
                        stt_engine,
                        voice,
                        stt_model,
                        filtered_texts,
                        iterations,
                        output_dir,
                    )
                    all_results.extend(results)
                except Exception as e:
                    logger.warning(
                        "tts_model=%s voice=%s model=%s failed: %s",
                        instance.key,
                        voice,
                        stt_model,
                        e,
                    )
                    # The reason is kept once per family and voice. The refusal comes from the voice, not
                    # from the hearing model, so writing it again under each listener would read as several
                    # failures where one voice refused.
                    refused_voices.setdefault((instance.key, voice), str(e))

    if stt_engine:
        stt_engine.shutdown()

    # A model which spoke nothing has nothing to average over, so it is not counted in the summary -- and
    # neither is audio nobody heard, since a speaking with no listener has one side of the comparison only.
    measured_rows = [row for row in all_results if row["spoke"] and not row.get("unheard")]
    _print_summary(measured_rows)

    unheard_rows = [row for row in all_results if row.get("unheard")]
    if unheard_rows:
        where = f" into {output_dir}" if output_dir else ""
        print(
            f"{len(unheard_rows)} speakings were made and written{where}, "
            "with nothing heard to compare the words against"
        )

    refused_rows = _refused_voice_rows(refused_voices, not listener_failure)
    # A voice which refused is stated where a person watching the run will see it, since the console was the
    # only place it appeared before and nobody reads a log level to learn that a combination never ran.
    for row in refused_rows:
        print(f"nothing spoken with voice {row['voice']} through {row['tts_model']}: {row['detail']}")

    # Write CSV
    csv_path = output or "tts_accuracy.csv"
    fieldnames = [
        "voice",
        "tts_model",
        "spoke",
        "wav",
        "stt_model",
        "category",
        "text",
        "source",
        "transcribed",
        "iteration",
        "duration_s",
        "gen_time_ms",
        "levenshtein",
        "wer",
        "unheard",
    ]
    with open(csv_path, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(all_results)
    print(f"\nCSV report written to: {csv_path}")

    # Save to benchmark store
    if store:
        from ziomek.benchmark.store import create_run, save_run

        # The models and voices behind the rows which were spoken. A kept run has to say what made its
        # audio: two speech models measured in one run land in one list otherwise, and a figure read back
        # later belongs to neither of them.
        # Audio made while nothing was hearing it is not a measurement, so it is not stored as a figure; a
        # kept run whose rows carry no scores reads as a broken run to whoever opens it later.
        spoke_rows = [r for r in all_results if r["spoke"] and not r.get("unheard")]
        answered_stt_models = sorted({r["stt_model"] for r in spoke_rows})
        answered_speech_models = sorted({r["tts_model"] for r in spoke_rows})
        tts_voices = sorted({r["voice"] for r in spoke_rows})

        # What was asked, which is not always what answered, and what stood in the way. A run with no
        # figures is kept anyway, since the store is what a reader holds; without these two fields it
        # would look as though no measurement had been attempted.
        asked_speech_models = list(named_speech_models) or sorted(instance.key for instance in speech.instances)
        not_measured: list[dict[str, str]] = [
            {"tts_model": instance.key, "state": instance.state, "detail": instance.detail}
            for instance in speech.instances
            if not any(row["tts_model"] == instance.key and row["spoke"] for row in all_results)
        ]
        if listener_failure:
            not_measured.append({"listener": listener_failure, "state": "failed", "detail": listener_failure})
        not_measured.extend(refused_rows)

        run = create_run(
            results=[
                {
                    "model": r["stt_model"],
                    "tts_model": r["tts_model"],
                    "voice": r["voice"],
                    "category": r["category"],
                    "levenshtein": r["levenshtein"],
                    "wer": r["wer"],
                }
                for r in spoke_rows
            ],
            tts_models=answered_speech_models,
            stt_models=answered_stt_models,
            tts_voices=tts_voices,
            speech_models_asked=asked_speech_models,
            not_measured=not_measured,
        )
        path = save_run(run, store_dir=store_dir)
        print(f"\nBenchmark result saved to: {path}")

    return all_results


if __name__ == "__main__":
    main()
