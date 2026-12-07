"""ziomek CLI — unified command-line interface.

Usage:
    ziomek                           Start ziomek server (default)
    ziomek --scaffold-config         Create default ziomek_config.yaml and exit
    ziomek benchmark list            List saved benchmark runs
    ziomek benchmark diff <A> <B>    Compare two benchmark runs
"""

import argparse
import sys
from importlib.metadata import version as get_version

from ziomek.server import run_server
from ziomek.stt import stt_installed
from ziomek.tts.engines import model_name_known_here


def serve_cmd(args):
    run_server(
        port=args.port,
        model_path=args.model_path,
        tts_model=args.tts_model,
        voice=args.voice,
        cache_dir=args.cache_dir,
        audio_backend=args.audio_backend,
        audio_device=args.audio_device,
        host=args.host,
        log_level=args.log_level,
        no_gamepad=args.no_gamepad,
        open_browser=args.browser or None,
        no_stt=args.no_stt,
        stt_engine=args.stt_engine,
        stt_model=args.stt_model,
        stt_model_dir=args.stt_model_dir,
        dev_mode=args.dev,
        verbose=args.verbose,
        no_mcp=args.no_mcp or None,
        mcp_transport="stdio" if args.mcp_stdio else None,
        mcp_port=args.mcp_port,
        mcp_config_exposed=args.mcp_config,
    )


def list_tts_models_cmd(args):
    """Print each model the families here would accept, stated as engine/model."""
    from ziomek.tts.engines import families

    pairs = [
        (family.engine, name)
        for family in families(cache_dir=getattr(args, "cache_dir", None))
        for name in family.models()
    ]
    if not pairs:
        print("no TTS engine answers any model")
        return
    for engine, name in pairs:
        print(f"{engine}/{name}")


def list_voices_cmd(args):
    """Print each voice a participant can be given, stated as voice@engine.

    What can be spoken is answered by the engine that would speak it, so nothing here holds a list of
    voices; a family that is not installed answers none. A family whose voices live as files it has not
    downloaded yet says how many are missing, and says it where a pipe asked for names will not see it.
    """
    from ziomek.tts.engines import installed_families

    for family in installed_families(cache_dir=getattr(args, "cache_dir", None)):
        voices = family.voices()
        for name in voices:
            print(f"{name}@{family.engine}")
        held_back = family.voices_still_to_fetch()
        if held_back:
            print(
                f"{family.engine}: {held_back} of its {len(voices) + held_back} voices are not on this "
                f"machine yet, and are fetched the first time one of them is spoken (or now, with "
                f"--fetch-voices)",
                file=sys.stderr,
            )


def fetch_voices_cmd(args):
    """Bring down the voices a family keeps at its repository, and say what came.

    A speaking brings the voice it needs down by itself, so a fetch is only ever an errand run in advance. What a
    family answers is stated as it was answered, because its answers mean different things (see
    `SpeechFamily.fetch_voices`): names fetched, nothing to fetch, or voices this family keeps as one bundle it
    cannot take a piece at a time — the last being a fact about how it stores its voices, not a failed ask, so it
    leaves the code alone. Only a
    family which could not comply **now** leaves a failing code: its repository would not answer, or voices would
    not come down. Voices which did arrive are still named, including the ones which arrived beside a refusal.
    """
    from ziomek.tts.engines import VoicesNotFetched, installed_families

    where = getattr(args, "cache_dir", None)
    could_not = 0
    for family in installed_families(cache_dir=where):
        try:
            fetched = family.fetch_voices(cache_dir=where)
        except VoicesNotFetched as refused:
            _state_the_voices_brought_down(family.engine, refused.fetched)
            print(f"{family.engine}: {refused.reason}")
            could_not += 1
            continue
        if fetched is None:
            print(f"{family.engine}: its voices come as one bundle file, so there is nothing to fetch here")
        else:
            _state_the_voices_brought_down(family.engine, fetched)
    return 1 if could_not else 0


def _state_the_voices_brought_down(engine: str, fetched: list[str]) -> None:
    """Say which voices are now on this machine, or that there were none to bring."""
    if not fetched:
        print(f"{engine}: nothing to fetch")
        return
    print(f"{engine}: fetched {len(fetched)} voices")
    for name in fetched:
        print(f"  {name}@{engine}")


def scaffold_cmd(args):
    from ziomek.config import Settings

    path = Settings.scaffold_config("ziomek_config.yaml")
    print(f"Config file created at {path}")


def benchmark_list_cmd(args):
    from ziomek.benchmark.store import list_runs, why_a_run_measured_nothing

    runs = list_runs(store_dir=args.store_dir)
    if not runs:
        print("No saved benchmark runs found.")
        return
    print(f"\n{'Run ID':<36} {'Timestamp':<22} {'Git Commit':<12} {'Models'}")
    print("-" * 100)
    for r in runs:
        if r.measured_nothing:
            # A run which holds no figures is named as such, because a blank field here reads like a run
            # which has not filled itself in yet.
            models_str = f"measured nothing ({why_a_run_measured_nothing(r)})"
        elif r.kind == "speed":
            # A speed run holds no word error rates and no hearing models, so a line here which copied the
            # accuracy shape would show a dash where its figures are. It states what it measured and how
            # fast the speech came out instead.
            from ziomek.benchmark.speed import realtime_factor

            factor = realtime_factor(r.results)
            pace = f"x{factor:.1f} realtime" if factor is not None else "spoke nothing"
            models_str = f"speed  {','.join(r.tts_models) or '-'}  ({pace})"
        else:
            models_str = ",".join(r.stt_models) if r.stt_models else "—"
        print(f"{r.run_id:<36} {r.timestamp:<22} {r.git_commit:<12} {models_str}")


def benchmark_diff_cmd(args):
    """Answer 1 when the store cannot answer the ask. A printed `Error: One or both runs not found` reads
    like a result to a person and like success to a script, which is the same fault the runners had.
    """
    from ziomek.benchmark.store import diff_runs, print_diff

    diff = diff_runs(args.run_a, args.run_b, store_dir=args.store_dir)
    print_diff(diff)
    return 0 if "error" not in diff else 1


def benchmark_save_cmd(args):
    """Keep a run whose figures were made elsewhere, from the file which holds them."""
    import json

    from ziomek.benchmark.store import KIND_WORDS, create_run, save_run

    try:
        with open(args.file, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        # Said rather than raised, as the entry point which used to own this did: someone holding a file of
        # figures wants to know what is wrong with the file, not to read a traceback of it.
        print(f"Error reading {args.file}: {exc}")
        # Said rather than raised, as the entry point which used to own this did. It still failed, and a
        # script asking for figures to be kept has to be told that none were.
        return 1

    run = create_run(
        results=data.get("results", []),
        tts_models=args.tts_models,
        stt_models=args.stt_models,
        stt_engines=args.stt_engines,
        tts_voices=args.voices,
        # The kind word is turned into the store's own spelling here, so a run written from a file and one made
        # by a runner are the same kind of run and can be measured against each other.
        kind=KIND_WORDS.get(getattr(args, "kind", None) or "", ""),
    )
    path = save_run(run, store_dir=args.store_dir)
    print(f"Saved: {path}")


def _a_measurement_was_made(answered) -> int:
    """The code a shell is left with after a benchmark was asked for.

    Zero when figures came out, one when they did not. The reason is printed for a person to read, but a
    script which asked for figures has to be told whether any came, and a measurement which spoke nothing --
    a voice word the family does not hold, weights missing where the family looks, a listener which never
    came up -- has until now answered zero like any other run. A request turned away by the parser keeps
    answering argparse's own two, which is a different fault and stays distinct.
    """
    if answered is None:
        # Nothing was attempted: the ask named no voice to speak with.
        return 1
    return 0 if answered else 1


def _the_code_of_a_round_trip(answered) -> int:
    """The code of an accuracy run, where audio nobody heard is not a figure.

    Such audio is kept, because it is what someone would listen to when a listener fails; it is still only
    one side of the comparison the command was asked for, so it cannot carry the verdict. The speed command
    counts speakings, since cost is what it promises, and here the round trip is.
    """
    return _a_measurement_was_made([row for row in (answered or []) if not row.get("unheard")])


def _the_code_of_a_model_word_that_names_nothing_here(models: list[str]) -> int | None:
    """None when every word names something this app answers; two when one of them does not, said aloud.

    The check happens here because both speech runners load before they report. Measured through
    `ziomek benchmark run speed` before it existed: asking for `kokoro_onnx/` (a family stated, no model in
    it) cost 2.98 s and answered exit 1 with `not measured kokoro_onnx: kokoro_onnx did not come ready`, and
    `notanengine/x` cost 2.60 s before saying the engine was unknown — both of which the word itself states,
    in microseconds (measured: 0.00 ms and 0.01 ms through `model_name_known_here`, the same check the app
    path makes). A **bare** word is left alone here: telling a typo from a real model name would mean asking
    every family what it holds, which measured 1.9 s of import for Pocket TTS alone — as much as simply trying
    it — and would refuse names a family can speak but does not list.
    """
    for word in models:
        try:
            model_name_known_here(word)
        except ValueError as refused:
            print(f"nothing was measured, because the ask was wrong: {refused}", file=sys.stderr)
            return 2
    return None


def _the_code_of_a_listener_word_that_names_nothing_here(models: list[str]) -> int | None:
    """None when every word names a listener this machine can raise; two when one of them does not, said aloud.

    The speech side got this check in `e9110e60` and the listener side did not, so a mistyped word reached
    the engine late: `ziomek benchmark run tts ... --stt-models nonsense` spoke for real (`Generated: 2000 ms
    of audio in 187 ms so 10.70x faster than real-time`), wrote its CSV, heard nothing, and still answered 0.
    The engine's own table is consulted rather than a list kept here, because a size word and a Hub model id
    are both legitimate and only the engine knows which is which -- which also means a size added upstream
    needs no change on our side.
    """
    from ziomek.stt import listener_model_known_here

    for word in models or []:
        try:
            listener_model_known_here(word)
        except ValueError as refused:
            print(f"nothing was measured, because the ask was wrong: {refused}", file=sys.stderr)
            return 2
    return None


def benchmark_run_cmd(args):
    """Run a benchmark (TTS accuracy, STT quality, or what speaking costs)."""
    if args.benchmark_type == "tts":
        # Run TTS accuracy benchmark
        from ziomek.config import named_tts_models
        from ziomek.tts.accuracy import main as accuracy_main

        asked_for = named_tts_models(args.tts_models)
        refused = _the_code_of_a_model_word_that_names_nothing_here(asked_for)
        if refused is not None:
            return refused
        refused = _the_code_of_a_listener_word_that_names_nothing_here(args.stt_models)
        if refused is not None:
            return refused

        heard = accuracy_main(
            voices=args.voices,
            stt_models=args.stt_models,
            tts_models=asked_for,
            categories=args.categories,
            iterations=args.iterations,
            output=args.output,
            output_dir=args.output_dir,
            store=args.store,
            store_dir=args.store_dir,
            log_level=args.log_level,
            cache_dir=args.cache_dir,
        )
        return _the_code_of_a_round_trip(heard)
    elif args.benchmark_type == "stt":
        # Run STT quality benchmark
        from ziomek.stt.benchmark import main as stt_benchmark_main

        refused = _the_code_of_a_listener_word_that_names_nothing_here(args.stt_models)
        if refused is not None:
            return refused

        answered = stt_benchmark_main(
            engines=args.engines,
            voices=args.voices,
            models=args.stt_models,
            categories=args.categories,
            iterations=args.iterations,
            output_dir=args.output_dir,
            store=args.store,
            store_dir=args.store_dir,
            log_level=args.log_level,
        )
        return _a_measurement_was_made(answered)
    elif args.benchmark_type == "speed":
        # Speak the lines and time them; no listener is involved either way.
        from ziomek.benchmark.speed import main as speed_main
        from ziomek.config import named_tts_models

        asked_for = named_tts_models(args.tts_models)
        refused = _the_code_of_a_model_word_that_names_nothing_here(asked_for)
        if refused is not None:
            return refused

        outcome = speed_main(
            models=asked_for,
            voices=args.voices,
            categories=args.categories,
            iterations=args.iterations,
            cache_dir=args.cache_dir,
            store=args.store,
            store_dir=args.store_dir,
            log_level=args.log_level,
        )
        return _a_measurement_was_made(outcome.rows if outcome is not None else None)
    else:
        args.benchmark_parser.print_help()
        return 0


def benchmark_cmd(args):
    """Handle benchmark subcommands."""
    if args.benchmark_subcommand == "list":
        return benchmark_list_cmd(args) or 0
    elif args.benchmark_subcommand == "diff":
        return benchmark_diff_cmd(args) or 0
    elif args.benchmark_subcommand == "save":
        return benchmark_save_cmd(args) or 0
    elif args.benchmark_subcommand == "run":
        return benchmark_run_cmd(args) or 0
    else:
        # No subcommand — print help for the benchmark parser
        print("Usage: ziomek benchmark {list,diff,save,run} [options]")
        print()
        print("Benchmark management commands:")
        print("  list    List saved benchmark runs")
        print("  diff    Compare two benchmark runs")
        print("  save    Keep a run whose figures were made elsewhere, from the file holding them")
        print("  run     Run a benchmark (TTS accuracy, STT quality, or what speaking costs)")


def main():
    parser = argparse.ArgumentParser(prog="ziomek", description="Humanize AI backend")
    parser.add_argument("--version", action="version", version=f"%(prog)s {get_version('ziomek')}")

    # Server args
    parser.add_argument("--port", type=int, default=None, help="Port (default: 5004)")
    parser.add_argument("--model-path", type=str, default=None, help="Path to TTS model")
    parser.add_argument(
        "--tts-model",
        type=str,
        default=None,
        help="Model the TTS engine is asked for by name (state this or --model-path, not both)",
    )
    parser.add_argument(
        "--list-tts-models",
        action="store_true",
        help="Print the models the TTS engine answers and exit",
    )
    parser.add_argument(
        "--list-tts-voices",
        "--list-voices",
        dest="list_tts_voices",
        action="store_true",
        help="Print the voices a participant can be given, stated as voice@engine, and exit",
    )
    parser.add_argument(
        "--fetch-voices",
        dest="fetch_voices",
        action="store_true",
        help="Bring down the voices a family keeps at its repository, and exit (a speaking fetches "
        "the voice it needs by itself, so this is only to pay for them once, in advance)",
    )
    parser.add_argument("--voice", type=str, default="default", help="Voice to use (default: default)")
    parser.add_argument("--cache-dir", type=str, default=None, help="Cache directory for TTS")
    parser.add_argument(
        "--audio-backend",
        type=str,
        default=None,
        help="Audio playback backend (sounddevice, raw_stream, raw_stream_overlap, pygame, pyaudio, playsound, noop)",
    )
    parser.add_argument("--audio-device", type=str, default=None, help="Audio device index, name, or 'default'")
    parser.add_argument("--host", type=str, default=None, help="Host to bind (default: localhost)")
    parser.add_argument(
        "--log-level",
        type=str,
        default="INFO",
        help="Log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)",
    )

    # Client/feature flags
    parser.add_argument("--no-gamepad", action="store_true", help="Do not poll gamepad buttons")
    parser.add_argument(
        "--browser",
        action="store_true",
        help="Open the served page in the browser once the server has started",
    )

    # STT args
    parser.add_argument("--no-stt", action="store_true", help="Do not start the STT engine")
    parser.add_argument(
        "--stt-engine",
        type=str,
        default=None,
        help="STT engine (faster_whisper)",
    )
    parser.add_argument(
        "--stt-model",
        type=str,
        default=None,
        help="STT model (tiny, base, small, medium)",
    )
    parser.add_argument(
        "--stt-model-dir",
        type=str,
        default=None,
        help="STT model download directory",
    )

    # Debug flags
    parser.add_argument(
        "--dev",
        action="store_true",
        help="Enable debug mode: debug endpoints (/api/debug/*) and debug page (/debug)",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose logging (DEBUG level)",
    )
    parser.add_argument(
        "--mcp-stdio",
        action="store_true",
        help="Serve the tools over stdio instead of the transport taken by default",
    )
    parser.add_argument(
        "--no-mcp",
        action="store_true",
        help="Do not serve the tools (they are served unless this is set)",
    )
    parser.add_argument(
        "--mcp-port",
        type=int,
        default=None,
        help="MCP HTTP server port (default: same as main server port)",
    )
    parser.add_argument(
        "--mcp-config",
        action="store_true",
        help="Expose full config via MCP (default: read-only)",
    )

    # Config
    parser.add_argument(
        "--scaffold-config",
        action="store_true",
        help="Create a default ziomek_config.yaml and exit",
    )

    # Benchmark subcommands
    benchmark_parser = parser.add_subparsers(dest="benchmark_command")

    benchmark_main = benchmark_parser.add_parser(
        "benchmark",
        help="Benchmark management",
    )
    benchmark_sub = benchmark_main.add_subparsers(dest="benchmark_subcommand")

    benchmark_list_parser = benchmark_sub.add_parser(
        "list",
        help="List saved benchmark runs",
    )
    benchmark_list_parser.add_argument(
        "--store-dir",
        default="benchmarks",
        help="Benchmark store directory",
    )
    benchmark_list_parser.set_defaults(func=benchmark_list_cmd)

    benchmark_diff_parser = benchmark_sub.add_parser(
        "diff",
        help="Compare two benchmark runs",
    )
    benchmark_diff_parser.add_argument("run_a", help="First run ID")
    benchmark_diff_parser.add_argument("run_b", help="Second run ID")
    benchmark_diff_parser.add_argument(
        "--store-dir",
        default="benchmarks",
        help="Benchmark store directory",
    )
    benchmark_diff_parser.set_defaults(func=benchmark_diff_cmd)

    from ziomek.benchmark.store import KIND_WORDS

    benchmark_save_parser = benchmark_sub.add_parser(
        "save",
        help="Keep a run whose figures were made elsewhere, from the file holding them",
    )
    benchmark_save_parser.add_argument("file", help="JSON file holding the results to keep")
    benchmark_save_parser.add_argument(
        "--kind",
        choices=sorted(KIND_WORDS),
        required=True,
        help="What the figures measure: an accuracy run compares words, a speed run costs time",
    )
    benchmark_save_parser.add_argument(
        "--tts-models", nargs="+", default=None, help="Models which spoke the words these figures compare"
    )
    benchmark_save_parser.add_argument(
        "--stt-models", nargs="+", default=None, help="Models which heard the words these figures compare"
    )
    benchmark_save_parser.add_argument("--stt-engines", nargs="+", default=None, help="Engines which heard")
    benchmark_save_parser.add_argument("--voices", nargs="+", default=None, help="Voices which spoke")
    benchmark_save_parser.add_argument(
        "--store-dir",
        default="benchmarks",
        help="Benchmark store directory",
    )
    benchmark_save_parser.set_defaults(func=benchmark_save_cmd)

    # Run benchmark subcommand
    benchmark_run_parser = benchmark_sub.add_parser(
        "run",
        help="Run a benchmark (TTS accuracy, STT quality, or what speaking costs)",
    )
    benchmark_run_parser.set_defaults(benchmark_parser=benchmark_run_parser)
    benchmark_run_sub = benchmark_run_parser.add_subparsers(dest="benchmark_type")

    # TTS accuracy benchmark
    tts_parser = benchmark_run_sub.add_parser(
        "tts",
        help="Run TTS accuracy benchmark",
    )
    tts_parser.add_argument(
        "--voices",
        nargs="+",
        default=["cosette", "default"],
        help="Voices to test",
    )
    tts_parser.add_argument(
        "--stt-models",
        nargs="+",
        default=["tiny", "tiny.en", "base", "base.en", "small", "small.en"],
        help="STT models to test",
    )
    tts_parser.add_argument(
        "--categories",
        nargs="+",
        default=["simple", "complex", "names", "numbers", "technical", "long"],
        help="Categories to test",
    )
    tts_parser.add_argument(
        "--iterations",
        type=int,
        default=1,
        help="Iterations per category per voice",
    )
    tts_parser.add_argument(
        "--output",
        type=str,
        default=None,
        help="CSV output file path",
    )
    tts_parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Directory to save WAV files",
    )
    tts_parser.add_argument(
        "--store",
        action="store_true",
        help="Save benchmark results to store",
    )
    tts_parser.add_argument(
        "--store-dir",
        type=str,
        default="benchmarks",
        help="Benchmark store directory",
    )
    tts_parser.add_argument(
        "--log-level",
        default="INFO",
        help="Log level",
    )
    tts_parser.add_argument(
        "--tts-models",
        nargs="+",
        default=None,
        help="TTS models to measure, asked of the engine by name; several separated by commas "
        "(ziomek --list-tts-models)",
    )
    tts_parser.add_argument(
        "--cache-dir",
        type=str,
        default=None,
        help="Directory holding the model weights this measurement asks for, where a family that speaks "
        "from files on disk keeps them",
    )
    tts_parser.set_defaults(func=benchmark_run_cmd)

    # Speaking speed: no transcription, no listener, and no accuracy claim in the figures.
    speed_parser = benchmark_run_sub.add_parser(
        "speed",
        help="Measure what speaking costs, with no listener",
    )
    speed_parser.add_argument(
        "--tts-models",
        nargs="+",
        required=True,
        help="Models to speak with, asked of the engine by name; several separated by commas "
        "(ziomek --list-tts-models)",
    )
    speed_parser.add_argument(
        "--voices",
        nargs="+",
        required=True,
        help="Voices to speak with, held by the family named beside each model (ziomek --list-tts-voices)",
    )
    speed_parser.add_argument(
        "--categories",
        nargs="+",
        default=None,
        help="Categories to speak, all of them when none are named (simple complex names numbers technical long)",
    )
    speed_parser.add_argument(
        "--iterations",
        type=int,
        default=3,
        help="Speakings per line, the first of which pays for holding a voice in memory",
    )
    speed_parser.add_argument(
        "--cache-dir",
        type=str,
        default=None,
        help="Directory holding the model weights this measurement asks for, where a family that speaks "
        "from files on disk keeps them",
    )
    speed_parser.add_argument(
        "--store",
        action="store_true",
        help="Save the speakings to the run store, as a speed run",
    )
    speed_parser.add_argument(
        "--store-dir",
        type=str,
        default="benchmarks",
        help="Benchmark store directory",
    )
    speed_parser.add_argument(
        "--log-level",
        default="INFO",
        help="Log level",
    )
    speed_parser.set_defaults(func=benchmark_run_cmd)

    # STT quality benchmark
    stt_parser = benchmark_run_sub.add_parser(
        "stt",
        help="Run STT quality benchmark",
    )
    stt_parser.add_argument(
        "--engines",
        nargs="+",
        default=["faster_whisper"],
        help="STT engines to test",
    )
    stt_parser.add_argument(
        "--voices",
        nargs="+",
        default=["cosette", "default"],
        help="Voices to test",
    )
    stt_parser.add_argument(
        "--stt-models",
        nargs="+",
        default=["tiny", "tiny.en", "base", "base.en", "small", "small.en"],
        help="STT models to test",
    )
    stt_parser.add_argument(
        "--categories",
        nargs="+",
        default=["simple", "complex", "names", "numbers", "technical", "long"],
        help="Categories to test",
    )
    stt_parser.add_argument(
        "--iterations",
        type=int,
        default=1,
        help="Iterations per category per voice",
    )
    stt_parser.add_argument(
        "--output-dir",
        type=str,
        default=None,
        help="Directory to save CSV/JSON output",
    )
    stt_parser.add_argument(
        "--store",
        action="store_true",
        help="Save benchmark results to store",
    )
    stt_parser.add_argument(
        "--store-dir",
        type=str,
        default="benchmarks",
        help="Benchmark store directory",
    )
    stt_parser.add_argument(
        "--log-level",
        default="INFO",
        help="Log level",
    )
    stt_parser.set_defaults(func=benchmark_run_cmd)

    args = parser.parse_args()

    # Option 3: warn and continue — the command which asked for hearing runs without it.
    if not args.no_stt and not stt_installed() and _the_hearing_is_asked_for(args):
        print(
            'Warning: STT support requires the "stt" extra, which is not installed. '
            'Install it with: uv pip install "ziomek[stt]" — STT will be disabled for this run.',
            file=sys.stderr,
        )

    # A model named and a file named are two answers to one question, so nothing starts that
    # would have to guess which was meant.
    if args.tts_model and args.model_path:
        parser.error("--tts-model names a model and --model-path names a file; state one, not both")

    # A word before a slash states which engine is asked, so a line copied from
    # `--list-tts-models` is taken as it was printed, and a word naming another engine stops here.
    if args.tts_model:
        try:
            args.tts_model = model_name_known_here(args.tts_model)
        except ValueError as exc:
            parser.error(str(exc))

    return _the_code_of_the_command_asked_for(args)


def _the_hearing_is_asked_for(args) -> bool:
    """Whether the command which was chosen builds a listener, which is the only reason to miss the extra.

    A missing optional package is worth saying out loud to the commands which would have used it. It is not worth
    saying to `--list-tts-models`, whose answer is a list of names, nor to a speed run, which only speaks and
    times what speaking costed (`ziomek/benchmark/speed.py` builds no listener). A bare `ziomek benchmark` with
    no kind named reaches no work at all, and gets no warning either.
    """
    if args.list_tts_models or args.list_tts_voices or args.fetch_voices or args.scaffold_config:
        return False
    if args.benchmark_command == "benchmark":
        # `tts` measures what was heard and `stt` measures a listener; `speed` answers what speaking took, and
        # `list`, `diff` and `save` read what was kept, so none of them asks for a listener.
        return getattr(args, "benchmark_type", None) in ("tts", "stt")
    return True


def _the_code_of_the_command_asked_for(args) -> int:
    """What a command answers is the code the shell is left with.

    A command which printed what it was asked for answers nothing of its own, and nothing of its own is zero.
    """
    if args.list_tts_models:
        return list_tts_models_cmd(args) or 0
    if args.list_tts_voices:
        return list_voices_cmd(args) or 0
    if args.fetch_voices:
        return fetch_voices_cmd(args)
    if args.scaffold_config:
        return scaffold_cmd(args) or 0
    if args.benchmark_command == "benchmark":
        return benchmark_cmd(args) or 0
    return serve_cmd(args) or 0


if __name__ == "__main__":
    # Started as a module, as much as installed as a command, the answer a command gave is the code the
    # shell should be left with.
    sys.exit(main())
