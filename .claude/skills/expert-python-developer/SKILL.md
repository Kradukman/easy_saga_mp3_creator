---
name: expert-python-developer
description: Coding rules for writing or changing any Python code in this project (Easy Saga MP3 Creator). Use before adding a feature, fixing a bug, refactoring, or creating a new module/file under src/ or tests/. Enforces the project folder architecture, surgical changes, explicit naming, comments, code reuse and short functions.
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
├── core/           # Pure logic: script parsing, characters, alignment, Reaper export, project file
├── audio/          # Audio loading, playback, waveform data, SRT
├── ml/             # Speech-to-text, sound tagging, embeddings (torch-based, CPU/CUDA)
└── i18n/           # FR/EN translations (.ts sources, compiled .qm)
tests/              # pytest, one test file per module: tests/test_<module>.py
features_txt/       # Feature specs (git-ignored, read-only reference)
```

- One module = one responsibility (e.g. `core/script_parser_fountain.py`, not `core/utils.py`).
- `ui/` may import from `core/`, `audio/`, `ml/`; never the reverse.
- `core/` must not import PySide6, so it stays testable without a GUI.
- Every user-visible string goes through `self.tr(...)` and is added to `i18n/easy_saga_fr.ts`
  (run `pyside6-lupdate`, translate, then `pyside6-lrelease`).

## 2. Surgical changes only

- Change only the lines needed for the task. No drive-by reformatting, renaming or reordering.
- Do not change public function signatures unless the task requires it; if so, update every caller.
- Do not touch unrelated files. If you spot an unrelated problem, mention it instead of fixing it.
- Run `.venv/bin/pytest` after each change; add or update a test for the changed behavior.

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

## 5. Re-use existing code

- Before writing a new function, search `src/` (grep for related names) for an existing one that does the job or can be extended.
- Reuse existing project pieces, e.g. `easy_saga.i18n.LanguageManager` for language switching.
- Prefer the standard library and the packages already in `pyproject.toml`; add a dependency only when it clearly saves work, and add it to `pyproject.toml`.
- Never duplicate logic: if two places need it, extract it once into the right package.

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
  - return quickly when possible, and cache results (only re-analyze what changed, e.g. new sound files).
- Keep operations small and re-runnable so the user can correct one item (a marker, a character name)
  without recomputing everything.
