# Benchmarks — 2026-11-28

Three things are measured here, and they answer three different questions. Which words survive a voice, what a
call costs, and whether one run of either is better than another. How a voice sounds is not measured; that stays
a person's evidence.

## Reading the figures

Every figure below is one of these. They are shortened in tables and CSV columns, so the short names are written
out here once rather than guessed at later.

| Short name | What it is, as the code computes it | Which way is better |
| --- | --- | --- |
| `lev` | **Levenshtein similarity of characters**: `1 − (edit distance ÷ length of the longer string)`, from [`levenshtein_ratio`](../src/ziomek/tts/accuracy.py#L94) in the round trip, comparing the line we asked to be spoken with what came back written down. Case and punctuation count, because nothing is normalised. | **Higher. 1.0000 means every character matched.** `0.9453` means about five characters in a hundred were inserted, deleted or changed. |
| `wer` | **Word error rate**: substitutions, insertions and deletions counted at word level, divided by the number of words we asked for ([`word_error_rate`](../src/ziomek/tts/accuracy.py#L128)). Words are lowercased and split on whitespace, so `today?` and `today` are different words. | **Lower. 0.0000 means heard back word for word.** |
| `wall` | Seconds a person waited — clock time from the start of a step to its end. | Lower, for whatever is being waited for. |
| `CPU` | Seconds of processor time spent, summed over every core the work used. | Lower, for what the machine pays. Wall time and CPU time are different questions and neither replaces the other. |
| cycles | CPU seconds multiplied by this machine's nominal clock. **Derived, not counted.** | Read as ratios between families, not as counts. |
| `tiny`, `base`, `small` | Sizes of the hearing model (faster-whisper). Bigger is usually better at hearing and slower to do it. | Neither; a bigger model is a different cost, not automatically a better result. |
| a take, `--iterations` | How many times one line was spoken and heard again. A figure over takes is their mean. | More takes, until the spread between takes is smaller than the difference being looked for. |

**A word about `wer` going above 1.** The divisor is the number of words asked for, not the number heard, so a
hearing model that invents filler can push `wer` past `1.0000` while `lev` stays high: the words are there, plus
extra ones. That combination means *heard it and padded it*, and no averaging hides it — look at the line printed
beside the figure.

**A figure never stands alone.** A stored run names its speech model, voice, hearing model, category and the line
it measured, and the line is printed in full, so a row that looks wrong can be listened to rather than argued
about. What a run does **not** state is how much a person likes the voice; that stays with a person.

## What answers which question

| Question | What answers it |
| --- | --- |
| Do the words survive being spoken and heard back? | `ziomek benchmark run tts` — text is spoken by a voice of a speech model, transcribed by a hearing model, and scored as `lev` and `wer`. |
| How well does a hearing model do on this voice's output? | `ziomek benchmark run stt` — the same round trip taken across engines, models, voices and categories. |
| Is this run better than that one? | `ziomek benchmark list` and `ziomek benchmark diff <a> <b>` read what was stored under this folder. |
| What does a call cost, per family? | `ziomek benchmark run speed` — each named family is brought up once, asked to speak the same lines several times, and the wall and processor time of every speaking is kept. Its figures are the last section of this file. `debug_tools/measure_speech_cost.py` answers a colder question: import, load and one call, with nothing stored. |

## The commands, as `--help` answers them

```bash
uv run python -m ziomek.cli benchmark run tts \
  --tts-models "pocket_tts/english_2m_refl_2026-10,kokoro_onnx" \
  --voices af_heart cosette --stt-models tiny base --iterations 3 --store --cache-dir "C:/where/weights/are/held"
```

| Flag | Default | Says |
| --- | --- | --- |
| `--tts-models` | nothing stated, so the run's own configured models answer | Which speech models to measure, asked of their families by name; several separated by commas, or written `family/model`. `ziomek --list-tts-models` answers the words. |
| `--voices` | `cosette default` | Which voices of those models to speak. |
| `--stt-models` | `tiny tiny.en base base.en small small.en` | Which hearing models do the listening. |
| `--categories` | `simple complex names numbers technical long` | Which kinds of sentence to use. |
| `--iterations` | 3 | How many times each line is taken. |
| `--cache-dir` | none stated, so a package's own folder answers it | Where weights held as files live, for a family whose models are files rather than a package — which is what makes `kokoro_onnx` measurable from the command. |
| `--output`, `--output-dir` | none, none | Where the CSV goes, and where the WAV files are kept for a person to hear. |
| `--store`, `--store-dir` | off, `benchmarks` | Whether to keep the run for comparison, and in which folder. |

`benchmark run stt` takes the same flags apart from `--tts-models`, and its `--iterations` defaults to 1.

The number of takes is not decoration. One take of one sentence came back as `lev 0.8367` on one run and
`0.9020` on another, while the gap this whole exercise exists to read — the same sentence through two Pocket TTS
models — was `0.96` against `0.90`. A single take is therefore worth less than the difference a person is here to
look for, which is why a line is taken three times.

A stored run carries the machine with it, so two runs that disagree can be told apart: Python and platform, the
`pocket-tts`, `faster-whisper`, `realtimestt` and `torch` versions, the git commit and branch, the speech models
asked for under `speech_models_asked` and those that spoke under `tts_models`, and the hearing models under
`stt_models`. A plain `--models` on `python -m ziomek.benchmark.store save` is refused rather than guessed at,
because it could not say which kind it named.

## A run that measured nothing is kept, and says why

A measurement in which nothing spoke is stored anyway, marked rather than skipped: the files are what someone who
takes this folder away can read, and a missing file and an attempt that was never made look identical in them. Such
a run carries `results: []`, the words it was asked to speak under `speech_models_asked`, and `not_measured` — one
entry per model that spoke nothing with its state and its reason, plus the listener when that is what failed.
`ziomek benchmark list` prints `measured nothing (kokoro_onnx: speaks from files on disk and none were found…)`
where a blank figure used to sit. A run stored before this was written states `measured nothing (no reason stated)`,
which is true of it and cannot be improved after the fact.

## Results we hold, and what they are worth

A kept run is a JSON file in this folder; **the JSON files are gitignored** so that machine-bound measurements do
not arrive as noise in a pull request, which is why the figures worth reading are written down here as well.

The oldest kept runs are single takes. Hearing `tiny` listen to one line spoken by `cosette`, from 2026-10-18, commit
`60bdcc12` on `main`, Python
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
| all twelve takes together | **0.9453 / 0.1814** | **0.9405 / 0.1939** |

Each figure is a mean over three takes and the `long` category holds two different sentences, so each of those
rows is three takes of one line, not twelve. Read as: about five or six characters in a hundred came back altered,
and roughly one word in five was wrong or extra — concentrated in the sentence carrying a project name, which is
where a hearing model is most likely to be guessing.

## A voice against a voice: `cosette` on Pocket TTS, `af_heart` on Kokoro ONNX

The first run that compares two families, kept 2026-11-28 as `20261128T084228Z`, at commit `8b42edd3` on `dev`. Both
were asked in one process, three categories, three takes each, heard by `tiny` and by `base` — **48 rows that spoke**,
12 per voice per hearing model. Asked as:

```bash
uv run --no-sync python -m ziomek.cli benchmark run tts \
  --tts-models "pocket_tts/english_2m_refl_2026-10,kokoro_onnx" \
  --voices cosette af_heart --stt-models tiny base --categories simple names long --iterations 3 \
  --cache-dir "C:/Users/Bart/AppData/Local/ziomek/cache" --store --store-dir benchmarks
```

The machine carried with the run: Windows 11, Python 3.12.11, pocket-tts **4.0.1**, faster-whisper 1.2.1,
realtimestt 1.1.2, torch 2.14.0, an Intel Core Ultra 7 with 20 logical processors.

`lev / wer`, each a mean over three takes:

| The line | `cosette` on Pocket TTS, heard by `tiny` | same, heard by `base` | `af_heart` on Kokoro ONNX, heard by `tiny` | same, heard by `base` |
| --- | --- | --- | --- | --- |
| `simple` — "Hello, how are you today?" | 1.0000 / 0.0000 | 1.0000 / 0.0000 | 1.0000 / 0.0000 | 1.0000 / 0.0000 |
| `names` — "My name is Ziomek and I am a humanize AI project." | 0.8920 / 0.1818 | 0.8857 / 0.2121 | 0.9020 / 0.1818 | **0.9600** / 0.1818 |
| `long` line 1 — the sentence beginning "Ziomek is a humanize AI project…" | 0.9244 / 0.4815 | 0.9296 / 0.2099 | 0.9433 / 0.3704 | **0.9590** / 0.3704 |
| `long` line 2 — the sentence beginning "It was thus that she opened her prison…" | 0.9639 / 0.1097 | 0.9639 / 0.1118 | 0.9756 / 0.0860 | **0.9763** / **0.0849** |
| **all twelve takes** | 0.9451 / 0.1933 | 0.9448 / **0.1334** | 0.9552 / **0.1595** | **0.9738** / 0.1593 |

Read as: **Kokoro's `af_heart` came back the more faithful of the two on characters in every category that was not
already perfect, under both hearing models** — a hundredth or two of `lev`, which is a few characters in a thousand,
not a different league. Word errors split, and the split is the interesting part: with `tiny` listening Kokoro is
ahead (`0.1595` against `0.1933`), with `base` listening Pocket TTS is ahead (`0.1334` against `0.1593`). Under
`base` the whole of Pocket TTS's lead comes from one line — its `long` line 1 came back with a fifth of the words
wrong against Kokoro's third, and Kokoro's win on `names` was not enough to cover that. Under `tiny` the same line
is where Pocket TTS loses it, at `0.4815`. So the honest statement is that **neither voice is better at words; they
fail on different lines**, and three takes of one sentence cannot tell whether that line is a habit or an accident.

Speaking speed, from the same run — audio seconds produced per wall second spent speaking, summed over its twelve
takes:

| | heard by `tiny` | heard by `base` |
| --- | --- | --- |
| Pocket TTS `cosette`, 373 s of audio | **12.5× realtime** | 11.8× realtime |
| Kokoro ONNX `af_heart`, 363 s of audio | 4.4× realtime | **6.8× realtime** |

Which agrees with the cost section below: Pocket TTS produces a second of speech for roughly a thirtieth of the
processor time either Kokoro spends. Read these two columns as an order of magnitude and not as a stopwatch, though
— speaking was timed inside the same process that held the hearing model, and Kokoro's figures move more between
hearing models than they should (14.2 s for one line under `base`, 23.2 s under `tiny`), so some of that is the two
models sharing the machine rather than the voice being slower.

## What these runs do not answer

The 2026-11-27 run is one voice of one model, so it ranks nothing on its own.

The 2026-11-28 comparison ranks **a voice together with its model**, which is not the same claim: `af_heart` is one
of 54 voices Kokoro ONNX answers, `cosette` one of the 27 Pocket TTS ships, and another voice of either family could
move these figures about as much as the families differ. A comparison within a family — `af_heart` against
`af_bella`, say — is the run that would separate the two.

Three takes each also leaves differences of a hundredth or two on a single sentence unsettled; they are quoted
because they are the figures a store reader sees, not because three takes settle them. `simple` came through
perfectly under both hearing models and both families, which says the short ordinary sentence is not where trouble
lives; every difference here lives in `names` and in `long` line 1, the two sentences carrying the project's own
word.

## What a voice a family does not have leaves behind

Asking `af_heart` of Pocket TTS and `cosette` of Kokoro ONNX was expected to make four combinations and made two.
The failures were:

- Pocket TTS 4.0.1 refused outright, because it reads an unknown voice as **voice cloning**: `We could not download
  the weights for the model with voice cloning, but you're trying to use voice cloning. Without voice cloning, you
  can use our catalog of voices ['cosette', 'marius', 'javert', …]` — reaching the cloning model needs accepting the
  terms at `https://huggingface.co/kyutai/pocket-tts` and `uvx hf auth login`.
- Kokoro ONNX answered `'cosette is not a file in the archive'`, which is its own voice list read as files.

Both were printed while the run went by, and neither left a trace in the kept file: **no rows, and
`not_measured: []`** — because each family did speak through its own voice, so a per-model reason had nothing to say.
That is the narrow version of the thing you raised about runs that measure nothing: someone holding this folder can
see that two of four combinations were attempted and know nothing about why two are absent. The fix would be
`not_measured` entries per **(model, voice)** rather than per model, which is not written yet.

## What a call costs through the app

Measured 2026-11-26 on this machine, CPU only, torch CPU build. One line — "The machine stops, and the world goes
quiet." — spoken once per voice, asked of the running app rather than of a family in a script:

| Voice asked of | Call at first ask | Audio back |
| --- | --- | --- |
| `cosette@pocket_tts/english_2m_refl_2026-10` | 0.29 s | 2.96 s, 284,218 bytes |
| `af_heart@kokoro_onnx` | 0.57 s | 2.64 s, 253,114 bytes |
| `af_bella@kokoro_onnx` | 0.47 s | 2.75 s, 264,182 bytes |

All three answered 24000 Hz mono.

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
of all while also taking three seconds just to import. **Warm is not much cheaper than cold here**: a loaded
family speaks the same line again in about the same time, and Pocket TTS does not get faster at all, so the
cost of speaking a line is the cost of every line, not an entry fee paid once. On this machine none of these
make a person wait more than half a second once something is loaded, and the entry fee is between half a
second and a second and a half.

What these figures do not cover: the work of holding the models up over many simultaneous conversations, the
memory a family pins in the process while it sits ready, and any machine other than this one — ONNX Runtime
and torch both choose their thread counts per machine, so the core counts above are a property of this chip,
not of the families.

## `ziomek benchmark run speed`, measured here

Both runs below were asked on this machine with `OMP_NUM_THREADS=4` and an empty `CUDA_VISIBLE_DEVICES`, so
nothing reached the graphics card. Each named family was brought up once, then asked to speak the same seven
lines three times each — **21 speakings** — through one voice, held in memory between speakings the way a run
holds it.

| family | voice | speakings | wall | CPU | audio | realtime | bring up |
| --- | --- | --- | --- | --- | --- | --- | --- |
| `pocket_tts/english_2m_refl_2026-10` | `cosette` | 21 | 27.09 s | 41.84 s | 413.36 s | **15.3×** | **1.92 s** |
| `kokoro_onnx` | `af_heart` | 21 | 54.84 s | 1048.02 s | 412.32 s | **7.5×** | **1.88 s** |

The commands, as they were typed:

```powershell
$env:OMP_NUM_THREADS = "4"; $env:CUDA_VISIBLE_DEVICES = ""
uv run --no-sync python -m ziomek.cli benchmark run speed --tts-models pocket_tts/english_2m_refl_2026-10 --voices cosette --iterations 3 --store
uv run --no-sync python -m ziomek.cli benchmark run speed --tts-models kokoro_onnx --voices af_heart --iterations 3 --cache-dir "$env:LOCALAPPDATA/ziomek/cache" --store
```

They are stored as `20261128T105957Z` and `20261128T110752Z`, so `ziomek benchmark diff` between them answers
line by line, and a run of one kind is never compared against a run of another.

What the figures say, and what they do not:

- **Pocket TTS speaks about twice as fast as the ONNX Kokoro family on this machine**, 15.3 times real time
  against 7.5, for the same lines and the same number of takes. The two families made almost the same amount
  of audio (413.36 s and 412.32 s), which is what makes the wall times comparable.
- **Bringing a family up costs about two seconds either way**, and it is measured apart from any speaking, so
  neither figure above carries an entry fee.
- **CPU time is not a per-core figure.** The Kokoro run spent 1048 processor seconds in 55 seconds of wall
  time, which means ONNX Runtime spread the work across every core it could find; the Pocket TTS run spent
  41.84 processor seconds in 27.09 seconds. A lower CPU figure would not automatically mean a cheaper call
  for the rest of the machine, and a higher one does not mean a slower call for the person waiting.
- `phonemizer` printed `words count mismatch on 100.0% of the lines (1/1)` while the Kokoro family was
  working. Audio came back at the length and rate expected, and the warning was not investigated further.
- One voice per family, three takes, one machine. The ONNX figures depend on which build of ONNX Runtime is
  installed and on how many cores it decides to use; the Pocket TTS figures depend on the model held in the
  package folder. A different machine answers different numbers, and a person's ear answers a question none
  of these figures touch.
