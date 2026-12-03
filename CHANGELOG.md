# Changelog

All notable changes to this project are documented here.

## [0.11.2] - 2026-12-03

### Fixed

- **The benchmark commands work in an installed distribution.** `ziomek benchmark run speed`, `ziomek benchmark store`
  and `ziomek benchmark diff` died there with `ModuleNotFoundError: No module named 'ziomek.benchmark'`, because the
  published wheel and sdist left `src/ziomek/benchmark/` out entirely — it is the one module folder with no
  `__init__.py`, and the build ships folders as packages (`only-packages = true`). A checkout never showed it: the
  import resolves there as an implicit namespace package, so the whole suite passed while the wheel answered nothing
  for nine call sites — six in `src/ziomek/cli.py`, one in `src/ziomek/stt/benchmark.py`, two in
  `src/ziomek/tts/accuracy.py`. Serving, voices and speech were unaffected. The folder gains its `__init__.py`, and a
  new test fails on any module folder under the package without one and on the namespace-package tell which hides the
  omission (`src/ziomek/benchmark/__init__.py`, `tests/test_the_built_distribution_holds_every_module_folder.py`).

## [0.11.1] - 2026-12-03

### Fixed

- **The kokoro extras can be published.** An upload of 0.11.0 was refused with `400 Can't have direct dependency:
  en-core-web-sm @ https://... ; extra == "kokoro"`. That direct reference had been added so the English spaCy
  model a kokoro run needs arrived at install time rather than being downloaded by `misaki` part way through the
  first line it phonemized; it is the only way to name that model at all, since it is on no package index under any
  spelling. It now lives in a dependency group (`[dependency-groups] kokoro-models`), which resolves into
  `uv.lock` and installs with `uv sync --group kokoro-models` without becoming a line of the wheel's metadata, so
  installs here stay deterministic and a published install falls back to the runtime download
  (`pyproject.toml`, `uv.lock`, `tests/test_publishing_keeps_direct_references_out_of_the_extras.py`).
- **A test no longer guards a dependency an index refuses.** The test which had asked whether the kokoro extra
  carries the model now asks whether any extra names a dependency by URL, so this upload failure fails a test
  instead of a release.

## [0.11.0] - 2026-12-03

### Added

- **A third kind of benchmark run.** `ziomek benchmark run speed` brings each named speech family up once, speaks
  the sample lines through every voice it is given, and prints wall time beside processor time with a realtime
  figure for each kind of text rather than one summed number which the longest paragraph dominated; the run is kept
  in the same store as the accuracy runs under a `kind` field, and a run of one kind is never listed as another or
  diffed against one (`src/ziomek/benchmark/speed.py`, `src/ziomek/benchmark/store.py`).
- **Two more speech families beside Pocket TTS.** One speaks from files held on disk and one through the torch
  package, each declared as its own extra (`pyproject.toml`); a single run can hold models of two families at once,
  a voice can state the engine and model it wants (`voice@engine/model`) and warns when it lands on another model,
  and the models a run holds are the models its voices are spoken by (`src/ziomek/tts/engines/kokoro_onnx.py`,
  `src/ziomek/tts/engines/kokoro.py`, `src/ziomek/tts/speech.py`).
- **A printed voice list which tells the truth about itself.** `ziomek --list-tts-voices` names which family each
  name belongs to, reads a family's names from its own voice bundle instead of loading the model, and says out loud
  when a family holds voices this machine has not fetched; `ziomek --fetch-voices` brings such a catalogue down
  (`src/ziomek/cli.py`, `src/ziomek/tts/engines/__init__.py`).
- **A scheduler which spends only the time the machines in front of it have earned**, and voices and faces drawn at
  random among what nobody else is wearing, with a participant's starting voice settable
  (`src/ziomek/scheduler/elapsed.py`, `src/ziomek/roster.py`).
- **A stored run states what it measured**: which speech models and which hearing models, and where each
  measurement row's words came from (`src/ziomek/benchmark/store.py`).
- **`ziomek benchmark save FILE --kind {accuracy,speed}`** keeps a results file written elsewhere, and the store
  module's own entry point hands over to that command instead of keeping a second table which had begun to drift
  from it (`src/ziomek/cli.py`).

### Changed

- The benchmark flags say which kind of model each names — `--tts-models` and `--stt-models` — and plain `--models`
  is refused rather than guessed at, in the store's flags as well.
- Figures are stated for each line measured, so a category holding one 322-word paragraph and five short sentences
  cannot read as one measurement (`src/ziomek/tts/accuracy.py`).
- **A plain test run is minutes, not eight.** Tests which start a whole app are marked `long`, and a test's app no
  longer wakes a listener unless the test asks to hear one: `uv run pytest -m "not long"` is the fast check and
  `uv run pytest -m long` the tail. `addopts` was deliberately not used, because CI runs with coverage.
- Pocket TTS moved to 4.0.1.

### Fixed

- **Exit codes now mean what happened.** A measurement which produced nothing leaves 1, a store command which
  refuses its ask leaves 1, a model word naming no family here is refused before any weight is touched, and a round
  trip which heard nobody — or named a listener the engine cannot raise — fails instead of speaking for real,
  writing its CSV and leaving the shell answering 0 (`src/ziomek/cli.py`).
- **Audio made while no listener was running is kept**, written out and marked `unheard`, instead of being asked of
  a listener which is not there and killing every voice with `'NoneType' object has no attribute 'transcribe_chunk'`;
  a voice which refused to speak is named in the run it left, and a run which measured nothing says so and names why
  (`src/ziomek/tts/accuracy.py`).
- **A family which could not read its weights reads as failed**, including on the status page, rather than going on
  saying it was still loading (`src/ziomek/tts/speech.py`); a word naming a family brings *that* family up instead
  of whichever one happens to be installed first, so figures are no longer filed under a model nobody measured
  (`src/ziomek/tts/speech.py`).
- **The page opens only when the run asks for it**, and a test which would open a browser fails rather than opening a
  tab (`src/ziomek/browser.py`, `src/ziomek/cli.py`).
- **One sound at a time includes stopping the stream it wrote**, so a second sound cannot begin while the first is
  still being stopped (`src/ziomek/tts/backends/raw_stream.py`).
- **A named model folder reaches the engine with the keyword it takes**: `download_model(..., download_root=…)` passed
  `model_dir=`, which faster-whisper does not accept, so naming a folder raised `TypeError` before a byte was
  fetched (`src/ziomek/stt/__init__.py`).
- **The kokoro extras carry what those packages fetch or need mid-run** — the spaCy model and the module misaki
  imports — so `uv sync --extra kokoro` leaves a working engine on a clean machine instead of a
  `ModuleNotFoundError` partway through first use (`pyproject.toml`).
- A run is listed once and no run overwrites another (`src/ziomek/benchmark/store.py`); the voice page shown with no
  run built asks where the app points (`src/ziomek/api/tts.py`); and a roster call built on its own asks the cache
  directory it was given for the names it offers (`src/ziomek/roster.py`).

## [0.10.0] - 2026-11-19

### Added

- Read state is the entries a caller said it read, kept per participant, so a caller answered with part of the record is not assumed to have read the rest. One tool names the entries it read and another answers what has not been answered with; being answered records nothing as read. (`src/ziomek/roster.py:60`, `:104`; `src/ziomek/mcp/tools.py:241`, `:590`, `:193`, `:627`; `01776b60`, `cf09fe72`, `34638081`, `b20711d2`)
- What counts as a message is decided by one definition, so the record read as a whole and the tool answering one participant cannot disagree. (`src/ziomek/messages.py:25`; `src/ziomek/mcp/resources.py:152`, `:635` of `src/ziomek/mcp/tools.py`; `406362de`, `99b43deb`)
- A part of the record keeps the moment it happened, so a marker for what was read is a time and not a place in a list. (`src/ziomek/messages.py:11`; `src/ziomek/roster.py:369`; `46159544`, `34e32798`)
- A change that states what it is for and what it shows is drawn without asking again, from what the page already has. The block each participant is drawn in is kept so one tile can be answered on its own; a signal that names a part still asks for that part, which is what a page that connects needs. (`src/ziomek/resources/static/signal.mjs:24`; `src/ziomek/resources/static/roster.mjs:24`, `:185`, `:209`, `:251`, `:571`; `858d7254`, `587c29b3`)
- An expression held for a period that never ends is answered by that period, through the same rule as a list that does not loop. (`src/ziomek/resources/static/frame_order.mjs:2`, `:9`; `9a0d891b`, `8b9427c4`)

### Changed

- The moment an entry is given is kept later than the one before it, so two messages noted in the same step can be told apart. The clock on this machine shows the same value for calls made close together, so a tie is given a moment a millisecond later — a moment that did not happen, accepted over losing lines a reader has already been shown. (`src/ziomek/messages.py:11`, `:19-22`; `1dbbd3ea`, `5a19b47b`)
- The held marker takes the width of the block it is drawn in, at 80% of the inner area. The share is written in CSS because nothing here computes it, so the string test stays for the shape of the page, one rule per selector — which is why the test for the color was narrowed to read only the color, as its name states. (`src/ziomek/resources/static/roster.css:56`; `c36eaa2a`, `8467699e`)
- The floor for `mcp` is raised to 2.3.0, because the project already resolves and runs on that line and a floor of 1.0.0 lets a fresh install pick something nothing was tested against. (`pyproject.toml:24`; `28c3c21e`)

### Fixed

- Showing or hiding the panel lays the tiles out again after the state of the panel is known, so the sizes on screen are not left from the last render. (`src/ziomek/resources/static/roster.mjs:430`, `:434`; `98ef0bbf`, `7228215b`)
- A rule given no entry answers with the frame that was answered for a participant instead of throwing, so an expression not in the mapping no longer stops the page. (`src/ziomek/resources/static/frame_order.mjs:9`; `tests/ziomek/resources/static/frame_order.test.mjs:55`, `:59`, `:63`; `f6827597`, `a280985c`, `e22cb47a`)
- A test that asserted nothing is unwrapped, so the file can be read as one test per behavior. (`tests/ziomek/resources/static/frame_order.test.mjs:34`; `2313ea98`)

## [0.9.0] - 2026-11-16

### Added

- A device name is read as the side of the sound path it words, so a request naming a kind can be answered without the table. Only the part before a parenthesis is read, because the other part names the driver and not the side. (`src/ziomek/tts/backends/device_type.py:5-6`, `:11`; `accac294`)
- A device ask answers with every device that carries the name instead of picking one, and an empty answer means nothing was named or nothing carries it. That keeps nothing-found apart from the system default, which a caller chooses only when it asks for it. (`src/ziomek/tts/backends/devices.py:11`, `:33`; `d8805f9e`)
- The rules that decide what a moment draws are kept in one part so they can be read as values: the frame to show, the frame for a view, the moment to use, and the time between frames. A list that does not loop stays where it reached, and a change of what a participant shows starts the moment at its first entry. (`src/ziomek/resources/static/frame_order.mjs:3`, `:14`, `:23`, `:30`; `051764b1`, `2fb97464`)
- A skin that states a time between frames now moves on the page, because a tile draws what its moment names and draws it again when the next frame is due. (`src/ziomek/resources/static/roster.mjs:290`, `:318`; `203e3693`)
- An expression stated without a period is kept until something else changes it, instead of ending at its own length. (`src/ziomek/avatar/state_machine.py:190-191`, `:274`; `a9508c4a`)
- A skin with five faces read from one sheet, each definition keeping the name it states. (`src/ziomek/resources/two-tone/`; `94feae2f`)

### Changed

- A period ends an expression at the moment it was asked for, so a period shorter than the expression's own length is what answers. (`src/ziomek/avatar/state_machine.py:235-238`; `301d6ece`)
- An expression of the same strength is not taken over by a trigger; the branch that let an idle expression be taken over by a button, an axis or the editor is gone. (`src/ziomek/avatar/state_machine.py:438-440`; `6c529cbe`)
- An unknown name is answered through one definition, so the tools that take a name cannot word it differently from each other. (`src/ziomek/mcp/tools.py:574`; `5b782331`)
- The opening of the README no longer names a product that is not here, and the gamepad section no longer points at a mapping table that was removed with it. (`README.md`; `e8a03580`)

### Fixed

- The time shown for a pause no longer freezes. A number that keeps moving after it was read is shown as the value plus the time since reading, so the page does not ask again for something that only moved. (`src/ziomek/resources/static/clock.mjs:2`, `src/ziomek/resources/static/roster.mjs:345`; `350d6002`)
- The period a call states now runs what clears the hold. (`src/ziomek/avatar/state_machine.py:235`; `067ab04f`)

## [0.8.0] - 2026-11-10

### Added

- The MCP tools are served without an extra being installed, because `mcp` is now a normal dependency. HTTP is the transport taken by default, `--mcp-stdio` stays as the way to choose stdio, and `--no-mcp` turns the tools off. A run with nothing stated on the command line reads the decision from `no_mcp` and `mcp_transport` in the config file, so a config file can keep a service out of a run.
- `resume` is the opposite of `hold`, so a pause started by an MCP call can end without the participant leaving the call. The tools listed are 17.
- Two tools answer what a call holds and which faces can be drawn, the list and a single name through one view, so a participant cannot be stated differently by either. A face the server did not build is refused at join, since a name that cannot be drawn would show as an empty box instead of being stated at the moment of joining.
- The app tells a connected page which part changed, at the points where it makes one: a join, a release, a line recorded, the end of a call, a hold and a resume. A page asks for the part it was told about instead of asking for the whole picture every second, asks for both when its connection is open again, and connects again after three seconds when it is lost.
- The rule that decides what to ask for stands on its own in `src/ziomek/resources/static/signal.mjs`, so a test can call it with values. A message the page was not written for is followed as nothing instead of stopping the page.
- A page shows that dev mode is on and what it measured: an indicator in the bottom corner, only on the page that carries its debug part, and the lines it prints are the same report it sends, so what a reader sees and what was stored cannot disagree. An indicator with an empty box now means no measurement was reached.
- The record answer states the line written for each participant from one definition, `written_by_agent()` in `src/ziomek/api/roster_view.py`, and the page reads it from there. The rule itself stays in `Participant.status_text`, because the avatar path needs the same value and cannot run a rule written for the page.
- A stacked window gives the roster a height to measure, so a window too narrow for two columns can draw at all, and the record keeps its own scroll instead of moving the whole page.
- The room is divided in whole frame counts: a track costs a frame plus the gap that follows it, padding takes space away before any track is counted, and a block is a whole number of tracks on each axis, so the size a tile is given and the size a page states are the same numbers. A block that cannot be halved without breaking a frame count stays as it is.
- Centering belongs to the row that holds the boxes, and a participant on hold has a row of their own. Text inside the name and the expression is centered, and both blocks stay level with each other. The marker for a participant on hold is read in the quiet color the page already uses for text that is not a participant's.
- CI runs the tests for the rules the pages count with, finding the test files itself.

### Changed

- A page holds only markup and the links to its parts. The rules are files a browser loads as modules from `src/ziomek/resources/static/`, answered by type (`text/css`, `application/javascript`), and each part is asked to start rather than starting itself, which is what lets a test read a part without a browser.
- The rule that sizes a skin is defined in one place, `src/ziomek/resources/static/fit.mjs`, and both drawing paths ask for it; `src/ziomek/resources/renderer.html` loads its script as a module so it can.
- A report states nothing it cannot measure. The field that gave a size for a cell is gone, since a grid counted in whole frames has no share of the room left over for a cell, and the values a page posts state the area that was measured, kept apart from what padding takes.
- A picture is put on a tile before it is placed. A fit is answered for every frame, because `DEFAULT_FIT` is `contain` at `src/ziomek/avatar/morda.py:21` and is used when a definition declares none, so the path that only says where a frame sits was taken for every skin and no picture was put on a tile.
- A tile does not repeat what the panel already records, since the lines of the record are shown in the panel.
- A name that could not be found is refused instead of falling back to the global avatar, so a caller can tell which face was changed. The wording for an unknown name is kept in one definition, so a tool that takes a name cannot state it differently from another.
- A page that could not be sent to is said in the log and not kept, since its handler was still reading and such a page never came back.
- An empty call has no end to it, so the end of a call is reported only when there was one. The quiet check runs every second and, for an empty call, reported a record change on every run, which is what the one-second transcript requests in the log were.
- `scripts/morda.py` decides a skin by the names that make one, so a folder holding definitions named for an avatar is treated as a skin the way the reader treats it, and the warning says what is missing instead of one file name.
- Format rules that cannot be read, or that do not read as JSON, are answered as a problem on the definition that needed them instead of stopping the run. A name claimed by another definition is reported with the file that carries it, and a source is read once instead of being opened to decide what it is and opened again to answer what it holds.
- Tests read the part they are about, name what a reader would see go wrong, and keep a string check only for what text can prove; a check that asserted two behaviors is now two checks. The page is not touched before it is started, so the click handlers and the label are set up when the page asks for the view to start.

## [0.7.2] - 2026-11-05

### Fixed

- A closing brace that ended the loop drawing tiles early is gone from `src/ziomek/resources/roster.html` and from `src/ziomek/resources/roster_debug.html`; it came from separating the page from the part that states values. The rest of the loop body fell outside the loop, so the parser stopped at the brace that closes the function and the page script ran nothing at all: no participant count, no tiles, and no handler on the buttons.

## [0.7.1] - 2026-11-05

### Added

- The avatars defined by their own files are part of the repository, so a package built from a clean checkout ships them: `blue.morda.json`, `green.morda.json`, `orange.morda.json`, `purple.morda.json`, `red.morda.json` and `teal.morda.json` in `src/ziomek/resources/single-frame/`. Before this only `morda.json` and `sheet.png` were tracked there, so a wheel built elsewhere carried the original skin and not the bundle.

## [0.7.0] - 2026-11-05

### Added

- Cells are sized from the room as measured rather than from a fixed minimum. The grid is divided by splitting the biggest block along its longer edge until there are as many blocks as there are names to draw, so the number of cells matches the number of participants instead of overshooting to the next whole grid. Grid tracks stay whole numbers of pixels and a block spans a whole number of tracks, which is how a split becomes a span, and blocks of the same size are taken in position order. A tile is capped at the largest size a whole number of frames fits into, because pixels stay even only under whole-number scaling, and the smallest frame among the skins present is used so every tile on the page is measured the same way. A capped tile stays in the middle of its cell, and a tile keeps its own size when no frame size was read for its skin.
- A page can state what it measured. It asks through a function it does not define, and `src/ziomek/resources/roster_debug.html`, served instead of `roster.html` only when the server runs with `--dev`, is the part that carries the values to `POST /api/debug/render`. The report states the room, the base cell, the frame size and the whole frames it fitted, and each block with the place it took in the grid and the size its own tile was given; a page that drew one block states no blocks, since that block is the whole grid the cell part already describes. A report that changed nothing is not sent again.
- `debug_get_render_state`, the first tool carrying a `debug_` prefix, answers the last report kept in memory. It is not listed outside dev mode, since a tool that cannot answer should not appear in a client's list, and a call made anyway is refused. Nothing is persisted.
- `src/ziomek/dev_mode.py` keeps the mode as one value, read both by the paths that answer only in dev mode and by the choice of which page is served, so a page that states values is only given where something can read them back.
- A bundle can hold several definitions, each named for one avatar as `<name>.morda.json`, and all of them are read from one folder or one `.morda` archive. They are answered in the order they are read: the file at the top first, then the names for avatars in name order, which is what decides who keeps a name they both claim. A definition that does not read is answered as its error without stopping the other definitions in the same bundle, and each error names the definition it came from. `scripts/morda.py` still writes one definition per archive, so a bundle holding several is outside its scope.
- The panel follows to the end only when the viewer was already there, since the position is read before a line is added. A position within four pixels of the bottom counts as being at the end.

### Changed

- The requirement that a definition has something to show for a name it does not cover points at an expression named `neutral` instead of a frame called `neutral`, because expressions reference a frame by name and a frame is not required to carry that name. A definition that states no fallback has to state that expression, and the fallback resolves through the first entry the expression states.

### Fixed

- A long run of characters with no space in it breaks inside the boxes instead of pushing past them, which is what made the page scroll sideways.
- `src/ziomek/resources/morda.schema.json` no longer carries an identifier pointing at a domain we do not hold. The schema is read as data and nothing reads that identifier, so this changes no behavior.

## [0.6.0] - 2026-11-04

### Added

- Drawing follows the definition. The registry builds from the definitions found in `skins_dir`, a cell is cut from its sheet and a frame that names a file is read as its own picture, so nothing is skipped by the registry; each page places what it was given inside the box it draws.
- `object-fit` for a definition, with the values `fill`, `contain`, `cover`, `none` and `scale-down`, defaulting to `contain` as applied by the reader; a target states its own in the object form. Frames are placed from the centre and scaled with nearest neighbour so pixels do not blur.
- `/api/avatar/image` answers one image by name with its size, for a frame that names a file.
- Two audio backends, `raw_stream` and `raw_stream_overlap`, chosen with `audio_backend`. The second sums samples at the position they are heard and scales only a region that would pass full scale. A stream that shows no space for 1 second, or holds samples for more than 5 seconds, is reported once per sound.
- A voice and a face are drawn in order for a name that is not in a pool entry, skipping what the call holds, and the pair is remembered for that name, so a rejoin gets the same voice and face.
- The join entry records the voice and the face assigned to a name. The transcript panel shows them in its own color, and the saved file writes the same words as text, since a color cannot show there.
- `src/ziomek/tts/voices.py` is one source for the voice names, read by the API and by the MCP resource; the status endpoint answered a shorter subset before.
- An icon served at `/favicon.svg` (`src/ziomek/resources/favicon.svg`) and linked by the three pages.

### Changed

- `/api/avatar/sprite` answers for one skin: the grid, the sizes and the frames each expression shows come from its definition, so nothing is inferred from the ratio between height and width; `src/ziomek/avatar/sprites.py` is gone.
- A tile carries the frame to draw (its kind, position, placement and size) instead of a row number.
- A request returns before the device has taken the samples. Single-shot playback waits for the device instead of guessing a duration, overlapping playback is not stopped before the device has taken what it was given, and the wait is for the space measured when the first sample was written.
- `AudioPlayer.play()` routes to mixing when another sound is on the device and the backend reports mixing; what is on the device is counted under a lock.
- An action line states only what happened, because the name belongs to the block that holds it.
- The corner labels of a tile are painted above its avatar and placed at the same inset as the text.
- The page uses the image address the server answers with instead of building another prefix around it.

### Fixed

- Tools that take no arguments answer a call (`src/ziomek/mcp/tools.py`), since the dispatch path passes arguments to every handler.
- The config resource no longer reports a level, which settings does not have; its test builds real settings instead of a stand-in that answers any name.

## [0.5.1] - 2026-11-03

### Added

- The skin format: a definition file `morda.json` in a skin folder, or an uncompressed tar archive (`.morda`) carrying the image files and that definition. A definition names the skin, states the sheet grid or the single frame, says which frames belong to each expression, the order they are shown in and the interval between them, and names a fallback used when the requested expression is not there. `scripts/morda.py` packages a skin folder into an archive and warns when the definition is missing.
- `src/ziomek/resources/morda.schema.json`, the machine-readable schema for a definition, checked with `jsonschema` (now a dependency). A definition is reported with all its problems listed together, and a sheet whose picture does not match the grid it declares is not read.
- Name lists in the package resources: every file ending with `.names.json` is read as one pool of names (`polish_male.names.json`, `polish_female.names.json`). A name already used in the call is not picked, the least used name is picked next, and a file that cannot be read is reported as an error without stopping the other files.
- `skins_dir` in the settings, where regular skins are looked up (default `skins`), with the package resources read first, so the default skin keeps a name it claims and a skin that claims it again is registered with a suffixed name.

### Changed

- The default skin is its own folder, `src/ziomek/resources/single-frame/`, with its definition and its sheet instead of a single PNG file. Its definition maps the same rows as before, so nothing about what is drawn changes.
- `roster_avatar` names a skin instead of a file path and defaults to `single-frame`; an entry in `roster_pool` also names the skin that draws that participant's face, and a name that is not registered draws nothing.
- Each tile shows the row its own skin maps to for the expression that participant is showing, and the page asks for the sheet of that skin through `/api/avatar/sprite?skin=`.
- Names are taken in this order: the name a participant joined with, then a free entry in `roster_pool`, then any name from the loaded lists, then the words in `roster_words` as the second part.
- The baseline expression is named `neutral` instead of `idle`, which is what is used when the requested expression is not known.
- PNG dimensions are read through one helper (`src/ziomek/avatar/png.py`) shared by the registry and the reader, so a picture that is not a PNG is reported instead of read as bytes.

### Fixed

- An entry added to an archive carries its size, so a packaged definition reads back with content instead of as an empty entry.

## [0.5.0] - 2026-11-02

### Added

- A roster of participants for a call: join, hold, leave, and a page that shows one tile per participant with the expression of that participant
- A transcript panel on the roster page: the lines of the call in order, with the author kept, and a Save button that downloads them as Markdown or JSON
- `roster_transcript_default` in the settings, which decides whether that panel starts open or closed (a value outside those two words is read as `closed`); `roster_pool`, `roster_words`, `roster_quiet_for` and `roster_check_interval` carry the rules for names and quiet drop
- MCP tools `say`, `play` and `write`: `say` says as a participant and records the text unless `record` is set to false, `play` plays text with a voice without taking part in a call, `write` records text for a participant without producing audio

### Changed

- The HTML pages are served outside `/api`: `/roster` and `/avatar`
- The sidebar has a fixed width bound to the right side of the window, and the roster takes the rest of the window; below 900 px the stacked fallback is kept
- Tool descriptions state what a tool does instead of giving usage instructions, so `speak` became `say` and `play`

### Fixed

- The plugin manifest carries the same version as the project instead of claiming its own
- `-webkit-line-clamp` needs `display: -webkit-box`, so the ellipsis is drawn by the clamp instead of a marker written by JavaScript

## [0.4.3] - 2026-10-30

### Changed

- Data files (pages and sprite sheet) live in one folder, `src/ziomek/resources`, and the code builds paths from it
- Generated config files (`ziomek_config.yaml`, `ziomek_server_config.yaml`) are no longer tracked in git

### Fixed

- The release build: `[tool.hatch.build] only-packages` dropped data files from the sdist, and CI builds the wheel from that sdist, so `uv build` failed with `Forced include not found: src/ziomek/resources`; the force-include now applies to the sdist as well as the wheel
- Stale default port in the launcher scripts, which still showed `5003` instead of `5004`

## [0.4.2] - 2026-10-29

### Fixed

- Installed wheel ships the page assets and the sprite sheet through `[tool.hatch.build.targets.wheel.force-include]`; `only-packages` dropped them, so an installed package answered 404 for the avatar view under `uvx`
- Packaging guard test reads `pyproject.toml` with `tomllib` so data files cannot be dropped from the wheel again

## [0.4.1] - 2026-10-29

### Fixed

- Avatar view page restored, with `/api/avatar/ws` pushing the current expression to connected clients
- STT callbacks scheduled on the event loop captured at startup instead of the running loop
- The STT worker's shutdown-time connection error is logged at debug level only; genuine errors stay visible

## [0.4.0] - 2026-10-28

### Added

- `--no-stt` flag and `no_stt` config key; the STT engine is created only when the optional `stt` extra is installed, and the install hint names `ziomek[stt]` rather than the library alone
- CLI exits with an error when MCP flags are used without the `mcp` package installed
- `--no-browser` now works: the served avatar page is opened on successful startup unless it is set
- File-based transcription path (`start_from_file()`) for benchmarks and tests; microphone mode is unchanged for the server
- STT benchmark results record the voice used; summary and CSV group by voice, model, and category
- `ruff format` gate in CI, with formatting applied across the codebase

### Changed

- `--no-vscode` renamed to `--no-gamepad` (its only real effect was skipping gamepad polling); stale `no_vscode` keys in existing config files are ignored — breaking for flag users
- Default-port references corrected to 5004 in CLI help, the config scaffold, docstrings, and the pi-ziomek client defaults
- Benchmark per-iteration output moved to debug level; the summary prints the test text snippet
- `.gitignore` narrowed from all `*.csv` to `tts_accuracy.csv` plus `benchmarks/`

### Fixed

- MCP HTTP endpoint answers JSON-RPC at `/mcp` (it returned 405); the session manager runs inside the app lifespan; the info page moved to `/mcp/info`; `/mcp/sse` and `/mcp/message` stay as aliases
- RealtimeSTT worker processes are reaped on stop, so pytest no longer hangs at exit on Windows
- Audio handed to transcription is normalized float32 (int16 caused ONNX dtype errors)
- TTS model is loaded before the accuracy benchmark runs
- Missing `.close()` on FasterWhisperEngine suppressed during shutdown
- Third-party loggers (RealtimeSTT, whisper, ctranslate2, torch) silenced; stdout and stderr wrapped as UTF-8 for non-ASCII transcriptions
- pi-ziomek TTS client calls the endpoints the server actually exposes (`/generate`, `/speak`, `/voices`); unsupported `cancel()` and `getLastWavPath()` removed
- MCP server version reads from `VERSION` instead of a hardcoded string

## [0.3.0] - 2026-10-22

### Added

- Merged server and client into single process (port 5004)
- STT streaming endpoint via WebSocket (`/api/stt/stream`) for live transcription
- STT HTTP API: status, start, stop, transcribe, reconfigure, models endpoints
- STT engine reconfiguration at runtime (engine/model switching)
- Debug mode (`--dev`) with debug endpoints and debug webpage
- Verbose logging (`--verbose`/`-v`) with STT event logging
- Colored stdout logging (uvicorn-style) with JSON log files
- Log ring buffer with `/api/debug/logs` and `/api/debug/logs/clear` endpoints
- Version centralization via single `VERSION` file at repo root
- Automated release workflow on VERSION bump
- Health endpoint enriched with STT info, audio backend/device, cache stats
- Request ID middleware for structured logging
- `conftest.py` with STT engine cleanup fixture for test isolation
- MCP server implementation with 8 tools (speak, transcribe, start/stop listening, transcription, set/get expression, status)
- MCP resources (voices, models, expressions, config) with read-only default
- MCP HTTP transport with streamable_http_app() (port-based routing)
- Benchmark CLI: `ziomek benchmark run tts|stt` with --store flag
- Benchmark result store with versioned history (save, list, diff)
- TTS accuracy round-trip benchmark (Levenshtein ratio + WER metrics)
- STT quality benchmark (Levenshtein ratio + WER metrics)
- BenchmarkWav output with configurable output directory
- Pi Voice Assistant extension scaffold (keyword gating, gamepad, dashboard)
- Marketplace config (plugin.json, mcp.json) for Agent Plugins 1.0
- UTF-8 stderr wrapping to handle non-ASCII STT transcription output

### Changed

- Default port changed from 5003 to 5004 (merged server/client)
- CLI unified: `ziomek` instead of `ziomek server`/`ziomek client`
- Config file renamed: `ziomek_server_config.yaml` → `ziomek_config.yaml` (backward compatible)
- Default STT engine changed from whisper_cpp to faster_whisper (whisper_cpp segfaults on Windows)
- STT engine starts recording immediately on startup

### Fixed

- Async transcription callback handling via `asyncio.run_coroutine_threadsafe`
- `transcribe_chunk` timeout to avoid blocking on RealtimeSTT.text()
- Debug endpoint JSON serialization for STTState enum
- WebSocket tests with proper mock engine setup

## [0.2.0] - 2026-09-30

### Added

- Pluggable audio playback backend system with support for sounddevice, pygame.mixer, pyaudio, playsound, python-rtmixer, and noop backends
- Configurable device selection by index, name, or system default
- YAML config file loading with `ziomek_server_config.yaml` (current dir)
- Configuration precedence: CLI flags > environment variables > config file > hardcoded defaults
- `scaffold-config` subcommand to generate default configuration files
- `IBackend` protocol for extensible audio backends
- OpenAPI documentation for ziomek server -- Swagger UI at `/docs` and ReDoc at `/redoc`
- OpenAPI documentation for ziomek client -- Swagger UI at `/docs` and ReDoc at `/redoc`
- Pydantic schemas for API request/response documentation

### Changed

- CORS now uses regex pattern `http://localhost:\d+` for proper origin matching
- Server version now read dynamically from package `__version__`

### Fixed

- Type annotation for `VoiceStateCache.cache_dir` to accept `str | None`
- `test_cors` — CORS headers now correctly returned for localhost requests
- PNG sprite test data generation for `test_skin_load_sprite_from_file`
- Added `excited` expression to skin registry
- Import sorting across 8+ files

## [0.1.2] - 2026-09-28

### Changed

- Updated version bump
- Added `readme` field to `pyproject.toml`

## [0.1.1] - 2026-09-28

### Changed

- Version bump

## [0.1.0] - 2026-09-27

### Added

- Standalone ziomek package with TTS synthesis, avatar state machine, and gamepad integration
- VS Code extension for gamepad-controlled avatar with TTS
- Launcher scripts for server management
- CI build workflow and PyPI publishing workflow
- MIT license file
