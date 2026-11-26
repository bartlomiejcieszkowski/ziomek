# Two more speech families in one run — design

What this changes: a run can be given a second and third speech family, `kokoro` (torch) and
`kokoro_onnx` (ONNX), next to the one it has today. Three backends can then be held in one process, each
behind the family and instance shapes the 2026-11-22 plan already built.

## What the operator decided

- **Both packages, not one** — User said (m04990): "take both, we will have 3 backends available then",
  after being shown the trade (torch `kokoro` reuses the torch already running; `kokoro-onnx` speaks faster
  on CPU but adds a second inference runtime). So the run offers three families, not two.
- **Three optional groups** — User said (m05008): "maybe extra group kokoro, extra group kokoro-onnx and
  extra group tts-all for all supported backends - hoping there wont be conflicts". So a base install keeps
  neither family, each can be installed on its own, and one name pulls both.
- **Kokoro is the first family after Pocket TTS**, already decided in
  `docs/superpowers/specs/2026-11-18-which-model-speaks-design.md`, which also named the optional group
  shape this follows and the `stt_installed()` shape for reporting a family that is not installed.

## What was measured here, not believed

Environment: this venv on Python **3.12.11**, `torch 2.14.0+cpu`, `cuda False`, `numpy 2.5.3`.

- `kokoro` **0.9.4**, `requires_python <3.13,>=3.10`. Its calls: `KPipeline(lang_code, repo_id=None,
  model=KModel(...), trf=False, en_callable=None, device=None)` over `KModel(repo_id=None, config=None,
  model=None, disable_complex=False)`. It brings its own weights and voice bundles through
  `huggingface-hub`. Installing it pulled **`transformers 5.24.1`, `spacy 3.8.18`, `thinc`, `srsly`,
  `wasabi`, `weasel`, `smart-open`, `curated-*`** and more into the venv — that pile is why it is an extra
  and never a base dependency. Because it needs Python below 3.13, the **`kokoro` group cannot be installed
  on 3.13 or newer**, while the base package keeps `requires-python = ">=3.11"`; that is stated, not hidden.
- `kokoro-onnx` **0.6.1**, `requires_python <3.14,>=3.10`. Its calls: `Kokoro(model_path, voices_path,
  espeak_config=None, vocab_config=None)`, then
  `create(text, voice, speed=1.0, lang="en-us", is_phonemes=False, trim=True, sentence_pause=0.25,
  clause_pause=0.1, continuous=False) -> (ndarray[float32], int)`, and `SAMPLE_RATE = 24000`. Its deps are
  `onnxruntime>=1.20.1`, `phonemizer>=3.4.0`, `espeakng-loader>=0.2.4`, `numpy>=2.0.2`. **It ships no
  weights and downloads none**: the model and the voices file must be named paths.
- **The ONNX family needs no system espeak-ng.** `espeakng-loader` bundles it inside the venv —
  `C:\gh\ziomek\.venv\Lib\site-packages\espeakng_loader\espeak-ng.dll` and the data folder beside it, read
  from `espeakng_loader.get_library_path()` / `get_data_path()` — and `Tokenizer().phonemize(text, "en-us")`
  answered from this machine with no system install. That answers most of the "hoping there wont be
  conflicts" worry; the rest is below.
- **No conflict seen with what is already here.** With both packages installed, `pocket_tts`, `kokoro`,
  `kokoro_onnx` and `ziomek.server` all import together, and `tests/tts` plus `tests/test_config.py` gave
  **163 passed in 47.19 s**. The installs were done with `uv pip install`, so the venv is ahead of
  `pyproject.toml` until the groups are added — nothing in the repo depends on them yet.

## The shape

- **One family file per family**, as chosen on 2026-11-22: `src/ziomek/tts/engines/kokoro.py` and
  `src/ziomek/tts/engines/kokoro_onnx.py`, beside `pocket_tts.py`. A family states the word it is known by
  (`kokoro`, `kokoro_onnx`), whether its install is present, the models it can be asked for, and `make(model)`
  to produce an instance not yet brought up; `FamilyNotInstalled` is raised when its package is absent.
- **A voice state is whatever that family needs**, held in that instance's own cache: a Pocket TTS state, a
  Kokoro torch voice pack, an ONNX voice embedding. Nothing asks a family for another family's shape, which
  is why `voice_parts` stopped judging engines.
- **Rates come from the instance.** Both new families answer 24000; Pocket TTS answers its own. Nothing in
  an entrance hard-codes a rate.
- **Names that collide across families are already handled**: a run holding more than one instance writes
  voices as `voice@engine/model`, so `af_heart` from the two Kokoro families reach a person as different
  names (`Voice.spoken_as`, `src/ziomek/tts/engines/__init__.py`).
- **A family that is not installed answers `not_installed`** and offers no model, in the shape
  `stt_installed()` already has, so `--list-tts-models` and `/api/tts/status` can say which of the three this
  machine could ever speak.

## My calls, marked as mine

1. **Weights come to the machine by themselves unless told where they are.** A family looks for its files in
   `cache_dir` and fetches what is missing through `huggingface-hub` when it loads, because the torch family
   already fetches its own and asking a person to place two files by hand would make the ONNX family behave
   unlike the others. A path stated in config wins and nothing is fetched. A file that cannot arrive leaves
   the instance answering `failed`, with the error text in its `detail`. **This is my call and it was not
   confirmed**; the alternative is stated paths only, which never touches the network.
2. **Model words**: the torch family answers `Kokoro-82M` (the model on the hub), the ONNX family answers
   `v1.0` (the model file it is built around). Each has one model today, so `models()` answers one word and
   `make(None)` takes it.
3. **`tts-all` is an extra that names the two packages**, not a dependency group, so that `pip install
   "ziomek[tts-all]"` works for whoever installs from a wheel, which is how this package reaches people. If
   resolution turns out to dislike a self-referencing extra, the fallback is listing the union of the two
   groups' requirements in `tts-all`, stated as a duplication rather than hidden.
4. **The new families are not installed by CI**, which runs plain `uv sync`, so every test written for them
   uses fakes for the package and asserts on the family's answers (`installed()`, `make()` raising, the model
   words), not on audio.

## What cannot be verified here

I cannot hear audio. Which voice sounds like what, and whether an ONNX voice matches its torch sibling, is
the operator's evidence. What can be measured here is that a call returns samples at the stated rate, how
long it takes, and which names come back.

## Open item left by the previous design

`docs/superpowers/specs/2026-11-18-which-model-speaks-design.md` left four things open: where the family
files live (now settled: `src/ziomek/tts/engines/`), which set of calls a model answers (settled by the 2026-11-22
plan), a sample rate outside Pocket TTS (settled: per instance, and both new families answer 24000), and
whether model values come from a repo list or the package — **still open**: the ONNX family can only know its
voices after its voices file is read, so a list it states before that would be a claim.

## Measured on this machine, 2026-11-26

Numbers from one Windows box, CPU only, torch CPU build. They say what a call costs and what comes back; they
say nothing about how a voice sounds, which stays the operator's evidence.

**Where the ONNX files come from.** No Hugging Face repo named `kokoro-onnx/Kokoro-82M` exists —
`snapshot_download` answered `RepositoryNotFoundError: 404 Client Error ... /api/models/kokoro-onnx/Kokoro-82M/revision/main`.
The files the `kokoro_onnx` package reads come from the GitHub release **`model-files-v1.1` of `thewh1teagle/kokoro-onnx`**:
`kokoro-v1.0.onnx` **325,505,369 bytes** and `voices-v1.0.bin` **28,214,398 bytes**. That release also offers
`.fp16` (163,527,961) and `.int8` (114,119,327) models and a Chinese pair (`kokoro-v1.1-zh`, `voices-v1.1-zh.bin`
53,815,880). They were placed at `<cache_dir>/kokoro-onnx/kokoro-v1.0/`, which is where the family looks when the
run states a cache directory.

**The ONNX family, files in hand.** `make` **0.00 s**; `load` **1.62 s** → ready; **54 voices** answered; the first
`speak` of a line **1.10 s** returning **31,823 samples at 24000 Hz** (1.33 s of audio), and the same line again
**0.18 s** with the same sample count; `sample_rate` is **24000 before any play**, which is what lets a page show a
rate for a voice it has never heard.

**The torch family, nothing downloaded.** `load` including the download **124.75 s** → ready; `speak` of one line
**2.08 s** returning **43,200 samples at 24000 Hz** (1.80 s of audio). A voice's weights arrive only when that voice
is first asked for: right after load the family answered no voices at all, and after `voice_state("af_heart")` the file
`~/.cache/huggingface/hub/models--hexgrad--Kokoro-82M/snapshots/f3ff3571791e39611d31c381e3a41a3af07b4987/voices/af_heart.pt`
exists and the family answers that one name — which is the behaviour the family's tests assume. Two things this
family does on its own, outside `uv.lock`: it prints `torch.jit.script` deprecation warnings, and installing it pulled
**`en-core-web-sm==3.8.0`** (12.2 MiB, from an explosion/spacy-models release URL) into the environment.

**Both families held by one run.** Started as
`uv run python -m ziomek.cli --dev --no-stt --no-browser --tts-model "pocket_tts/english_2m_refl_2026-10,kokoro_onnx" --cache-dir <cache>`,
`/api/tts/status` answered both instances `ready` at rate 24000, and `/api/tts/voices` answered **81** names — the
engine's own 27 Pocket TTS voices and the ONNX bundle's 54 — each stated with the family it belongs to
(`cosette@pocket_tts/english_2m_refl_2026-10`, `af_heart@kokoro_onnx`). One line spoken through `POST /api/tts/generate`:

| voice | call | audio | file |
| --- | --- | --- | --- |
| `cosette@pocket_tts/english_2m_refl_2026-10` | 0.29 s | 2.96 s at 24000 Hz | 284,218 bytes |
| `af_heart@kokoro_onnx` | 0.57 s | 2.636 s at 24000 Hz | 253,114 bytes |
| `af_bella@kokoro_onnx` | 0.47 s | 2.751 s at 24000 Hz | 264,182 bytes |

**What the real weights found, which the fakes could not.** Two things were wrong until a run held actual files:

1. `build_speech` took the run's cache directory and did not pass it to a family, so an ONNX model came back
   `failed` with `kokoro_onnx speaks from files on disk and none were found; state where they are with model_path or
   place them under cache_dir/kokoro-onnx/` while the files sat in that very folder. The directory now reaches
   `family.make(..., cache_dir=...)`, and a family that cannot use one (Pocket TTS keeps its own folder inside the
   package) says so in its docstring rather than pretending.
2. The two Kokoro families answered their audio **together with a rate**, while Pocket TTS answers audio alone, and
   whoever writes the WAV file reads the rate off the instance. A pair handed to `np.array` gave
   `ValueError: setting an array element with a sequence. The requested array has an inhomogeneous shape after 1
   dimensions. The detected shape was (2,) + inhomogeneous part.` — so a Kokoro voice asked to be heard through the
   app was answered with that error. An instance now answers audio alone and states its own rate, and a test asks
   both layers at once, because neither layer looked wrong on its own.
