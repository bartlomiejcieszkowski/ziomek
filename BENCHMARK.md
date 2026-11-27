# Benchmarks

Three things are measured here, and they answer three different questions. Which words survive a voice, what a
call costs, and whether one run of either is better than another. How a voice sounds is not measured; that stays
a person's evidence.

## What answers which question

| Question | What answers it |
| --- | --- |
| Do the words survive being spoken and heard back? | `ziomek benchmark run tts` — text is spoken by a voice of a speech model, transcribed by a hearing model, and scored as a Levenshtein ratio (`lev`) and a word error rate (`wer`). |
| How well does a hearing model do on this voice's output? | `ziomek benchmark run stt` — the same round trip taken across engines, models, voices and categories. |
| Is this run better than that one? | `ziomek benchmark list` and `ziomek benchmark diff <a> <b>` read what was stored under `benchmarks/`. |
| What does a call cost, per family? | Measured by asking each family directly, in [docs/superpowers/specs/2026-11-25-two-more-speech-families-design.md](docs/superpowers/specs/2026-11-25-two-more-speech-families-design.md), section "Measured on this machine, 2026-11-26". |

A score always names the speech model, the voice, the hearing model, the category and the line it measured — the
line is printed in full, so a row that looks wrong can be looked at rather than argued about.

## The commands, as `--help` answers them

```bash
uv run python -m ziomek.cli benchmark run tts \
  --tts-models "pocket_tts/english_2m_refl_2026-10,kokoro_onnx" \
  --voices af_heart cosette --stt-models tiny base --iterations 3 --store
```

| Flag | Default | Says |
| --- | --- | --- |
| `--tts-models` | nothing stated, so the run's own configured models answer | Which speech models to measure, asked of their families by name; several separated by commas, or written `family/model`. `ziomek --list-tts-models` answers the words. |
| `--voices` | `cosette default` | Which voices of those models to speak. |
| `--stt-models` | `tiny tiny.en base base.en small small.en` | Which hearing models do the listening. |
| `--categories` | `simple complex names numbers technical long` | Which kinds of sentence to use. |
| `--iterations` | 3 | How many times each line is taken. |
| `--output`, `--output-dir` | none, none | Where the CSV goes, and where the WAV files are kept for a person to hear. |
| `--store`, `--store-dir` | off, `benchmarks` | Whether to keep the run for comparison, and in which folder. |

`benchmark run stt` takes the same flags apart from `--tts-models`, and its `--iterations` defaults to 1.

The number of takes is not decoration. One take of one sentence came back as `lev 0.8367` on one run and
`0.9020` on another, while the gap this whole exercise exists to read — the same sentence through two Pocket TTS
models — was `0.96` against `0.90`. A single take is therefore worth less than the difference a person is here to
look for, which is why a line is taken three times.

A stored run carries the machine with it, so two runs that disagree can be told apart: Python and platform, the
`pocket-tts`, `faster-whisper`, `realtimestt` and `torch` versions, the git commit and branch, and — since this
week — the speech models under `tts_models` and the hearing models under `stt_models`. A plain `--models` on
`python -m ziomek.benchmark.store save` is refused rather than guessed at, because it could not say which kind it
named.

## Results we hold, and what they are worth

Only `benchmarks/` in the working tree holds results, and that folder is gitignored. So the numbers are written
down here instead of being left to one machine, and the table states how thin each one is.

Hearing `tiny` listen to one line spoken by `cosette`, from 2026-10-18, commit `60bdcc12` on `main`, Python
3.12.11 on Windows with pocket-tts 3.3.0, faster-whisper 1.2.1, realtimestt 1.1.2 and torch 2.14.0:

| Stored run | Category | `lev` | `wer` |
| --- | --- | --- | --- |
| `20261018T121742Z` | simple | 0.9000 | 0.2000 |
| `20261018T121743Z` | simple | 0.9500 | 0.1000 |

Those two rows hold one line each, so they are two samples of one sentence and nothing more: they show the store
working, not a ranking.

The run kept 2026-11-27 is `20261127T064803Z`, at commit `7d257185`: one speech model and voice,
two hearing models, three categories, three takes per line — **24 takes**, 12 per hearing model. It holds
`pocket_tts/english_2m_refl_2026-10` spoken by `cosette`:

| Category | heard by `tiny` | heard by `base` |
| --- | --- | --- |
| `simple` — "Hello, how are you today?" | 1.0000 / 0.0000 | 1.0000 / 0.0000 |
| `names` — "My name is Ziomek and I am a humanize AI project." | 0.8912 / 0.1818 | 0.8797 / 0.2121 |
| `long` line 1 | 0.9261 / 0.4321 | 0.9174 / 0.4444 |
| `long` line 2 | 0.9637 / 0.1118 | 0.9648 / 0.1190 |
| all twelve takes together | 0.9453 / 0.1814 | 0.9405 / 0.1939 |

Each figure is a mean over three takes and the `long` category holds two different sentences, so each of those
rows is three takes of one line, not twelve.

## What that run does not answer

What that run does not answer, stated so nobody reads it as an answer: it is one voice of one model, so it ranks
nothing — a voice and a model that were compared to it are the point of the next run. `simple` came through
perfectly under both hearing models, which says the short ordinary sentence is not where trouble lives, and
`names`, where the project's own word is spoken, came back worse under `base` than under `tiny`, which is the
kind of thing three takes of one line cannot explain. Two defects were found while making it and are listed in
[HANDOFF.md](../ziomek_docs/HANDOFF.md): a family whose files live under a cache directory cannot be measured at
all, because the runner asks no cache directory for its models, and a run that measured nothing is still stored,
so `ziomek benchmark list` answers rows whose figures are blank.

What a call costs, measured 2026-11-26 on one Windows box, CPU only, torch CPU build. One line — "The machine
stops, and the world goes quiet." — spoken once per voice:

| Voice asked of | Call at first ask | Audio back |
| --- | --- | --- |
| `cosette@pocket_tts/english_2m_refl_2026-10` | 0.29 s | 2.96 s, 284,218 bytes |
| `af_heart@kokoro_onnx` | 0.57 s | 2.64 s, 253,114 bytes |
| `af_bella@kokoro_onnx` | 0.47 s | 2.75 s, 264,182 bytes |

All three answered 24000 Hz mono. What is not shown in that table and is in the spec: the ONNX family took
**1.62 s** to load its files and answered **54** voices; the torch family took **124.75 s** including its
download; a second call on a warm family cost **0.18 s** against **1.10 s**.


## What bringing a family up costs, measured on this machine, 2026-11-27

`debug_tools/measure_speech_cost.py` answers this, one family per process so that the load is a real cold
load: it starts a process, resolves the family, imports the engine's package, makes an instance, loads it,
asks for a voice state, and speaks. Every step reports wall seconds next to CPU seconds, because the two
are different questions — the wall figure is what a person waits and the CPU figure is what the machine
spends.

Same machine as above: Intel Core Ultra 7 255HX, twenty logical processors, nominal clock 2880 MHz read from
the registry. The sentence spoken is "The machine stops, and the world goes quiet." in `cosette` for Pocket
TTS and `af_heart` for both Kokoro families. Figures are from repeated runs with the first pass discarded
and `HF_HUB_OFFLINE=1` set on the ones reported here, so no download was possible inside them; the weights
were already on disk (`kokoro-v1.0.onnx` 325,505,369 bytes and `voices-v1.0.bin` 28,214,398 bytes under
`cache_dir/kokoro-onnx/kokoro-v1.0/`, `kokoro-v1_0.pth` 327,212,226 bytes in the Hugging Face blob store,
the Pocket TTS weights under the package).

| family and model | import | load, cold | first speak | next speak, warm | speech made |
| --- | --- | --- | --- | --- | --- |
| `pocket_tts/english_2m_refl_2026-10` | 2.02 s | **0.30 s** (CPU 0.31 s) | **0.15 s** (CPU 0.22 s) | 0.20 s (CPU 0.27 s) | 2.80 s |
| `kokoro_onnx/kokoro-v1.0` | 0.10 s | **1.26 s** (CPU 9.06 s, ≈7 cores busy) | **0.49 s** (CPU 7.72 s, ≈16 cores) | 0.34 s (CPU 6.50 s, ≈19 cores) | 2.64 s |
| `kokoro` / `hexgrad/Kokoro-82M` | 3.23 s | **1.45 s** (CPU 13.61 s, ≈9 cores busy) | **0.46 s** (CPU 8.81 s, ≈19 cores) | 0.43 s (CPU 8.05 s, ≈19 cores) | 3.10 s |

Read as cost in cycles, at the nominal clock and from the CPU seconds: bringing up takes about **0.9**
billion cycles of Pocket TTS against **26** of the ONNX family and **39** of the torch one, and each line
spoken costs about **0.6–0.8** against **19–22** and **23–25**. That figure is derived, not counted: Windows
exposes retired instructions only through ETW or performance counters, which this does not read, and the
nominal clock is not the clock a core actually ran at, so treat these as ratios between families rather than
as instruction counts.

What the columns say, in the plain terms this file is for: **Pocket TTS is the cheap one and by a wide
margin** — it makes more speech per line than either Kokoro family while spending about a thirtieth of the
cycles to bring up and about a thirtieth of the cycles to speak a line. **The two Kokoro families answer in
similar wall time, and neither is efficient** — every Kokoro step has CPU time several times its wall time,
meaning most of the machine was busy rather than one core working, and the torch family spends the most CPU
of all while also taking three seconds just to import. **Warm is not much cheaper than cold here**: a loaded family speaks the same line again in about the same
time, and Pocket TTS does not get faster at all, so the cost of speaking a line is the cost of every line,
not an entry fee paid once. On this machine none of these make a person wait more than half a second once
something is loaded, and the entry fee is between half a second and a second and a half.

What these figures do not cover: the work of holding the models up over many simultaneous conversations, the
memory a family pins in the process while it sits ready, and any machine other than this one — ONNX Runtime
and torch both choose their thread counts per machine, so the core counts above are a property of this chip,
not of the families.
