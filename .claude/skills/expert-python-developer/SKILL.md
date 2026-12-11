---
name: expert-python-developer
description: Coding rules for writing or changing any Python code in this project (Easy Saga MP3 Creator). Use before adding a feature, fixing a bug, refactoring, or creating a new module/file under src/ or tests/. Enforces the project folder architecture, surgical changes, explicit naming, comments, code reuse, one place per piece of logic (line types carry their logic), no god classes, and short functions.
---

# Expert Python developer

Apply every rule below whenever you write or modify Python code in this repository.

## 1. Respect the folder and file architecture

Put code where it belongs. Do not create new top-level folders without asking.

```
src/easy_saga/
├── app.py          # Entry point: creates QApplication, loads settings, opens MainWindow
├── __main__.py     # Allows `python -m easy_saga`
├── ui/             # PySide6 widgets and windows only (no business logic), by level (application,
│                   # project, episode) then feature:
│                   # see the folder rules of the expert-gui-pyside-developer skill
├── core/           # Pure logic (no PySide6), by the same levels as ui/, then feature:
│   ├── project/                # the project: model, storage, characters, actors, recording setups
│   └── episode/
│       └── script/             # an episode's script: shared models (script_line, script_element_type,
│           │                   #   classified_script…), structure, scenes, character identity
│           ├── loading/        # script files -> lines (script_loader, readers/ per format)
│           ├── analysis/       # line types: classifier, markers, cues, format profile, corrections, AI
│           └── editing/        # the editor's model: typed elements, navigation, clipboard,
│                               #   page layouts, Fountain export
│   │   └── rushes/             # an episode's rushes: transcripts and clip marks (rush_transcript),
│   │                           #   clips linked to the script's dialogs (dialog_matching)
│                               # later: episode/montage/, application/ (sound library)
├── audio/          # Audio files, no Qt: formats, header (rate, length), waveform peaks, time codes;
│                   #   read with soundfile, block by block (playback is Qt: ui/episode/rushes/)
├── ml/             # Local AI models on the CPU: embeddings, label re-ranking (onnxruntime + tokenizers),
│                   #   speech to text (faster-whisper: speech_transcriber.py);
│                   #   voice signatures (sherpa-onnx: voice_embedder.py);
│                   #   downloaded on demand, checked by SHA-256, results cached; shared by levels
└── i18n/           # FR/EN translations (.ts sources, compiled .qm)
tests/              # pytest, one test file per module: tests/test_<module>.py
features_txt/       # The user's feature specs NN_*.txt (git-ignored, read-only reference)
└── features_claude/ # Claude's status of each spec (same NN and order): DONE / PARTIAL / NOT DONE
```

- **Feature files:** the user's specs in `features_txt/` are never edited; Claude keeps their status files in
  `features_txt/features_claude/` up to date after every visible change (rules and format: `expert-software-architect`
  § 2b).

- `core/` mirrors `ui/`: a module goes in the level of the data it works on (project or episode), then
  in its feature folder (`core/episode/script/`). A feature gets sub-feature folders once it has 3 or more
  files of one kind (`loading/`, `analysis/`, `editing/`); modules used by several sub-folders stay at the
  feature root. Never deeper than `core/<level>/<feature>/<sub-feature>/` (a format's `readers/` excepted).
- Every folder is a package with an `__init__.py` whose docstring says what it contains; import names from
  their real module (no re-exports in `__init__.py`).
- One module = one responsibility (e.g. `core/episode/script/loading/readers/fountain_reader.py`, not `core/utils.py`).
- `ui/` may import from `core/`, `audio/`, `ml/`; never the reverse.
- `core/common/` holds the pure helpers every level shares (no Qt, no feature); `audio/` and `ml/` may import it,
  and nothing else of `core/`.
- `core/` and `audio/` must not import PySide6, so they stay testable without a GUI.
- Every user-visible string goes through `self.tr(...)` and is added to `i18n/easy_saga_fr.ts`
  (run `pyside6-lupdate`, translate, then `pyside6-lrelease`).
- Before a change whose files are not obvious, use the `expert-software-architect` skill to find them from
  `docs/architecture/` (feature map + generated code index); after it, regenerate the code index.

## 2. Surgical changes only

- Change only the lines needed for the task. No drive-by reformatting, renaming or reordering.
- Do not change public function signatures unless the task requires it; if so, update every caller.
- Do not touch unrelated files. If you spot an unrelated problem, mention it instead of fixing it.
- Run `.venv/bin/pytest` after each change; add or update a test for the changed behavior.
- **A shared piece is tested once, in its own file** (`tests/test_<shared module>.py`): its rules and edge
  cases there; the tests of a feature that uses it check only what that feature adds (its wiring, its texts, its
  saving), not the shared rules again. Before deleting a feature's test as a repeat, check that the shared file
  covers it.

## 3. Explicit names

- Files, functions, variables and classes say what they are or do:
  `count_lines_per_character()`, `detected_dialog_markers`, `reaper_project_writer.py`.
- No vague names: `data`, `tmp`, `res`, `do_stuff`, `helper`, `utils`, single letters (except trivial loop indices).
- Functions start with a verb (`load_`, `parse_`, `detect_`, `export_`, `build_`); booleans read as questions (`is_improvisation`, `has_cuda`).
- Follow PEP 8: `snake_case` for functions/variables/modules, `PascalCase` for classes, `UPPER_CASE` for constants.

## 4. Comment the code

- Each module starts with a docstring explaining its role.
- Each public function/class has a docstring: what it does, arguments, return value, and raised errors when relevant.
- Inline comments explain **why** (a non-obvious choice, an algorithm step, a format quirk), not what the line literally does.
- Use type hints on every function signature.
- **Checked by `tests/test_comment_structure.py`** (empty allow-lists: write the docstring or the hint, never add an
  entry). Not asked: a docstring for a dunder method, a framework override (a capital letter in the name:
  `keyPressEvent`, `mouseDragEvent`), a property's setter, a method overriding one of easy_saga's base classes, and the
  convention methods documented once by the skills: `retranslate` (expert-gui-pyside-developer) and Qt's item-model
  `data`, `flags`, `index`, `parent`. The same rules make easy_documentation_creator's comment report
  (`../easy_documentation_creator`, `targets/easy_saga.toml`): run it before and after a maintenance change.

## 5. Re-use existing code

- **Before writing a class or a function, go down this ladder, in order** (search `src/` first, see "search for the
  same idea" below):
  1. **Re-use it as it is.** A class or function that fulfils the same functionality (the same job, even under
     another name) is called or instantiated, never rewritten.
  2. **Extend it** when it almost fits and the addition makes sense for every user: a parameter with a default that
     keeps today's behavior (`format_time_code(seconds, decimal_separator=".")`), a method, an option. Its current
     users stay unchanged. If the class would grow past the size limits (§ 5c), inherit instead.
  3. **Inherit it** when only one feature needs a specific new function or behavior: the subclass adds or overrides
     just that, and the parent stays generic (the audio blocks inherit `AudioBlock`; the rush queues inherit
     `CancellableTaskQueue` and give `build_task`, `on_succeeded`). For a function: wrap it, calling it from the
     feature's own function, instead of copying its body.
  4. **Create a new one** only when none of the above can work. Say why in its docstring or in the commit (what
     the existing pieces could not do). If a second user will need it, put it in its shared home right away.
- Reuse existing project pieces, e.g. `easy_saga.i18n.LanguageManager` for language switching.
- Prefer the standard library and the packages already in `pyproject.toml`; add a dependency only when it clearly saves
  work, following § 5a.
- Never duplicate logic: if two places need it, extract it once into the right package.
- **Search for the same idea, not only the same name.** Before writing a helper, grep for what it *does* (e.g.
  `linalg.norm`, `os.replace`, `unicodedata`, `SpellChecker(`), not only for a similar function name: copies of
  one idea often have different names. When you find one, ask the "parent or specific?" question: the shared home
  gets what every user needs (ladder step 2), and each user keeps only what really differs (a word pattern, a
  decimal separator), as a parameter, a subclass or a wrapper (step 3).
- **The shared homes of the core** (`tests/test_code_quality.py` keeps each idea in its home):
  - text folding, accents and ligatures (œ, æ, ß), words of a text → `core/common/text_folding.py`;
  - a file written whole or not at all, a JSON file read with a fallback → `core/common/file_writing.py`;
  - unit vectors and their dot product (embeddings) → `core/common/vectors.py`;
  - Reaper's formats (`core/reaper/`): text quoted for its files → `reaper_text.py`; a project read back →
    `reaper_project_reading.py`; folder depths (ISBUS) → `reaper_folders.py`; effect chains → `reaper_fx_chain.py`;
  - the effect plugins Reaper has installed and their presets → `core/reaper/reaper_plugins.py`, `reaper_presets.py`;
    Reaper's folder setting → `ui/common/reaper/reaper_settings.py`;
  - the French / English spelling dictionaries, loaded once → `core/common/spelling_dictionaries.py`;
  - a saved decision found again on its script line after edits → `core/episode/script/line_anchor.py`;
  - an ONNX model and its tokenizer on the CPU → `ml/onnx_session.py`;
  - a time code (any decimal separator) → `audio/time_code.py`.

## 5a. `pyproject.toml`

The one file for the package, its dependencies and the tools' settings. Commit it with the code that needs the change.

- **A dependency** (`[project].dependencies`):
  - only when it clearly saves work; under a comment saying which feature needs it (group with that comment);
  - a minimum version, the oldest tested (`"name>=x.y"`); no upper pin;
  - its license, and the license of any model it downloads, must be compatible with GPL-3.0-or-later (MIT, BSD,
    Apache-2.0, LGPL…); say it in the commit message;
  - it must have wheels for every Python of `requires-python` on macOS (arm64, x86_64), Windows and Linux; check with
    `.venv/bin/pip download --no-deps --only-binary=:all: --python-version 3.11 -d <scratch folder> "name>=x.y"`
    (and the newest Python);
  - then install it: `.venv/bin/pip install "name>=x.y"`.
- **Removing one:** grep that nothing imports it any more, then remove its line (and its comment if it was the last).
- **Test and lint tools** go in `[project.optional-dependencies] dev`, never in `dependencies`.
- **Data files:** a non-`.py` file read at runtime (`*.qss`, `*.json`, `*.qm`, icons…) is added to
  `[tool.setuptools.package-data]` in the same commit: the tests run from the source tree and would not notice,
  an installed app would break.
- **Tool settings stay here** (`[tool.ruff]`, `[tool.pytest.ini_options]`): no `setup.cfg`, `.flake8` or `pytest.ini`.
- **`version`** changes only when the user asks for a release.
- Check the file after a change: `.venv/bin/pip install --dry-run --no-deps .` must succeed.

## 5b. One place per piece of logic (the domain carries its logic)

The script is made of **line types** (scene, character, dialog, indication, sound design, music, note…).
What depends on the kind of line belongs to the line type, in **one** place:

- **Core**: `core/episode/script/line_types.py` — one `LineTypeSpec` per `ScriptElementType`: is it a direction, is it
  spoken, does it separate turns, is it laid out, does it have a list tab, what comes after Return / Tab, its Fountain
  writing, its default tag… Ask the catalog (`get_line_type(element_type).is_direction`); never write
  `if element_type == ScriptElementType.X`, a set of types or a dict keyed by type in another module. A new behavior
  that depends on the type = a new field in `LineTypeSpec`.
- **UI**: `ui/episode/script/line_type_presentation.py` — translated names (singular/plural), colors, icons.
- Same rule for other concepts: names of characters (comparison key, whole-word matching) in
  `core/episode/script/name_matching.py`; text formats in `text_format.py`; scenes in `script_overview.py`.
- Before writing a helper, grep `docs/architecture/code_index.md` for the concept; if it exists, use it; if a second place
  needs your helper, move it to the shared module instead of copying it.
- `tests/test_code_quality.py` fails when `ScriptElementType.<member>` is used outside the allowed modules (the catalog,
  the presentation, what produces types: readers, classifier, tests). Its allow-list only shrinks.

## 5c. No god classes

- A class has **one job**. A new responsibility goes to a **collaborator** the class owns (a small class in its own module:
  e.g. `ScriptFormatting` decides where formats go, `ScriptTab` only wires it), not to a new `# -----` section of a big class.
- Signs a class must be split: more than ~400 lines, several `# -----` sections, groups of methods that never use each
  other's state, a feature whose code is spread across the class.
- Limits checked by `tests/test_code_quality.py`: class ≤ 400 lines, module ≤ 600 lines, function ≤ 50 lines (aim for 30).
  A class's lines are its code: the lines of its docstrings (its own and its methods') are not counted.
  Classes over the limit today are listed there and may only shrink; never add to them — split first.

## 6. Avoid long functions

- Aim for functions under ~30 lines; one function = one task.
- Split long functions into well-named private helpers (`_parse_scene_heading()`), placed in the same module.
- Avoid nesting deeper than 3 levels; use early returns.
- Long-running work (transcription, analysis) must not block the UI: run it in a worker (`QThread` / `QThreadPool`) and report progress with signals.

## 7. Code is read more often than it is written

- Optimize for the reader, not for writing speed: clear and obvious beats short and clever.
- No dense one-liners, nested comprehensions or tricks; split them into named steps.
- All imports go at the beginning of the file, right after the module docstring. Never import
  inside a function, a method, a class body or an `if` block (this includes tests).
  Group them as in PEP 8: standard library, then third-party packages, then `easy_saga` modules.
- Keep a top-down order in each module: public functions first, private helpers below.
- Keep code consistent with the existing style so a reader never has to switch mental model.

## 8. Interactivity of the app is key

- Design logic in `core/`, `audio/` and `ml/` so the UI can react live:
  - process data incrementally (generators, per-item callbacks) so partial results can be shown immediately;
  - accept a progress callback and a cancel flag for every long operation;
  - return quickly when possible, and cache results (only re-analyze what changed, e.g. new sound files);
  - **pre-save what can be pre-saved**: a costly result derived from a file or from saved data is saved (a cache file
    keyed by the file's path + size + modification time, e.g. `audio/waveform_peaks_cache.py`), or signed by its
    inputs and the signature saved with the project (e.g. `core/episode/rushes/linking_signature.py`): the next opening
    reuses it instead of computing it again. Pure functions called again and again with the same arguments are
    memoised (`functools.lru_cache`, e.g. `measure_similarity`).
- Keep operations small and re-runnable so the user can correct one item (a marker, a character name)
  without recomputing everything.
