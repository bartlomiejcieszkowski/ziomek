# Which model speaks

The app can speak with more than one model. Today one model answers, chosen by a path in settings: `src/ziomek/api/tts.py:49` passes it to `TTSModel.load_model(config=model_path)` (`src/ziomek/tts/engine.py:29`). A name has to decide which model answers, and a model that is not installed has to be reported rather than worked around.

## What is decided

1. **A name is what a model is known by, and a path is an override that says use these files instead.** Settings keeps the two as separate things already for listening: `stt_model` names a model and `stt_model_dir` names a place (`src/ziomek/config.py:137-138`). The same shape is used here. Precedence stays as it is — CLI > env > file > defaults (`src/ziomek/config.py:125`), so a name given as an arg takes the model over the name in settings. With nothing named, Pocket TTS answers as today, which keeps its tests green (`tests/tts/test_engine.py:6`, `tests/tts/test_api.py:16`).
2. **Which a name means for which model is decided by one definition, read through its export** (`internal/tests.md` rule 5). That definition is the part a test can read as a value offline. What a model does with the name — loading it, reaching HF on first use — is behind one call and is not read as a value test; a test for that reaches the network, so it is run on its own and reported as such (rule 9). Nothing in `src/` or `tests/` reaches a model or the network for TTS today.
3. **A model whose extra is not installed is reported, not loaded another way**, in the shape the listening extra already has: `def stt_installed() -> bool` answers whether the extra is present (`src/ziomek/stt/__init__.py:61`, through `find_spec("RealtimeSTT")` at `:63`), and tests state the report (`tests/test_stt.py:39`; `tests/test_server.py:95` — "The STT engine must not be created when the 'stt' extra is not installed"). The group is named `extra-tts` as the operator asked. The existing group has no prefix (`pyproject.toml:73-74`), so `extra-tts` and `stt` read differently — recorded, not changed.
4. **A file names a family, not one model** (the operator's word, m01019): `ming_tts.py` answers both Ming models because they are the same code with a different weight; a model name keeps its hyphens as a value (`Ming-3.0-tts-0.5B`, `Ming-3.0-tts-tiny`), so no name contains a dot. The first file after Pocket TTS names one model on its own: `kokoro.py`. Where these files live is not agreed — see below.
5. **Kokoro is the first model added after Pocket TTS.**
6. **A model answers what it produces: the format it writes and the languages it can speak** (the operator's word, m01081). The answer comes from one definition, read through its export, in the shape a voice list already has — one list that the API, the MCP resource and the roster all read, so the count cannot drift apart between them (`src/ziomek/tts/voices.py:3-5`). `/api/tts/status` (`src/ziomek/api/tts.py:21-26`, today `{"ready": ready, "voices": list(VOICES)}`) answers with what that definition says. In this repo the word "backend" names the audio output path (`src/ziomek/tts/backends/`), so a model is not called a backend here.

I cannot verify what these models produce — `kokoro` and `ming_tts` are not installed in this environment. A test can check that an answer comes from the definition and reaches the status endpoint; it cannot check that a list of languages is right, so the list is a claim we state, and the source of it is the open part below.

## Not agreed yet, so nothing here decides it

- **Whether a model name is read without case.** Case-insensitivity is stated for device names (`tests/tts/test_a_device_name_is_read_as_the_side_it_names.py:22`), not for a model name.
- **Whether voices stay one shape.** `src/ziomek/tts/voice.py:32` calls `get_state_for_audio_prompt`, which is Pocket TTS's, and `"default"` maps to `cosette` (`tests/tts/test_voice.py:38`). Whether another model answers that at all is not known from the repo — `kokoro` is not installed in this environment.
- **Where the files for a model live.** Nothing in `src/ziomek/tts/` names a folder for models today; `engine.py` is Pocket TTS's own file, and its tests read it as that (`tests/tts/test_engine.py:6`, `test_generate_raises_when_not_loaded` at `:13`). Nothing is decided about whether `engine.py` stays as the part that answers whichever model a name names, or whether each family answers on its own.
- **What a sample rate is for a model other than Pocket TTS**, which fixes 24000 (`src/ziomek/tts/engine.py:16`).
- **Which set of calls each model answers.** `src/ziomek/tts/generate.py:25` uses `model.ready`, `model.sample_rate` and `model.generate_audio(voice_state, text)`; a second model cannot answer that shape without a rule for it.
- **Where the values for what a model produces come from**: a list we state in the repo, which a test can read as values offline, or the package's own metadata, which cannot be read until the package is installed. The choice also decides whether a model whose extra is missing can answer at all.
- **Whether "format" includes the rate.** `src/ziomek/tts/generate.py:33` takes `model.sample_rate` and `src/ziomek/tts/engine.py:16` fixes 24000, so a format without a rate is not enough to write a wav here.
- **Whether an answer is asked for by the caller** (the status endpoint answers with it today) **or only stated by the model**, and what happens when a model cannot be reached.

## Tests first, in the order they ask for behavior

1. A name in settings decides which model answers, and a name given as an arg takes the model over the name in settings. Value tests through the export; the existing tests for the default path stay green.
2. A model whose extra is not installed is reported as not installed, not worked around. Read through the export, in the shape `tests/test_stt.py:39` states.
3. Which a name means for which model is decided by one definition, read through its export — including a name that no model answers for, which is reported instead of speaking through another model (the shape `tests/tts/test_the_device_named_in_settings_is_the_one_that_hears.py:110` states for a device).
4. A path given for a model is read as the files to use, not as a name to fetch. Value test through the export.
5. A model states the format it writes and the languages it can speak, read as values through its export. Which values, and where they come from, is the open part above — until it is answered there is no behavior to test, only data.
6. The status answer states what the model produces, in the shape `tests/tts/test_api.py:16 test_tts_status` reads today.
7. The load that reaches the network is run on its own and reported as such.

Nothing here is a test that reads a string in a file, except the entry in `pyproject.toml`, which is what an install shows as available.
