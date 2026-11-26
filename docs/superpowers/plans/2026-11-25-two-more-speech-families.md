# Two more speech families — implementation plan

Spec: `docs/superpowers/specs/2026-11-25-two-more-speech-families-design.md`, approved as written on 2026-11-25
(m05030: "approve as its written, add to ideas list offline deployment"). Operator's decisions carried there: both Kokoro
packages are built (m05007), three extra groups — `kokoro`, `kokoro-onnx`, `tts-all` (m05008), and weights fetched at load
with a path stated in config winning.

Rules this plan works under (`AGENTS.md`): every test red first and named for the behavior it checks; a test reads the part
it is about; values checked as values, strings only for page shape and for names not defined twice; `uv run` for everything;
`uv run ruff format` on the files touched before each commit; Conventional Commits, `--signoff`, no co-author trailer, one
commit per task, nothing pushed; feature commits do not touch `CHANGELOG.md` or `VERSION`.

Facts measured on this machine before writing tasks (Python 3.12, CPU torch build, venv holding both packages):

- `kokoro` 0.9.4: `KPipeline(lang_code, repo_id=None, model=True, trf=False, en_callable=None, device=None)`,
  `KModel(repo_id=...)`; voices arrive one name at a time through
  `hf_hub_download(repo_id=self.repo_id, filename=f'voices/{voice}.pt')` (`kokoro/pipeline.py:142`);
  `load_voice(voice, delimiter=",")` averages several (`:157-167`). **No voice catalog and no language table ship inside the
  package** — `dir(KPipeline)` answers only `load_single_voice` and `load_voice`, and a grep of its files names one voice,
  `af_heart`. `misaki` (its dependency) holds the language side (`en.py`, `ja.py`, `ko.py`, `espeak.py`).
- `kokoro-onnx` 0.6.1: `Kokoro.__init__` takes the two files; methods worth our attention are `create`, `create_stream`,
  `create_timed`, `get_voices()` → `sorted(self.voices.keys())`, `get_voice_style(name)`;
  `create(self, text, voice, speed=1.0, lang='en-us', is_phonemes=False, trim=True, sentence_pause=0.25, clause_pause=0.1,
  continuous=False) -> tuple[ndarray[float32], int]`. Its `config.json` names **54** voices and only `en-us`.
- Both packages import together with `pocket_tts` and `ziomek.server`; with both installed,
  `tests/tts tests/test_config.py -q` gave **163 passed in 47.19 s**, so nothing collides at import time.
- `espeakng-loader` 0.2.4 is present (a dependency of `kokoro-onnx`) and carries the espeak-ng data inside the venv, so the
  ONNX path needs **no system espeak-ng**.
- `Settings().cache_dir` and `Settings().model_path` answer `None` today.

What stays out of this plan: offline deployment (`C:/gh/ziomek_docs/internal/IDEAS.md` item 20), the language list beyond
what a family can read from its own files, and any voice selection in the roster.

---

## Task 1 — The two families are declared, and nothing base pulls them

Files: `pyproject.toml`, `tests/test_what_a_base_install_holds_for_speech.py` (new).

1. Write the red test, named for the behavior: `test_the_kokoro_speech_families_are_asked_for_separately_from_the_app`.
   It reads what the package declares of itself through its metadata, which is what an installer reads too:

   ```python
   from importlib.metadata import requires

   def lines_for(extra: str) -> list[str]:
       return [
           line.partition(";")[0].strip()
           for line in requires("ziomek", extra=extra) or ()
       ]

   assert any(line.lower().startswith("kokoro") for line in lines_for("kokoro"))
   assert any(line.lower().startswith("kokoro-onnx") for line in lines_for("kokoro-onnx"))
   assert any(line.lower().startswith("kokoro") for line in lines_for("tts-all"))
   ```

   This is red before the groups are added (`requires(..., extra="kokoro")` answers nothing for an extra no one declared)
   and green after them, which is what makes it worth writing rather than a restatement of the file.
2. Write the second behavior in the same file, which guards the other half of the decision and is allowed to be green on
   both sides of the change because it checks what must **not** move: `test_a_base_install_needs_nothing_from_the_kokoro_
   packages` — every requirement line without an `extra ==` marker names no `kokoro`. `AGENTS.md` rule 3 asks that a check
   about the change be red first; this one is about what stays put, so it is stated as such and kept next to the first.

   Run: `uv run python -m pytest tests/test_what_a_base_install_holds_for_speech.py -q`.
3. Add the three groups under `[project.optional-dependencies]`, next to `stt`:

   ```toml
   kokoro = ["kokoro>=0.9.4,<0.10"]
   kokoro-onnx = ["kokoro-onnx>=0.6.1,<0.7", "kokoro>=0.9.4,<0.10"]
   # An extra cannot name other extras (PEP 621 asks for requirements), so the two lines above are repeated here on
   # purpose rather than hidden behind a name that pip would refuse to resolve.
   tts-all = ["kokoro>=0.9.4,<0.10", "kokoro-onnx>=0.6.1,<0.7"]
   ```

4. `uv lock && uv sync --extra tts-all`, then check both words import and the base list still answers nothing:
   `uv run --no-sync python -c "import kokoro, kokoro_onnx; print('both')"`.
5. Re-run the test from step 1 and `uv run ruff format tests/test_what_a_base_install_holds_for_speech.py`, then
   `uv run ruff check` on it (ruff does not format `pyproject.toml`; the comment above `tts-all` is checked by eye).
6. Commit: `chore(deps): the kokoro speech families are declared as extras`.

## Task 2 — A Kokoro family that speaks from two files on disk

Files: `src/ziomek/tts/engines/kokoro_onnx.py` (new), `tests/tts/test_the_kokoro_onnx_family_states_what_it_can_speak.py`
(new), `tests/tts/test_the_kokoro_onnx_instance_speaks_through_the_package.py` (new).

Neither test imports the real package or needs weight files; both drive the family through an injected session, which is
how a test can check our wiring without downloading 300 MB.

1. Write `test_the_kokoro_onnx_family_states_what_it_can_speak.py` red first, four behaviors:
   - `test_a_family_not_installed_here_says_so_rather_than_making_an_instance` — patch
     `ziomek.tts.engines.kokoro_onnx.find_spec` to answer `None`, assert `installed()` is `False`, that `make(None)` raises
     `FamilyNotInstalled` whose message names `kokoro_onnx`, and that `voices()` answers `[]`.
   - `test_the_models_a_family_can_be_asked_for_are_the_files_its_folder_holds` — point the family at a temp folder holding
     `model.onnx` and `voices.bin`; assert `models()` answers that folder's stem once, and answers `[]` while either file is
     missing. This is what keeps `ziomek --list-tts-models` from naming a model nothing can load.
   - `test_the_voices_a_family_can_speak_are_read_from_the_file_that_holds_them` — a temp folder plus an injected session
     whose `get_voices()` answers `["af_heart", "am_michael"]`; assert the family's `voices()` answers exactly those words.
   - `test_a_family_that_has_no_voice_file_yet_speaks_no_voices_rather_than_guessing` — no `voices.bin`, session not
     injected: `voices()` answers `[]`.
2. Write `test_the_kokoro_onnx_instance_speaks_through_the_package.py` red first, three behaviors, each driving an instance
   built with an injected session object written in the test:
   - `test_an_instance_states_its_voices_with_itself_as_the_one_who_speaks_them` — `Voice(name="af_heart",
     engine="kokoro_onnx", model=<the model word>)` for each of two names, and `full_name` ending in
     `@kokoro_onnx/<model>`.
   - `test_text_spoken_through_an_instance_comes_back_as_audio_and_a_rate` — the injected session's `create(text, voice)`
     answers `(array, 24000)`; assert `speak(state, "Hello.")` returns that array and that `sample_rate` reads 24000.
   - `test_a_voice_state_asked_of_an_instance_is_the_style_the_package_hands_back` — the session's
     `get_voice_style("af_heart")` answers a sentinel object; assert `voice_state("af_heart")` returns that same object
     (identity, `is`), so no copying happens between the package and the cache.
3. Implement `src/ziomek/tts/engines/kokoro_onnx.py` in the shape `pocket_tts.py` already answers (`engine =
   "kokoro_onnx"`, `installed()` through `find_spec("kokoro_onnx")`, `FAMILY = KokoroOnnxFamily()` at the bottom):
   - module-level `ENGINE = "kokoro_onnx"`, `FALLBACK_SAMPLE_RATE = 24000`, and
     `def model_folder(model_path: str | None, cache_dir: str | None) -> Path | None:` — a stated `model_path` that is a
     folder holding both files wins, then `cache_dir/kokoro-onnx/<model>/`, then `None`.
   - `class KokoroOnnxInstance:` with the same members as `PocketTTSInstance` (`key`, `ready`, `load`, `ensure_loaded`,
     `voices`, `voice_state`, `speak`); the package is imported **inside** `load()`, never at module import, so a base
     install importing this file does not need it; the session arrives through an optional constructor argument
     (`session=None`) for a test to inject, and `load()` builds it as
     `Kokoro(model_path=..., voices_path=...)` only when none was given. `load()` sets `sample_rate` from the rate the
     session reports (falling back to `FALLBACK_SAMPLE_RATE`) and `state = READY`; a failure leaves `state = FAILED` with
     `detail` stating the error, and `ensure_loaded` answers whether it came up.
   - `class KokoroOnnxFamily:` answering `installed()`, `voices()` (the folder's voices when both files are readable, else
     `[]`), `models()`, `languages(model)` answering `["english"]` — the only language its `config.json` speaks — and
     `make(model)` raising `FamilyNotInstalled(f"{ENGINE} is not installed here")` when the package is absent.
4. Register it: append it to the list in `families()` in `src/ziomek/tts/engines/__init__.py`
   (`[FAMILY, KOKORO_ONNX_FAMILY]`), which is the one line that makes `family_named`, `installed_families`, `voice_words`
   and `model_name_known_here` see the new word.
5. Verify: `uv run python -m pytest tests/tts/test_the_kokoro_onnx_family_states_what_it_can_speak.py
   tests/tts/test_the_kokoro_onnx_instance_speaks_through_the_package.py -q` green, then the engine groups
   `uv run python -m pytest tests/tts tests/test_config.py -q`, then `uv run ruff format` on the new files,
   `uv run ruff check` on them.
6. Commit: `feat(tts): a kokoro family speaks from files held on disk`.

## Task 3 — A Kokoro family that speaks with the torch package

Files: `src/ziomek/tts/engines/kokoro.py` (new), `tests/tts/test_the_torch_kokoro_family_states_what_it_can_speak.py`
(new), `tests/tts/test_the_torch_kokoro_instance_speaks_through_the_package.py` (new).

The torch package holds no voice catalog and no language table of its own, so this family answers from what it can read
locally: the voice files already downloaded into a Hugging Face cache. No list of voice words is written down here — that
is the drift that made our 26 names fall one behind Pocket TTS's 27.

1. Write `test_the_torch_kokoro_family_states_what_it_can_speak.py` red first, four behaviors:
   - `test_a_torch_kokoro_family_not_installed_here_says_so_rather_than_making_an_instance` — as in Task 2, the word being
     `kokoro`.
   - `test_the_models_a_torch_kokoro_family_can_be_asked_for_are_named_by_the_repo_it_speaks_from` — assert
     `models()` answers the one repo id the family is built on (`hexgrad/Kokoro-82M`), because that is the word a voice or
     a flag writes after the engine.
   - `test_the_voices_a_torch_kokoro_family_can_speak_are_the_files_already_in_the_cache_it_uses` — build a cache tree in a
     temp folder shaped as Hugging Face leaves it (`…/snapshots/<hash>/voices/af_heart.pt`, `am_michael.pt`) and assert
     `voices()` answers exactly `["af_heart", "am_michael"]`.
   - `test_a_torch_kokoro_family_speaks_no_voices_before_any_are_downloaded` — an empty cache folder answers `[]`.
2. Write `test_the_torch_kokoro_instance_speaks_through_the_package.py` red first, three behaviors with an injected
   pipeline written in the test:
   - `test_text_spoken_through_a_torch_kokoro_instance_comes_back_as_audio_and_a_rate` — the pipeline's
     `generate(text, voice=…)` yields `(audio, 24000)` pairs; assert `speak` returns one array and `sample_rate` reads
     24000.
   - `test_a_voice_state_asked_of_a_torch_kokoro_instance_is_the_voice_the_package_loads` — the pipeline's `load_voice(…)`
     answers a sentinel; assert `voice_state` returns that object by identity.
   - `test_an_instance_states_its_voices_with_itself_as_the_one_who_speaks_them` — the `Voice` values, as in Task 2.
3. Implement `src/ziomek/tts/engines/kokoro.py` the same shape as Task 2 (`ENGINE = "kokoro"`, `REPO_ID =
   "hexgrad/Kokoro-82M"`, `FALLBACK_SAMPLE_RATE = 24000`, `FAMILY` at the bottom), with:
   - `def downloaded_voices(cache_dir: str | None) -> list[str]:` walking the Hugging Face cache under
     `HF_HOME`/`cache_dir` for `voices/*.pt` of that repo and answering the file stems, sorted;
   - `class KokoroInstance:` importing `kokoro.KPipeline` **inside** `load()`, building it as
     `KPipeline(lang_code, repo_id=REPO_ID, device=None)` with an optional injected `pipeline=None`, reading
     `sample_rate` from the pipeline when it states one, and raising or recording a failure the way Task 2 does;
   - `languages(model)` answering `["english"]` while the language is left at its default, with a comment naming that the
     torch package keeps its language table in `misaki` and that widening past English is not part of this build.
4. Register it in `families()` (three families now).
5. Verify as in Task 2 (the two new files, then `tests/tts tests/test_config.py`), `ruff format`/`check`, then commit:
   `feat(tts): a kokoro family speaks with the torch package`.

## Task 4 — A run asked for a second family holds both

Files: `src/ziomek/tts/speech.py`, `tests/test_the_run_holds_the_models_it_was_asked_for.py`.

1. Write the red test in that file, one behavior:
   `test_a_run_asked_for_models_of_two_families_holds_one_instance_each` — names
   `pocket_tts/english_2m_refl_2026-10` and `kokoro_onnx` through the injected `make` and asserts `Speech.instances` holds
   two instances whose keys name two different engines, in the order they were asked for. It goes red because
   `build_speech` rejects a list holding more than one engine word — that is the refusal Task 4 removes.
2. Remove the single-engine refusal from `build_speech` and let each name reach `family_named(name)` on its own, so an entry
   without an engine word keeps taking the first family that can speak it. Keep the log line that states what a run without
   `--dev` does when several models of **one** family are named; a run naming two families is several models of two
   families, so state in that log which ones were dropped.
3. Verify `uv run python -m pytest tests/test_the_run_holds_the_models_it_was_asked_for.py
   tests/test_a_voice_names_the_model_that_speaks_it.py -q`, then the groups in Task 2 step 5, then commit:
   `feat(tts): a run can hold models of two speech families`.

## Task 5 — The printed lists say which family each name belongs to

Files: `src/ziomek/cli.py`, `src/ziomek/api/tts.py`, `src/ziomek/mcp/resources.py`,
`tests/test_what_the_command_tells_the_run_about_the_voices.py`, `tests/test_what_the_command_tells_the_run_about_the_model.py`.

1. Red tests, one behavior each:
   - in the voices test file, `test_a_voice_list_printed_by_two_families_states_which_family_speaks_each_voice` — a run
     holding two engines answers lines that all carry `@engine`, never a bare word;
   - in the model test file, `test_a_model_list_printed_by_two_families_states_which_family_offers_each_model`.
2. Make the listers ask the run through `Speech` (which already states the model as soon as more than one instance is held,
   through `Voice.spoken_as`) rather than reading one family's words, and make `/api/tts/voices` and the MCP voice resource
   do the same. A run holding one family's one model keeps answering bare words, so the current tests stay green — that is
   the behavior these two tests must not break.
3. Verify both test files, then `uv run python -m pytest tests -q` for the whole suite (this task touches the entrances),
   `ruff format` on what was touched, commit: `feat(tts): the voices and models printed name their family`.

## Task 6 — Spoken for real, with the weights in hand

Nothing here is a test; it is the measurement that says the wiring above speaks. **Network and about 300 MB are needed**, so
this task is run on its own and every number from it is reported as measured on this machine on this date, per `AGENTS.md`
rule 9.

1. `uv sync --extra tts-all` (already done in Task 1; stated so the record is complete).
2. ONNX path: fetch the model and voices files, place them under the folder Task 2 looks at, and bring the family up
   directly:

   ```bash
   uv run --no-sync python -c "from huggingface_hub import snapshot_download; \
     print(snapshot_download('kokoro-onnx/Kokoro-82M'))"
   ```

3. Torch path: `uv run --no-sync python -m ziomek.cli --list-tts-voices` before and after the weights land, so the record
   says what a family answers with nothing downloaded and what it answers afterwards.
4. Start a run holding both families (`ziomek --dev --tts-models pocket_tts/english_2m_refl_2026-10,kokoro_onnx`) and ask
   each to say one line: `curl -s -X POST http://127.0.0.1:5004/api/tts/speak -H 'content-type: application/json' -d
   '{"text":"The machine stops.","voice":"<voice from that family>"}'`. State in the report what came back and what was
   heard; **what the operator hears is the evidence for audio, and anything about the sound is reported as unverified by
   me.**
5. Append the numbers (sizes, load seconds per family, sample rates as answered) to the spec file under a "measured"
   heading, and commit only `docs` here: `docs(tts): the two kokoro families are measured on this machine`.

## Done when

- Both families answer the protocol and appear in `families()`; a base install needs nothing from either package.
- `uv run python -m pytest tests -q` is green at the last commit, with its count and seconds quoted from the run.
- `uv run ruff format --check` is clean over the files touched by this plan.
- Task 6's numbers are in the spec, and anything about sound is stated as what the operator reported, not as what I heard.
