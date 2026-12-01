"""ziomek benchmark result store — versioned history for comparing results."""

from __future__ import annotations

import json
import logging
import subprocess
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

logger = logging.getLogger(__name__)

# The word a speed run carries in its kind field. It is written here rather than imported from
# ziomek.benchmark.speed because that module already imports this one, and a round trip between them would
# end the process before either had started.
SPEED_KIND = "speed"

# The words a person may use for a kind when they write a run themselves, as from a file of figures. `accuracy`
# is stored as nothing at all, because that is how the store already spells it -- a run carrying no kind word is
# read as accuracy -- and a run which carried the word would refuse to be compared with one a runner made. The
# word is for the person writing; the spelling stays here.
KIND_WORDS = {"accuracy": "", "speed": SPEED_KIND}


@dataclass
class BenchmarkRun:
    """A single benchmark run with metadata."""

    run_id: str  # ISO timestamp
    timestamp: str  # ISO 8601
    # Library versions
    ziomek_version: str = ""
    pocket_tts_version: str = ""
    faster_whisper_version: str = ""
    realtimestt_version: str = ""
    torch_version: str = ""
    # System info
    python_version: str = ""
    platform: str = ""
    machine: str = ""
    processor: str = ""
    cpu_count: int = 0
    cpu_brand: str = ""
    os_release: str = ""
    # hostname: str = ""  # Identifiable — comment out for shared reports
    # Model info
    tts_models: list[str] = field(default_factory=list)
    stt_models: list[str] = field(default_factory=list)
    stt_engines: list[str] = field(default_factory=list)
    tts_voices: list[str] = field(default_factory=list)
    # Config flags
    stt_engine_name: str = ""
    stt_model_name: str = ""
    stt_vad_enabled: bool = False
    stt_sample_rate: int = 0
    tts_sample_rate: int = 0
    audio_backend: str = ""
    audio_device: str = ""
    audio_device_count: int = 0
    audio_default_dtype: str = ""
    # memory_total_gb: float = 0.0  # Environment detail — comment out for shared reports
    # disk_total_gb: float = 0.0  # Environment detail — comment out for shared reports
    # disk_free_gb: float = 0.0  # Environment detail — comment out for shared reports
    # Git info
    git_commit: str = ""
    git_branch: str = ""
    # Results
    results: list[dict[str, Any]] = field(default_factory=list)
    # A run states what was measured, since a figure read out of a run means nothing without knowing
    # what it was measured over. Runs written before this carry no kind and are read as accuracy.
    kind: str = ""
    # What was asked of a measurement which spoke nothing, and what came back instead. `tts_models` and
    # `stt_models` stay the models which answered, since a figure read out of a run belongs to those; the
    # words a person typed reach the file here instead, so a reader holding only the files can tell an
    # attempt from an absence.
    speech_models_asked: list[str] = field(default_factory=list)
    not_measured: list[dict[str, str]] = field(default_factory=list)

    @property
    def measured_nothing(self) -> bool:
        """Whether this run holds no figures at all."""
        return not self.results

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


def _get_git_info() -> tuple[str, str]:
    """Get current git commit and branch."""
    commit = "unknown"
    branch = "unknown"
    try:
        commit = (
            subprocess.check_output(
                ["git", "rev-parse", "--short", "HEAD"],
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )
    except (subprocess.SubprocessError, FileNotFoundError):
        pass
    try:
        branch = (
            subprocess.check_output(
                ["git", "rev-parse", "--abbrev-ref", "HEAD"],
                stderr=subprocess.DEVNULL,
            )
            .decode()
            .strip()
        )
    except (subprocess.SubprocessError, FileNotFoundError):
        pass
    return commit, branch


def _get_package_version(name: str) -> str:
    """Get package version from pip or importlib."""
    try:
        from importlib.metadata import version  # noqa: F401

        return version(name)
    except Exception:
        try:
            return (
                subprocess.check_output(
                    ["pip", "show", name],
                    stderr=subprocess.DEVNULL,
                )
                .decode()
                .split("\n")[1]
                .split(":")[1]
                .strip()
            )
        except Exception:
            return "unknown"


def _get_cpu_info() -> tuple[str, str, int]:
    """Get CPU brand, architecture, and core count."""
    cpu_brand = ""
    arch = ""
    count = 0
    try:
        import platform

        processor = platform.processor() or ""
        if processor:
            cpu_brand = processor.split(",")[0].strip()
            arch = platform.machine()
    except (ImportError, OSError, AttributeError):
        pass
    try:
        import multiprocessing

        count = multiprocessing.cpu_count()
    except (ImportError, OSError):
        pass
    return cpu_brand, arch, count


def _get_memory_info() -> float:
    """Get total memory in GB."""
    try:
        import psutil

        return psutil.virtual_memory().total / 1e9
    except (ImportError, OSError):
        try:
            import ctypes
            import os

            class MEMORYSTATUSEX(ctypes.Structure):
                _fields_ = [
                    ("dwLength", ctypes.c_ulong),
                    ("dwMemoryLoad", ctypes.c_ulong),
                    ("ullTotalPhys", ctypes.c_ulonglong),
                    ("ullAvailPhys", ctypes.c_ulonglong),
                    ("ullTotalPageFile", ctypes.c_ulonglong),
                    ("ullAvailPageFile", ctypes.c_ulonglong),
                    ("ullTotalVirtual", ctypes.c_ulonglong),
                    ("ullAvailVirtual", ctypes.c_ulonglong),
                    ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
                ]

            memInfo = MEMORYSTATUSEX()
            memInfo.dwLength = ctypes.sizeof(MEMORYSTATUSEX)
            ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(memInfo))
            return memInfo.ullTotalPhys / 1e9
        except (ImportError, OSError, AttributeError):
            return 0.0


def _get_disk_info() -> tuple[float, float]:
    """Get total and free disk space in GB."""
    try:
        import psutil

        d = psutil.disk_usage("/")
        return d.total / 1e9, d.free / 1e9
    except (ImportError, OSError):
        try:
            import ctypes
            import os

            # Windows: use GetDiskFreeSpaceEx
            free_bytes = ctypes.c_ulonglong(0)
            total_bytes = ctypes.c_ulonglong(0)
            ctypes.windll.kernel32.GetDiskFreeSpaceExW(
                ctypes.c_wchar_p("\\\\?\\\\" + os.path.splitdrive(os.getcwd())[0] + "\\"),
                ctypes.byref(free_bytes),
                ctypes.byref(total_bytes),
                None,
            )
            return total_bytes.value / 1e9, free_bytes.value / 1e9
        except (ImportError, OSError, AttributeError):
            return 0.0, 0.0


def _get_audio_info(backend: str = "", device: str = "") -> dict[str, Any]:
    """Get audio device info."""
    info: dict[str, Any] = {"backend": backend, "device": device}
    if backend == "noop" or not backend:
        return info
    try:
        import sounddevice as sd

        devices = sd.query_devices()
        if devices:
            info["device_count"] = len(devices)
            info["default_dtype"] = str(sd.default.dtype)
    except (ImportError, OSError, AttributeError):
        pass
    return info


def create_run(
    results: list[dict[str, Any]],
    tts_models: list[str] | None = None,
    stt_models: list[str] | None = None,
    stt_engines: list[str] | None = None,
    tts_voices: list[str] | None = None,
    speech_models_asked: list[str] | None = None,
    not_measured: list[dict[str, str]] | None = None,
    kind: str = "",
    *,
    stt_engine_name: str = "",
    stt_model_name: str = "",
    stt_vad_enabled: bool = False,
    stt_sample_rate: int = 0,
    tts_sample_rate: int = 0,
    audio_backend: str = "",
    audio_device: str = "",
) -> BenchmarkRun:
    """Create a new benchmark run with metadata."""
    import importlib.metadata
    import multiprocessing
    import platform
    import socket

    cpu_brand, cpu_arch, cpu_count = _get_cpu_info()
    mem_total = _get_memory_info()
    disk_total, disk_free = _get_disk_info()
    audio_info = _get_audio_info(audio_backend, audio_device)

    return BenchmarkRun(
        run_id=datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"),
        timestamp=datetime.now(timezone.utc).isoformat(),
        ziomek_version=importlib.metadata.version("ziomek"),
        pocket_tts_version=_get_package_version("pocket-tts"),
        faster_whisper_version=_get_package_version("faster-whisper"),
        realtimestt_version=_get_package_version("realtimestt"),
        torch_version=_get_package_version("torch"),
        python_version=platform.python_version(),
        platform=platform.platform(),
        machine=platform.machine(),
        processor=platform.processor() or cpu_arch,
        cpu_count=cpu_count,
        cpu_brand=cpu_brand,
        os_release=platform.release(),
        # hostname=socket.gethostname(),  # Identifiable
        tts_models=tts_models or [],
        stt_models=stt_models or [],
        speech_models_asked=speech_models_asked or [],
        not_measured=not_measured or [],
        stt_engines=stt_engines or [],
        tts_voices=tts_voices or [],
        stt_engine_name=stt_engine_name,
        stt_model_name=stt_model_name,
        stt_vad_enabled=stt_vad_enabled,
        stt_sample_rate=stt_sample_rate,
        tts_sample_rate=tts_sample_rate,
        audio_backend=audio_backend,
        audio_device=audio_device,
        audio_device_count=audio_info.get("device_count", 0),
        audio_default_dtype=str(audio_info.get("default_dtype", "")),
        # memory_total_gb=round(mem_total, 2),
        # disk_total_gb=round(disk_total, 2),
        # disk_free_gb=round(disk_free, 2),
        git_commit=_get_git_info()[0],
        git_branch=_get_git_info()[1],
        results=results,
        kind=kind,
    )


def _reads_as_the_same_measurement(path: Path, run: BenchmarkRun) -> bool:
    """Whether a file holds this measurement, saved earlier, rather than a different one."""
    try:
        with open(path, "r", encoding="utf-8") as f:
            held = json.load(f)
    except (OSError, json.JSONDecodeError):
        return False
    return held.get("run_id") == run.run_id and held.get("timestamp") == run.timestamp


def _file_for(store: Path, run: BenchmarkRun) -> Path:
    """Where this measurement is kept.

    A run id comes from a one-second clock, so two measurements taken in the same second can be handed
    the same one, and only the timestamp — which carries microseconds — tells them apart. They cannot be
    kept in one file, since the second would erase the first and the store would say it never happened, so
    a newcomer whose name is already held by another measurement takes a numbered name. The same id and
    the same timestamp is this measurement being saved again, and it goes back where it was.
    """
    candidate = run.run_id
    taken = 2
    while True:
        path = store / f"{candidate}.json"
        if not path.exists():
            return path
        if _reads_as_the_same_measurement(path, run):
            return path
        candidate = f"{run.run_id}-{taken}"
        taken += 1


def save_run(run: BenchmarkRun, store_dir: str = "benchmarks") -> Path:
    """Save a benchmark run to disk."""
    store = Path(store_dir)
    store.mkdir(parents=True, exist_ok=True)

    # The file is settled before anything is written, since the name this run was given may belong to
    # another measurement. The run then carries the name it is kept under, so a reader, the index and the
    # file agree on one name.
    run_path = _file_for(store, run)
    if run_path.stem != run.run_id:
        logger.warning(
            "The name %s was already held by another measurement, so this one is kept as %s",
            run.run_id,
            run_path.stem,
        )
    run.run_id = run_path.stem
    try:
        with open(run_path, "w") as f:
            json.dump(run.to_dict(), f, indent=2)
    except OSError:
        logger.exception("Failed to save run %s", run.run_id)
        return run_path

    # Update index (latest runs first)
    index_path = store / "index.json"
    index: list[dict[str, Any]] = []
    if index_path.exists():
        try:
            with open(index_path, "r") as f:
                index = json.load(f)
        except (OSError, json.JSONDecodeError):
            index = []
    # A run saved again is the same measurement kept again, so its entry moves to the front instead of
    # joining itself: an index holding one run twice makes `benchmark list` read one run as several.
    index = [entry for entry in index if entry.get("run_id") != run.run_id]
    index.insert(0, {"run_id": run.run_id, "timestamp": run.timestamp})
    try:
        with open(index_path, "w") as f:
            json.dump(index, f, indent=2)
    except OSError:
        logger.exception("Failed to update index")

    logger.info("Saved benchmark run: %s → %s", run.run_id, run_path)
    return run_path


def why_a_run_measured_nothing(run: BenchmarkRun) -> str:
    """The first reason a kept run can give for holding no figures."""
    for entry in run.not_measured:
        stated = entry.get("tts_model") or entry.get("listener") or "a model"
        detail = entry.get("detail") or entry.get("state") or ""
        return f"{stated}: {detail}".strip(": ")
    return "no reason stated"


def load_run(run_id: str, store_dir: str = "benchmarks") -> BenchmarkRun | None:
    """Load a benchmark run by ID."""
    run_path = Path(store_dir) / f"{run_id}.json"
    if not run_path.exists():
        return None
    try:
        with open(run_path, "r") as f:
            data = json.load(f)
        return BenchmarkRun(**data)
    except (OSError, json.JSONDecodeError):
        return None


def list_runs(store_dir: str = "benchmarks") -> list[BenchmarkRun]:
    """List all saved benchmark runs."""
    store = Path(store_dir)
    if not store.exists():
        return []

    runs: list[BenchmarkRun] = []
    index_path = store / "index.json"
    if index_path.exists():
        try:
            with open(index_path, "r") as f:
                index = json.load(f)
            for entry in index:
                run_id = entry.get("run_id")
                if not run_id:
                    continue
                run = load_run(run_id, store_dir)
                if run:
                    runs.append(run)
        except (OSError, json.JSONDecodeError):
            pass
    return runs


def _refusal_between_kinds(run_a: BenchmarkRun, run_b: BenchmarkRun) -> dict[str, Any] | None:
    """Why two runs may not be compared, or None when they measure the same kind of thing.

    An accuracy row holds a word error rate and a speed row holds a wall-clock time, so a table of deltas
    between the two would read as though one run had got slower or wronger when in fact one was measured
    over listening to speech and the other over producing it. The refusal is the answer, and it names both
    runs so a reader knows which of their two ids was which.
    """
    kind_a = getattr(run_a, "kind", "") or ""
    kind_b = getattr(run_b, "kind", "") or ""
    if kind_a == kind_b:
        return None
    return {
        "kind_mismatch": (
            f"{run_a.run_id} is a {kind_a or 'accuracy'} run and {run_b.run_id} is a {kind_b or 'accuracy'} run"
        )
    }


def diff_runs(run_a_id: str, run_b_id: str, store_dir: str = "benchmarks") -> dict[str, Any]:
    """Compare two benchmark runs and return differences."""
    run_a = load_run(run_a_id, store_dir)
    run_b = load_run(run_b_id, store_dir)

    if not run_a or not run_b:
        return {"error": "One or both runs not found"}

    refused = _refusal_between_kinds(run_a, run_b)
    if refused is not None:
        return refused

    if (getattr(run_a, "kind", "") or "") == SPEED_KIND:
        return _diff_speed_runs(run_a, run_b)

    # Compare by model+category
    def key(r: dict) -> str:
        return f"{r.get('engine', '')}/{r.get('model', '')}/{r.get('category', '')}"

    results_a = {key(r): r for r in run_a.results}
    results_b = {key(r): r for r in run_b.results}

    diffs: list[dict[str, Any]] = []
    all_keys = set(results_a) | set(results_b)

    for k in sorted(all_keys):
        a = results_a.get(k)
        b = results_b.get(k)

        if a and not b:
            diffs.append({"key": k, "status": "removed", "run_a": a})
        elif b and not a:
            diffs.append({"key": k, "status": "added", "run_b": b})
        else:
            a_lev = a.get("levenshtein", 0) if a else 0
            b_lev = b.get("levenshtein", 0) if b else 0
            a_wer = a.get("wer", 0) if a else 0
            b_wer = b.get("wer", 0) if b else 0
            lev_diff = b_lev - a_lev
            wer_diff = b_wer - a_wer
            if abs(lev_diff) > 0.001 or abs(wer_diff) > 0.001:
                diffs.append(
                    {
                        "key": k,
                        "status": "changed",
                        "run_a_lev": a_lev,
                        "run_b_lev": b_lev,
                        "lev_diff": round(lev_diff, 4),
                        "run_a_wer": a_wer,
                        "run_b_wer": b_wer,
                        "wer_diff": round(wer_diff, 4),
                    }
                )

    return {
        "run_a": {"id": run_a.run_id, "timestamp": run_a.timestamp, "git": run_a.git_commit},
        "run_b": {"id": run_b.run_id, "timestamp": run_b.timestamp, "git": run_b.git_commit},
        "total_compared": len(all_keys),
        "total_changed": len(diffs),
        "diffs": diffs,
    }


def _speed_sums(rows: list[dict[str, Any]]) -> dict[str, dict[str, float]]:
    """The summed cost of each model-and-voice-and-line in a speed run.

    A run speaks each line several times, and a reader comparing two runs is asking whether the same thing
    cost more in one than in the other. Keying on one speakings would report "this run measured the line
    twice and that run once" as a change, so the speakings of a line are summed before they are compared.
    """
    sums: dict[str, dict[str, float]] = {}
    for row in rows:
        key = f"{row.get('tts_model', '')}/{row.get('voice', '')}/{row.get('category', '')}"
        got = sums.setdefault(key, {"wall_s": 0.0, "cpu_s": 0.0, "audio_s": 0.0, "takes": 0})
        got["wall_s"] += float(row.get("wall_s", 0.0))
        got["cpu_s"] += float(row.get("cpu_user_s", 0.0)) + float(row.get("cpu_system_s", 0.0))
        got["audio_s"] += float(row.get("audio_s", 0.0))
        got["takes"] += 1
    return sums


def _diff_speed_runs(run_a: BenchmarkRun, run_b: BenchmarkRun) -> dict[str, Any]:
    """Compare two speed runs by summed wall and processor time per model, voice and line."""
    sums_a = _speed_sums(run_a.results)
    sums_b = _speed_sums(run_b.results)
    diffs: list[dict[str, Any]] = []

    for key in sorted(set(sums_a) | set(sums_b)):
        a = sums_a.get(key)
        b = sums_b.get(key)
        if a and not b:
            diffs.append({"key": key, "status": "removed", "run_a": a})
        elif b and not a:
            diffs.append({"key": key, "status": "added", "run_b": b})
        else:
            assert a is not None and b is not None
            wall_diff = b["wall_s"] - a["wall_s"]
            cpu_diff = b["cpu_s"] - a["cpu_s"]
            if abs(wall_diff) > 0.001 or abs(cpu_diff) > 0.001:
                diffs.append(
                    {
                        "key": key,
                        "status": "changed",
                        "run_a_wall_s": round(a["wall_s"], 4),
                        "run_b_wall_s": round(b["wall_s"], 4),
                        "wall_diff": round(wall_diff, 4),
                        "run_a_cpu_s": round(a["cpu_s"], 4),
                        "run_b_cpu_s": round(b["cpu_s"], 4),
                        "cpu_diff": round(cpu_diff, 4),
                        "run_a_audio_s": round(a["audio_s"], 4),
                        "run_b_audio_s": round(b["audio_s"], 4),
                    }
                )

    return {
        "run_a": {"id": run_a.run_id, "timestamp": run_a.timestamp, "git": run_a.git_commit},
        "run_b": {"id": run_b.run_id, "timestamp": run_b.timestamp, "git": run_b.git_commit},
        "total_compared": len(set(sums_a) | set(sums_b)),
        "total_changed": len(diffs),
        "diffs": diffs,
    }


def print_diff(diff: dict[str, Any]) -> None:
    """Print a human-readable diff."""
    if "error" in diff:
        print(f"Error: {diff['error']}")
        return

    if "kind_mismatch" in diff:
        print(f"\n{diff['kind_mismatch']}")
        print("These runs measure different things, so no delta is computed between them.")
        return

    print("\n" + "=" * 80)
    print("Benchmark Diff")
    print("=" * 80)
    print(f"Run A: {diff['run_a']['id']} ({diff['run_a']['timestamp']})")
    print(f"Run B: {diff['run_b']['id']} ({diff['run_b']['timestamp']})")
    print(f"Compared: {diff['total_compared']} configs, {diff['total_changed']} changed")

    for d in diff["diffs"]:
        if d["status"] == "added":
            print(f"\n  + Added: {d['key']}")
        elif d["status"] == "removed":
            print(f"\n  - Removed: {d['key']}")
        elif "wall_diff" in d:
            wall_sign = "+" if d["wall_diff"] > 0 else ""
            cpu_sign = "+" if d["cpu_diff"] > 0 else ""
            print(f"\n  ~ {d['key']}:")
            print(f"    Wall: {d['run_a_wall_s']:.4f} s -> {d['run_b_wall_s']:.4f} s ({wall_sign}{d['wall_diff']:.4f})")
            print(f"    Cpu:  {d['run_a_cpu_s']:.4f} s -> {d['run_b_cpu_s']:.4f} s ({cpu_sign}{d['cpu_diff']:.4f})")
            print(f"    Audio: {d['run_a_audio_s']:.4f} s -> {d['run_b_audio_s']:.4f} s")
        else:
            lev_sign = "+" if d["lev_diff"] > 0 else ""
            wer_sign = "+" if d["wer_diff"] > 0 else ""
            print(f"\n  ~ {d['key']}:")
            print(f"    Levenshtein: {d['run_a_lev']:.4f} → {d['run_b_lev']:.4f} ({lev_sign}{d['lev_diff']:.4f})")
            print(f"    WER:         {d['run_a_wer']:.4f} → {d['run_b_wer']:.4f} ({wer_sign}{d['wer_diff']:.4f})")

    print("\n" + "=" * 80)


def main() -> None:
    """CLI entry point for benchmark store."""
    import argparse

    parser = argparse.ArgumentParser(description="Benchmark Result Store")
    sub = parser.add_subparsers(dest="command")

    # save
    save_parser = sub.add_parser("save", help="Save benchmark results")
    save_parser.add_argument("file", help="JSON file with results")
    save_parser.add_argument("--tts-models", nargs="+", default=None)
    save_parser.add_argument("--stt-models", nargs="+", default=None)
    save_parser.add_argument("--engines", nargs="+", default=None)
    save_parser.add_argument("--voices", nargs="+", default=None)
    save_parser.add_argument("--store-dir", default="benchmarks")

    save_parser.add_argument(
        "--kind",
        choices=sorted(KIND_WORDS),
        default=None,
        help="What these figures measure, so the run is not read as whatever the store guesses",
    )

    # list
    list_parser = sub.add_parser("list", help="List saved runs")
    list_parser.add_argument("--store-dir", default="benchmarks")

    # diff
    diff_parser = sub.add_parser("diff", help="Compare two runs")
    diff_parser.add_argument("run_a", help="First run ID")
    diff_parser.add_argument("run_b", help="Second run ID")
    diff_parser.add_argument("--store-dir", default="benchmarks")

    args = parser.parse_args()

    if args.command == "save":
        # The command keeps a run from a file too, now, so this hands it over the way listing and comparing do.
        # The entry point keeps its own spellings -- `--engines` for the words which heard -- and its own flag for
        # nothing else: what is written is decided once, so a run built from one file is the same run whichever
        # door it came through.
        from ziomek.cli import benchmark_save_cmd

        benchmark_save_cmd(
            argparse.Namespace(
                file=args.file,
                kind=getattr(args, "kind", None),
                tts_models=args.tts_models,
                stt_models=args.stt_models,
                stt_engines=args.engines,
                voices=args.voices,
                store_dir=args.store_dir,
            )
        )

    elif args.command == "list":
        # The command answers this question, once. The table used to live here as well, written before runs
        # had kinds, and drifted into showing a speed run as one with no speech models -- two answers to one
        # question about one folder. This entry point keeps its own spelling of `list` for the flag it takes,
        # and hands the listing over.
        from ziomek.cli import benchmark_list_cmd

        benchmark_list_cmd(argparse.Namespace(store_dir=args.store_dir))

    elif args.command == "diff":
        from ziomek.cli import benchmark_diff_cmd

        benchmark_diff_cmd(argparse.Namespace(run_a=args.run_a, run_b=args.run_b, store_dir=args.store_dir))

    else:
        parser.print_help()


if __name__ == "__main__":
    main()
