# Several speech engines in one run Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A run can hold several speech engines and several models of one engine at once, each answering its own voices, with a voice routed to the instance that can speak it.

**Architecture:** One file per speech family under `src/ziomek/tts/engines/`, each answering the same few calls and able to make a loaded instance. A `Speech` holder in `src/ziomek/tts/speech.py` keeps the instances of a run in the order they were named and routes a voice name to one of them. The API, the MCP resource, the MCP tools, the roster and the command all read that holder, so nothing keeps a second copy of a voice list.

**Tech Stack:** Python 3.12, FastAPI, pytest (`uv run python -m pytest`), `pocket-tts` (installed), `kokoro` (optional group `extra-tts`, not installed here).

**Spec:** [docs/superpowers/specs/2026-11-22-several-speech-engines-in-one-run-design.md](file:///C:/gh/ziomek/docs/superpowers/specs/2026-11-22-several-speech-engines-in-one-run-design.md), following [docs/superpowers/specs/2026-11-18-which-model-speaks-design.md](file:///C:/gh/ziomek/docs/superpowers/specs/2026-11-18-which-model-speaks-design.md).

## Global Constraints

- Several instances are loaded only when `--dev` is on (`src/ziomek/cli.py:220`, read through `get_dev_mode()` in `src/ziomek/dev_mode.py`). A run without it loads the first named and logs that it dropped the rest.
- A run without `--dev` must behave exactly as it does today, down to the answers its tests read.
- Voice names come from the engine that can speak them. Nothing new may write a speech family's voice names into this repo.
- The word "backend" stays with the audio output path (`src/ziomek/tts/backends/`). A speech family is called an engine, and a loaded model of one an instance.
- Optional install group is `extra-tts`; the existing `stt` group keeps its name as it reads (`pyproject.toml:73-74`).
- Line length 120; `uv run ruff format <files touched>` and `uv run ruff check src tests` before each commit; do not reformat files you did not change. Files keep the line endings they have.
- Tests run with `uv run python -m pytest <files>`. Plain `python` cannot import ziomek. A test that reaches a model or the network is run on its own and reported as such.
- Commits: Conventional Commits, imperative lowercase, subject ≤72 characters, always `--signoff`, never a `Co-Authored-By` trailer. Nothing is pushed and nothing is tagged.
- `AGENTS.md`, `HANDOFF.md` and the two design docs in `docs/superpowers/specs/` are untracked; do not add them to a commit.

## Review Focus

Each line is a behavior no task's happy-path test covers, with the test that pins it added to the owning task.

- A voice naming a model that is loaded only under `--dev` is asked for on a run started without it: it is refused, and the refusal names the instance it asked for — it does not go silent, and it is not spoken with another model. (Task 5.)
- Two instances can answer the same voice word (`cosette` exists in more than one Pocket TTS model): a bare name is heard from the first instance in the order named, and nothing errors about ambiguity. (Task 5.)
- An engine whose install is present but whose weights cannot be fetched: the app still starts, its status answers that instance as not up, and speaking with it is refused rather than raising through the route. (Task 4.)
- A run holding one instance answers `/api/tts/status` and `/api/tts/voices` so that today's tests still pass with only their imports moved — several instances must not change the single-instance answers. (Task 4 and Task 7.)
- Audio from an instance whose rate is not 24000 is written at that instance's rate: `src/ziomek/tts/generate.py` must never read a rate that is not the instance's own. (Task 6.)

---

### Task 1: What two instances cost on this machine

**Files:**
- Modify: `docs/superpowers/specs/2026-11-22-several-speech-engines-in-one-run-design.md` (the Constraints section)
- No test files.

**Interfaces:**
- Consumes: `TTSModel.load_model(language=...)` as used today in `src/ziomek/tts/engine.py:26-38`.
- Produces: measured numbers for the rest of the plan — nothing imports them.

- [x] **Step 1: Load two models at once and speak with each, in one process, on its own.** Done 2026-11-23 with `C:/Users/Bart/AppData/Local/Temp/measure_two_instances.py`. It reached models; the numbers are in the spec's Constraints. Two things worth knowing before writing code: `TTSModel.generate_audio` takes `(model_state, text)` — the state first, as `src/ziomek/tts/generate.py:28` already calls it — and `get_state_for_audio_prompt` returns a `dict[str, dict[str, torch.Tensor]]`, which is what an instance's `voice_state` must hand back.
- [x] **Step 2: Put the numbers where the plan's reader will look.** Done: the measured line is in the Constraints section of the spec (second instance costs about 137 MB of working set; a warm cache loads it in under a second; peak 645 MB with both speaking).
- [x] **Step 3: Remove the script.** Done — `git status --short` answers only `AGENTS.md`, `HANDOFF.md` and the two files under `docs/superpowers/specs/`.

Two models can coexist in one process on this machine, so the rest of the plan stands.

---

### Task 2: A speech family answers one set of calls

**Files:**
- Create: `src/ziomek/tts/engines/__init__.py`
- Create: `src/ziomek/tts/engines/pocket_tts.py` (content moves from `src/ziomek/tts/engine.py`)
- Delete: `src/ziomek/tts/engine.py`, `src/ziomek/tts/model_names.py`
- Modify (every file that names either old path, which is exactly these): `src/ziomek/cli.py:59-60`, `src/ziomek/config.py:53-62`, `src/ziomek/roster.py:13`, `src/ziomek/server.py`, `src/ziomek/api/tts.py:11`, `src/ziomek/mcp/resources.py:17`, `src/ziomek/tts/accuracy.py`, `src/ziomek/tts/benchmark.py`, `src/ziomek/tts/generate.py:11`, `src/ziomek/tts/voice.py:8`, `src/ziomek/tts/voices.py:45-57`
- Modify tests for their import only, asserting nothing new: `tests/test_accuracy.py`, `tests/test_stt_quality.py`, `tests/tts/test_benchmark.py`, `tests/tts/test_generate.py`, `tests/tts/test_the_model_named_in_config_is_the_one_asked_of_the_engine.py`, `tests/tts/test_voice.py`
- Move: `tests/tts/test_engine.py` → `tests/tts/test_the_pocket_tts_engine_answers_its_own_calls.py`; the folder-read tests in `tests/tts/test_the_models_that_can_be_chosen_are_read_from_the_engine.py` keep their names and read the family instead

**Interfaces:**
- Consumes: nothing from earlier tasks.
- Produces:
  - `class SpeechInstance(Protocol)` in `src/ziomek/tts/engines/__init__.py`: attributes `engine: str` and `model_name: str | None`, `key: str` (the model word, or the engine word when no model was named), `state: str` (one of `ready`, `loading`, `not_installed`, `failed`), `detail: str` (the reason, empty when it is ready), `ready: bool` which is `state == "ready"`, `sample_rate: int`, and methods `voice_state(self, voice: str) -> Any`, `speak(self, state: Any, text: str) -> Any`.
  - `@dataclass(frozen=True) class Voice` in the same file: fields `name: str` (the word the family knows it by), `engine: str`, `model: str | None`, and a `spoken_as` property answering `name` when a run holds one instance and `name@engine/model` when it holds several. One instance's voices are objects of this kind, so no reader builds a name by hand.
  - `class SpeechFamily(Protocol)` in the same file: attribute `engine: str`; methods `installed(self) -> bool`, `voices(self) -> list[str]` (the catalog of words that family can ever speak, read from its own package), `models(self) -> list[str]`, `languages(self, model: str | None) -> list[str]`, `load(self, model: str | None) -> SpeechInstance`. An instance answers `voices(self) -> list[Voice]` by turning that catalog into objects of its own — the rule is decided in the spec, item 9.
  - `def families() -> list[SpeechFamily]` and `def family_named(word: str) -> SpeechFamily | None` and `def installed_families() -> list[SpeechFamily]` in the same file.
  - `src/ziomek/tts/engines/pocket_tts.py` exports `ENGINE = "pocket_tts"`, `FAMILY: SpeechFamily`, and keeps the Pocket TTS wrapper class under the name `PocketTTSInstance` implementing `SpeechInstance`.

- [ ] **Step 1: Write the failing test that an engine answers its own voices.** New test in the moved Pocket TTS file, named `test_the_pocket_tts_engine_answers_the_voices_its_own_package_knows`: `from ziomek.tts.engines import family_named; pocket = family_named("pocket_tts"); assert "cosette" in pocket.voices() and "daan" in pocket.voices()`. It reads the package, so run it on its own and report it as such.
- [ ] **Step 2: Run it to confirm it fails** — `uv run python -m pytest tests/tts/test_the_pocket_tts_engine_answers_its_own_calls.py -q` expecting `ModuleNotFoundError: ziomek.tts.engines`.
- [ ] **Step 3: Write the failing test that the family list is read from one place.** In `tests/tts/test_the_models_an_engine_answers_are_read_from_the_engine.py`: with the Pocket TTS config folder patched to hold `made_up_model.yaml`, `assert family_named("pocket_tts").models() == ["english", "made_up_model"]` after patching, and a second test asserting `[(f.engine, m) for f in families() for m in f.models()]` includes `("pocket_tts", "english_2m_2026-10")`.
- [ ] **Step 4: Move the Pocket TTS file into `engines/pocket_tts.py`** and make its wrapper satisfy `SpeechInstance`: keep `load`, `ready` and `generate_audio`, set `sample_rate` from the loaded model when the model states one and fall back to 24000 otherwise, add `voice_state(self, voice)` that does what `VoiceStateCache.load_voice` does today (mapping `default` to `cosette`) and keeps its own state dict, add `key`, and state that the class answers the model it was loaded with. Give the family object the answers: `installed()` through `find_spec("pocket_tts")`, mirroring `stt_installed()` (`src/ziomek/stt/__init__.py:61-63`); `voices()` reading the package's own catalog (`_ORIGINS_OF_PREDEFINED_VOICES` in `pocket_tts/utils/utils.py:19`); `models()` moving the folder read from `model_names.model_choices`; `languages(model)` reading the leading word of the model's config file name (`english_2m_2026-10` answers `["english"]`, no model answers the default model's languages).
- [ ] **Step 5: Add `engines/__init__.py`** with the two protocols, `FAMILIES = [pocket_tts.FAMILY]`, and the three list functions.
- [ ] **Step 6: Replace every import of `ziomek.tts.engine` and `ziomek.tts.model_names`** with the new paths, delete the two old files, and update the tests that moved. Where a test asserted that a name for another engine raises (`voice_parts`, `name_without_engine`), keep it raising through the same words until Task 5 re-routes it — do not change what those tests assert in this task.
- [ ] **Step 7: Run the whole tts and cli suites**, `uv run python -m pytest tests/tts tests/test_cli.py tests/test_config.py -q`, and expect the same number of passing tests as before this task with no new failures. Then `uv run python -m pytest tests -q`.
- [ ] **Step 8: Format, check, commit.**

```bash
git add -A src/ziomek/tts tests/tts src/ziomek/config.py src/ziomek/cli.py src/ziomek/api/tts.py src/ziomek/mcp/resources.py src/ziomek/server.py
git commit --signoff -m "refactor(tts): a speech family answers one set of calls"
```

---

### Task 3: Several models are asked for as one list

**Files:**
- Modify: `src/ziomek/config.py:16-21`, the `one_model_answered` validator at `:58-62`, and `compose` at `:134-162`
- Modify: `src/ziomek/cli.py` (the `--tts-model` help text, which already accepts `=a,b`)
- Test: extend `tests/test_the_model_asked_of_the_engine_is_a_configured_knob.py`

**Interfaces:**
- Consumes: nothing.
- Produces: `Settings.tts_model: list[str]`, holding what was written, split on commas with empty entries dropped, each entry still able to carry `engine/model`. `Settings.compose(..., tts_model: str | list[str] | None = None)`.

- [ ] **Step 1: Write the failing test that a comma-separated setting becomes several entries.** In `tests/test_the_model_asked_of_the_engine_is_a_configured_knob.py`: `Settings.load` of `tts_model: pocket_tts/english_2m_2026-10, english_18m_2026-10` gives `["pocket_tts/english_2m_2026-10", "english_18m_2026-10"]`, and a run told `--tts-model=a,b` reaches `run_server` with both.
- [ ] **Step 2: Run it and confirm it fails** with the field answering one string.
- [ ] **Step 3: Make the field a list.** Default `[]`, a `field_validator(mode="before")` that accepts a string and splits on `,` with each part stripped and empties dropped, and keeps a list as given. Keep the refusal for naming a model list and a file path at once, extending its message to say how many models were named when more than one: `f"{len(self.tts_model)} models were named and model_path names a file; state one model with a file, not both"`.
- [ ] **Step 4: Run the tests and confirm they pass**, then run `uv run python -m pytest tests/test_config.py tests/tts tests/test_cli.py -q`.
- [ ] **Step 5: Format, check, commit** as `feat(config): several models can be named as one list`.

---

### Task 4: A run holds instances, and only `--dev` holds more than one

**Files:**
- Create: `src/ziomek/tts/speech.py`
- Modify: `src/ziomek/server.py:157-170` (what `create_app` builds) and the start-up load in `run_server`
- Modify: `src/ziomek/api/tts.py:21-41` (status and voices answers)
- Test: new `tests/test_a_run_holds_an_instance_for_every_model_it_was_named.py`; move the single-instance status assertions by extending `tests/tts/test_api.py`

**Interfaces:**
- Consumes: `families()`, `installed_families()`, `family_named()`, `SpeechInstance` (Task 2); `Settings.tts_model` as a list (Task 3).
- Produces: in `src/ziomek/tts/speech.py`:

```python
class Speech:
    def __init__(self, instances: list[SpeechInstance]) -> None: ...
    @property
    def instances(self) -> list[SpeechInstance]: ...
    def ready_instances(self) -> list[SpeechInstance]: ...
    @property
    def can_speak(self) -> bool: ...  # True when at least one instance answers ready
    def voices(self) -> list[Voice]: ...  # every voice this run can be heard with, in named order


class UnloadedInstance:
    """An instance the run was named and could not be brought up: it answers nothing and says it is not up."""

    state = "not_installed"
    sample_rate = None

    def __init__(self, engine: str, model_name: str | None, detail: str = "") -> None: ...

    @property
    def key(self) -> str: ...
    @property
    def ready(self) -> bool:
        return False

    def voices(self) -> list[Voice]:
        return []


def build_speech(models: list[str], allow_several: bool) -> tuple[Speech, list[str]]:
    """Make one instance per named model, in the order named; answer the entries that were dropped."""
```

  `build_speech` claims each entry by asking `installed_families()` in order for the family whose `models()` answers it, or `family_named(word)` when the entry states an engine word; an entry no family file knows at all raises `ValueError` naming it. An entry whose family is known but not installed, or whose `load` raised, becomes an `UnloadedInstance` in the list rather than being dropped — spec item 8, so the status answer says why nothing is spoken. With `allow_several` false and more than one entry, the first is used and the rest are answered in the second value.
- A family whose install is missing answers through `installed_families()` being empty for it, which is the shape `stt_installed()` already has (`src/ziomek/stt/__init__.py:61-63`), and its `UnloadedInstance` still states its `key`, so a caller can tell "not installed" from "no such name".
- `src/ziomek/server.py` module global `_speech: Speech | None`, set in `create_app` from `build_speech(settings.tts_model or [], get_dev_mode())`, logging a dropped list at WARNING with the words `several models were named; a run without --dev speaks with {first}, not {dropped}`.

- [ ] **Step 1: Write the failing tests, one per behavior.** In the new file: `test_an_instance_is_made_for_every_model_the_run_was_named` (two entries, `assert [i.key for i in speech.instances] == [...]`, Pocket TTS families only, no model loaded — patch the family's `load` through the module attribute so nothing reaches a model); `test_a_run_without_the_dev_flag_speaks_with_the_first_model_named_and_answers_the_rest_as_dropped`; `test_a_model_no_engine_answers_is_reported_rather_than_worked_around` (expect `ValueError` whose text names the entry); `test_an_engine_that_is_installed_but_could_not_be_brought_up_still_leaves_the_run_alive` (family whose `load` raises, `assert speech.can_speak is False and speech.ready_instances == []`).
- [ ] **Step 2: Run them and confirm they fail** with `ModuleNotFoundError: ziomek.tts.speech`.
- [ ] **Step 3: Implement `build_speech` and `Speech`** as in the Interfaces block, logging the dropped entries in `create_app` rather than inside `build_speech`, so the log line is the server's voice.
- [ ] **Step 4: Load every instance at start-up.** In `run_server`, replace today's single `_tts_model.load(...)` with a loop over `_speech.instances` calling each family's already-loaded instance, catching an instance that fails and logging it as a warning naming its `key` — the app must still start. Keep the existing lazy load on a speak request for an instance that is not up.
- [ ] **Step 5: Write the failing test for the status answer of several instances.** Extend `tests/tts/test_api.py`: with `_speech` patched to two fake instances, `GET /api/tts/status` answers `{"ready": True, "instances": [{"engine": "pocket_tts", "model": "english_2m_2026-10", "state": "ready", "ready": True, "detail": "", "sample_rate": 24000, "languages": ["english"]}, ...]}` and the existing `test_tts_status` keeps passing unchanged for one instance. Then `test_an_instance_still_coming_up_says_it_is_loading_not_absent` (a fake instance answering `state = "loading"`, asserting both `state` and `ready: False` in its entry) and `test_an_engine_that_is_not_installed_says_that_rather_than_merely_being_absent` (`state = "not_installed"`, its family word in `detail`).
- [ ] **Step 6: Answer status per instance** while keeping `ready` as the overall answer, so today's test still passes. Read `languages` from the family, and answer `state`, `ready` and `detail` off the instance. An instance whose family is not installed (`state = "not_installed"`), whose weights failed (`state = "failed"`, the error in `detail`) or that is still coming up (`state = "loading"`) is still in this list — an unavailable instance is answered, not hidden, and the word says which kind of unavailable it is (spec item 8).
- [ ] **Step 7: Run `uv run python -m pytest tests -q`** and expect no new failures; run the network-reaching step of Task 1 again only if it is needed to check start-up timing, and report it as such.
- [ ] **Step 8: Format, check, commit** as `feat(tts): a run holds an instance for every model it was named`.

---

### Task 5: A voice finds the instance that can speak it

**Files:**
- Create: `tests/test_a_voice_finds_the_instance_that_can_speak_it.py`
- Modify: `src/ziomek/tts/speech.py` (the routing method), `src/ziomek/tts/voices.py:40-57` (`voice_parts` stops judging engines), `src/ziomek/tts/voice.py:26-49` (the warn-and-speak rule goes), `src/ziomek/roster.py` (the join refusal asks the run)
- Modify: `tests/tts/test_a_voice_that_names_a_model_this_run_did_not_ask_for_is_still_spoken.py` — three of its four tests state the rule that retires here (`test_a_voice_naming_a_model_this_run_did_not_ask_for_is_still_spoken`, `..._says_which_model_it_is_spoken_with`, `test_a_voice_naming_an_engine_this_app_does_not_answer_is_not_asked_of_the_engine`); rewrite them to state the refusal, keeping names that say refused rather than warned. `tests/tts/test_a_voice_name_can_state_the_engine_and_model_it_needs.py` keeps the parts that still read and moves its other-engine assertion to the routing test. Also `tests/tts/test_voice.py`, `tests/test_a_join_that_names_an_engine_this_app_does_not_answer_is_refused.py`

**Interfaces:**
- Consumes: `Speech.instances`, `SpeechFamily.voices()`.
- Produces: in `src/ziomek/tts/speech.py`:

```python
def find(self, voice_key: str) -> tuple[SpeechInstance, str]:
    """The instance that can speak this voice name, and the name that instance knows it by."""
```

  Raises `ValueError` whose message names the voice key and the instance or engine it asked for. Also produces `def speaks(self, voice_key: str) -> bool` for the roster, which answers whether any instance of this run can speak the name.
- `voice_parts(name) -> tuple[str, str | None, str | None]` keeps its shape and no longer raises on an engine word; the judgement moves to `find`.

- [ ] **Step 1: Write the failing tests for the three routing rules**, one test each: exact `cosette@pocket_tts/english_18m_2026-10` goes to that instance; `cosette@pocket_tts` goes to the first instance of that family answering `cosette`; a bare `cosette` goes to the first instance in the order named that answers it. Then one test each for the refusals: `cosette@pocket_tts/english_24l_2026-10` when that instance is not among the run's raises with a message naming `english_24l_2026-10`; and `cosette@elevenlabs` raises naming `elevenlabs`.
- [ ] **Step 2: Run them and confirm they fail** (`AttributeError: 'Speech' object has no attribute 'find'`).
- [ ] **Step 3: Implement `find` and `speaks`** by walking `self.instances` in order: an exact key match first, then instances whose family matches the engine word and answer the voice word, then any instance answering the voice word. Read the voice word a family answers through that family's `voices()`, so no list here is copied. Raise with today's exact wording — `f"{engine} names an engine this app does not answer, so {name} names no voice"` for an engine word, and the model word plus "was not asked for this run" when the instance is not held — so the refusal tests written earlier pass without their assertion text changing. When a matching instance is held but not `ready`, the message states its `state` word and its `detail`, so "still coming up" and "not installed here" do not read alike.
- [ ] **Step 4: Retire the warn-and-speak rule.** Delete the warning branch in `VoiceStateCache.load_voice` (`src/ziomek/tts/voice.py:36-42`) and let the cache hold states for its own instance only. Change `tests/tts/test_voice.py` so the test that stated "spoken with the loaded model and warned" instead reads the refusal through `Speech.find`, keeping the behavior name about refusing, not about warning.
- [ ] **Step 5: The join refusal asks the run.** `Roster.join` calls `speech.speaks(participant.voice)` when a roster is given a `speech` to ask, and raises `UnknownVoiceError` with the same message text it raises today for an engine word nothing answers. Give `Roster.__init__` an optional `speech=None`, so a roster built by tests without a run keeps working, and pass the run's `_speech` where the server builds its roster.
- [ ] **Step 6: Run `uv run python -m pytest tests/test_a_voice_finds_the_instance_that_can_speak_it.py tests/tts tests/test_roster.py tests/test_roster_pool.py -q`**, then the full suite.
- [ ] **Step 7: Format, check, commit** as `feat(tts): a voice is routed to the instance that answers it`.

---

### Task 6: Speaking goes through the instance a voice routed to

**Files:**
- Modify: `src/ziomek/tts/generate.py:14-38`, `src/ziomek/api/tts.py:49-110`, `src/ziomek/mcp/tools.py` (the `play` handler and the participant voice path)
- Test: extend `tests/test_a_voice_no_engine_answers_is_refused_when_spoken.py`, extend `tests/tts/test_generate.py`

**Interfaces:**
- Consumes: `Speech.find`, `SpeechInstance.voice_state`, `SpeechInstance.speak`, `SpeechInstance.sample_rate`.
- Produces:

```python
def generate_wav(instance: SpeechInstance, text: str, voice: str = "default") -> tuple[str, float, int]
```

  returning the base64 WAV, its duration in seconds and the instance's own rate. The old `(model, voice_cache, text, voice)` shape is gone; no call site passes a model and a cache separately.

- [ ] **Step 1: Write the failing test that audio is written at the speaking instance's rate.** A fake instance answering `sample_rate = 16000` and `speak` returning a length-16000 array, spoken through `generate_wav`, gives `sample_rate == 16000` and a duration of `1.0`.
- [ ] **Step 2: Run it and confirm it fails** with the old signature (`TypeError: generate_wav() takes 4 positional arguments but 3 were given`).
- [ ] **Step 3: Rewrite `generate_wav`** to take the instance and route nothing itself: it calls `instance.voice_state(voice)` and `instance.speak(state, text)` and reads the rate off the instance. Raise `RuntimeError("TTS model not loaded")` when the instance answers `ready` false, as today.
- [ ] **Step 4: Route at the two speak entrances and in MCP `play`.** Each reads `_speech.find(voice)` first, so an unroutable name answers exactly as it does now (a 400 through `_cannot_speak`, an `is_error` tool result), then speaks with the instance `find` named. The participant voice path reads the participant's name and routes the same way, so a participant wearing a voice from one instance is heard from that instance.
- [ ] **Step 5: Extend the refusal tests** so each still asserts its stated answer, and add one test that a voice routed to the second instance is spoken by that instance (assert which fake instance was asked), not the first.
- [ ] **Step 6: Run `uv run python -m pytest tests/tts tests/test_mcp_tools.py tests/test_a_voice_no_engine_answers_is_refused_when_spoken.py -q`**, then the full suite.
- [ ] **Step 7: Format, check, commit** as `feat(tts): a voice is spoken by the instance it routed to`.

---

### Task 7: What an instance can speak is answered in one place

**Files:**
- Modify: `src/ziomek/api/tts.py:36-41` (`/api/tts/voices`), `src/ziomek/mcp/resources.py:55`, `src/ziomek/cli.py:57-64` (`list_voices_cmd`), `src/ziomek/roster.py:13` and the voice pool at `:162`
- Delete the hand-written `VOICES` tuple and `DEFAULT_VOICE` from `src/ziomek/tts/voices.py`
- Test: extend `tests/test_what_the_command_tells_the_run_about_the_voices.py`; new `tests/test_a_voice_list_is_answered_by_the_engine_that_speaks_it.py`

**Interfaces:**
- Consumes: `SpeechFamily.voices()`, `Speech.instances`, `Speech.find`.
- Produces: `/api/tts/voices` answering `{"voices": [...], "default": <the name a bare voice reaches first>, "instances": [{"engine": ..., "model": ..., "ready": ..., "voices": [...]}, ...]}` — today's two keys kept, `instances` added beside them (spec item 8). Every list in it is built from the `Voice` objects the instances answer, through `Speech.voices()`; nothing in this repo holds a voice word. The MCP resource answers that same object, so a tool caller can read which instance is not up. The roster's voice pool, when a run gave it a `speech`, is `spoken_as` of each voice the run can speak.

- [ ] **Step 1: Write the failing test that a family's voices come from that family.** In the new file, with the Pocket TTS catalog patched, `family_named("pocket_tts").voices()` answers exactly the patched names — so nothing in this repo holds a copy. Then `test_the_voice_list_a_page_reads_covers_every_instance_of_the_run` reading `/api/tts/voices` with two fake instances and asserting both lists and which instance the `default` names; then `test_a_voice_that_cannot_be_spoken_is_answered_with_the_reason_it_cannot`, which reads the same route with one instance answering `state = "not_installed"` and asserts that instance is in `instances` with its word and its state stated — a tool caller reads unavailability, and which kind, from there (spec item 8). Read the MCP resource answer in `tests/test_mcp_resources.py` for the same object.
- [ ] **Step 2: Run them and confirm they fail.**
- [ ] **Step 3: Answer voices and the resource from the run**, and print the same from `--list-tts-voices`, where no run exists: walk `installed_families()` and print `voice@engine` per installed family without loading anything, saying so in one log line when no family is installed. Keep `--list-voices` as the alias it is.
- [ ] **Step 4: Give the roster its pool from the run**, deleting `VOICES` and `DEFAULT_VOICE`; every former reader takes its answer from a family or from the run. The name a pool entry keeps is the name it was given — this changes no rule about remembered assignments.
- [ ] **Step 5: Run `uv run python -m pytest tests/test_what_the_command_tells_the_run_about_the_voices.py tests/test_roster.py tests/test_roster_pool.py tests/test_roster_view.py tests/test_mcp_resources.py tests/test_mcp_roster.py -q`**, then the full suite.
- [ ] **Step 6: Format, check, commit** as `feat(tts): what an instance can speak comes from that instance`.

---

### Task 8: The same voice heard through several models in one run

**Files:**
- Modify: `src/ziomek/tts/accuracy.py` (its `main`, its argument branch, and where it loads one model)
- Test: new `tests/tts/test_the_same_voice_can_be_answered_through_several_models.py`

**Interfaces:**
- Consumes: `build_speech`, `Speech.find`, `generate_wav`.
- Produces: the accuracy entry point accepting `--tts-model` as a comma-separated list and answering, for each named model in the order named, one row per voice: the model's `key`, whether it was up, and the file it wrote. Reached as `uv run python -m ziomek.tts.accuracy --tts-model=a,b`, and not added to the top-level `ziomek` command list.

- [ ] **Step 1: Write the failing test that several models are answered in one call.** With `build_speech` patched to return two fake instances and `generate_wav` patched to return a stated WAV string, assert two rows are produced, each naming its instance's `key`, from one call.
- [ ] **Step 2: Run it and confirm it fails.**
- [ ] **Step 3: Build the instances through `build_speech(models, allow_several=True)`** in the accuracy path — the tool is run directly by a person, so it is not limited by `--dev` — and loop over instances instead of loading one model. Report an instance that could not come up as a row saying it was not up, rather than ending the run.
- [ ] **Step 4: Run `uv run python -m pytest tests/tts -q`**, then the full suite, and run the accuracy tool itself with two small Pocket TTS models once, reporting it as a result that reached a model.
- [ ] **Step 5: Format, check, commit** as `feat(tts): one voice can be answered through several models in one run`.

---

## After the plan

- Full suite green, `ruff format --check .` clean for the files touched.
- A run without `--dev`: `/api/tts/status`, `/api/tts/voices`, `--list-tts-voices` and a normal call behave as they did before Task 2, which is what "prod does not change" means here.
- A run with `--dev` and two models named holds two instances, answers both voice lists, and refuses a voice that names a model it did not load.
