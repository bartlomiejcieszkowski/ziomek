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
