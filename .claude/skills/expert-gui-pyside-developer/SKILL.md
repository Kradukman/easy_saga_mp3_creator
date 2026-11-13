---
name: expert-gui-pyside-developer
description: GUI rules for writing or changing PySide6 (Qt) code in this project (Easy Saga MP3 Creator). Use before adding or modifying windows, tabs, widgets, dialogs, menus, signals/slots, waveform views, or translations under src/easy_saga/ui/. Builds on the expert-python-developer rules and adds widget reuse, no over-engineering, fast/responsive and interactive UI, ease of use with drag and drop, a pretty look that never costs performance, and translations.
---

# Expert GUI PySide6 developer

**First apply every rule of the `expert-python-developer` skill**
(`.claude/skills/expert-python-developer/SKILL.md`): folder architecture, surgical changes,
explicit names, comments, code reuse, short functions. The rules below add GUI-specific guidance.

## 1. Re-use code and widgets

- Before creating a widget, look in `src/easy_saga/ui/` for one that already does the job or can take a parameter.
- Prefer Qt built-ins over custom widgets: `QTableView`, `QListWidget`, `QFileDialog`, `QMessageBox`,
  `QProgressDialog`, `QSettings`, `QUndoStack`. Use `pyqtgraph` for the waveform and markers.
- Reuse the language system as it is: `easy_saga.i18n.LanguageManager`, `self.tr(...)`, and a
  `retranslate()` method called from `changeEvent(QEvent.LanguageChange)` (see `ui/main_window.py`).
- When the same UI block appears twice, extract it once into a small widget class in `ui/`.

## 2. No over-engineering

- Build the simplest thing that meets the feature spec in `features_txt/`. No speculative options or settings.
- No custom frameworks, base classes, plugin systems, MVC layers or event buses "for later".
- No abstract base class for a single implementation. No factories for one widget.
- Write layouts in plain Python code (`QVBoxLayout`, `QFormLayout`); no `.ui` files unless asked.
- Use `QSettings` for user preferences; do not invent a config system.

## 3. Keep the UI thin

- Widgets display state and forward user actions. Logic (parsing, analysis, export) lives in
  `core/`, `audio/` and `ml/` and is called from the UI.
- One file per window, tab or dialog in `ui/`, named after it: `ui/script_tab.py`, `ui/character_merge_dialog.py`.
- Connect signals with explicitly named slots (`_on_open_script_clicked`), not long lambdas.
  A short lambda is fine only to pass a fixed argument.

## 4. Fast and responsive application

- The app must feel instant: startup, tab switches and clicks react in under ~100 ms.
- Start fast: import heavy modules (`torch`, `faster_whisper`, CLAP/PANNs) lazily, only when the
  feature is first used; load ML models once and keep them in memory.
- Display large data efficiently: model/view (`QTableView` + `QAbstractTableModel`) for long lists,
  downsampled peaks for waveforms, and cached analysis results instead of recomputing them.
- Batch UI updates (block signals or update once per batch) instead of refreshing on every item.
- Never run long work (file analysis, speech-to-text, sound tagging) on the GUI thread.
  Use `QThreadPool` + `QRunnable`, or a `QObject` worker moved to a `QThread`, and send results
  and progress back with signals.
- Show progress (`QProgressBar` / `QProgressDialog`) and allow cancelling long tasks.
- Never touch widgets from a worker thread; only emit signals.

## 5. Interactivity is key

- Every action gives immediate visible feedback (busy cursor, status bar message, progress, highlighted result).
- Show partial results as they arrive (e.g. transcribed lines, tagged sounds) instead of waiting for the whole task.
- Let the user listen, select and correct directly: click a dialog line to play it, drag markers on the waveform,
  keyboard shortcuts for play/pause and marking (space, arrows, M).
- Make edits reversible with undo/redo (`QUndoStack`) and never lose user work (autosave the project).
- Ask the user only when needed (e.g. "Dupont" vs "Dupond"), with clear choices, and never block them in a modal dialog for long tasks.

## 6. Ease of use and drag and drop

- The user should reach any action in as few clicks as possible, without reading a manual.
- Whenever drag and drop is possible, support it:
  - drop script files, audio rushes and sound library folders onto the window or the matching tab
    (`setAcceptDrops(True)`, `dragEnterEvent` / `dropEvent`, check the file extension before accepting);
  - drag sounds and exports from the app to the desktop or to Reaper (`QDrag` with `QMimeData.setUrls`);
  - drag to reorder or reassign items (dialog lines, takes) when it is natural.
- Still offer a button or menu for every drag and drop action (keyboard users, discoverability).
- Show where a drop will land (highlight the target) and refuse invalid drops visibly.
- Sensible defaults, clear labels, and tooltips on every non-obvious control.

## 7. Pretty, but never at the cost of performance

- Aim for a clean, modern, consistent look: one stylesheet (QSS) applied once at startup, consistent
  spacing, alignment and icons, and readable fonts. Light and dark mode should follow the OS.
- Performance wins over looks: no effect that slows the UI.
  - Avoid `QGraphicsEffect` (shadows, blur) on lists or large widgets, and heavy per-widget stylesheets.
  - Keep animations short and rare, never on large lists or the waveform.
  - Avoid custom `paintEvent` on many items; prefer delegates or built-in styling.
- If a visual change makes scrolling, the waveform or startup noticeably slower, drop it.

## 8. Translations and platforms

- Every user-visible string uses `self.tr("...")`, including dialogs and tooltips. After adding strings, update `i18n/easy_saga_fr.ts`
  (`pyside6-lupdate`), fill in the French, then compile it (`pyside6-lrelease`).
- Use `self.tr("Found {0} characters").format(count)` for dynamic text; never concatenate translated pieces.
- Cross-platform: use `pathlib.Path`, `QStandardPaths` and `QFileDialog`; no hard-coded paths,
  fonts or OS-specific shortcuts (use `QKeySequence.StandardKey`).

## 9. Test the GUI

- Test widgets with pytest using `QT_QPA_PLATFORM=offscreen` (see `tests/test_main_window.py`).
- Test behavior (labels after a language switch, a signal emitted after a click), not pixel layout.
