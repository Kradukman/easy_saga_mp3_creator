---
name: expert-gui-pyside-developer
description: GUI rules for writing or changing PySide6 (Qt) code in this project (Easy Saga MP3 Creator). Use before adding or modifying windows, tabs, widgets, dialogs, menus, signals/slots, waveform views, or translations under src/easy_saga/ui/. Builds on the expert-python-developer rules and adds the ui/ folder architecture (application / project / episode levels, then features; common/ for shared pieces), widget reuse, no over-engineering, fast/responsive and interactive UI, ease of use with drag and drop, a pretty look that never costs performance, and translations.
---

# Expert GUI PySide6 developer

**First apply every rule of the `expert-python-developer` skill**
(`.claude/skills/expert-python-developer/SKILL.md`): folder architecture, surgical changes,
explicit names, comments, code reuse, short functions. The rules below add GUI-specific guidance.

## 0. Folder architecture of `ui/`

The app has three levels (see `features_txt/00_architecture.txt`), and `ui/` follows them, so a
file is found from what it shows. **The level of a page is the level of the data it shows**: the
app's own settings, the whole project, or one episode. This extends the folder rules of
`expert-python-developer`.

```
src/easy_saga/ui/
├── main_window.py           # window: navigation sidebar + pages, menus (File, Go, Application…)
├── navigation/              # the project tree: navigation_sidebar.py, which elements it shows
│                            #   (navigation_layout.py, its dialog) and tab ↔ tree drag and drop
├── project_controller.py    # the open project (shared by every page)
├── main_menus.py, project_file_actions.py, appearance_controller.py, character_rename_flow.py
│                            #   window-level: menus, File actions, theme switch, rename across episodes
├── application/             # APPLICATION level (Settings…, View ▸ Sound library…): settings, shortcuts, AI
│                            #   later: sound_library/ (its algorithms will move to a shared core package)
├── project/                 # PROJECT level (sidebar, under the project)
│   ├── characters/          # the saga's characters across episodes, recording setups
│   └── actors/              # actors and their contacts, who plays whom
├── episode/                 # EPISODE level: episode_pages.py, episode_page.py (the feature tabs:
│                            #   Script | Rushes | Sound design | Edit and Mix (code: montage); inside a feature, "the feature's tabs")
│   ├── script/              # the Script tab: ScriptTab, read view, lists, menus
│   │   ├── editor/          # script editor, its toolbar, highlighting, page layouts and layout dialog
│   │   └── character_review/  # the episode's characters: similar names, setups, shared and group lines
│   └── rushes/              # the Rushes feature (rushes_section: Rushes | Characters): rushes, transcripts
│       └── characters/      # its Characters tab: each dialog's takes as clip blocks
│                            #   later: montage/ next to script/
└── common/                  # pieces used by several features: helpers, small generic widgets
```

- **One folder per level, then one per feature** (`project/actors/`, `episode/script/`); a feature
  gets sub-feature folders once it has 3 or more files of one kind (`episode/script/editor/`).
  Never deeper than `ui/<level>/<feature>/<sub-feature>/`. Reuse the `core/` names when they exist.
- **The `ui/` root** holds only the window-level pieces: `main_window.py`, its menus and actions (listed above),
  the project controller and `navigation/` (the project tree). Never put a new widget there "for now".
- **A level's own files** (e.g. `episode/episode_pages.py`) assemble that level's features: they may
  import their features' folders (`episode/script/`).
- **`common/`** holds what 2 or more features use (`background_task.py`, `collapsible_section.py`,
  `similar_names_panel.py`…). When a second feature needs a module, move it to `common/` (and update the
  imports) instead of importing across features. Nothing feature-specific goes in `common/`.
- **Import directions:** `main_window` may import any folder; a feature imports its own files, its
  sub-features and `common/`; `common/` imports no feature. Two features never import each other.
- **Every folder is a package** with an `__init__.py` whose docstring says what it contains.
- **Keep explicit file names** (`script_editor_toolbar.py`, not `toolbar.py`): a name must stay clear
  in an import, a traceback or a search, outside its folder.
- **Before adding a file**, choose its level and folder with these rules; if none fits, ask rather than
  add it to the root.
- Tests stay flat (`tests/test_<module>.py`), as in `expert-python-developer`.

## 1. Re-use code and widgets

- Before creating a widget, look in `src/easy_saga/ui/common/` and in the feature's folder for one that already does the job or can take a parameter.
- Widgets follow the re-use ladder of expert-python-developer § 5, in order: re-use the widget as it is, extend it
  (a parameter, a method useful to every user), inherit it for one feature's specific need, create a new one last.
- Prefer Qt built-ins over custom widgets: `QTableView`, `QListWidget`, `QFileDialog`, `QMessageBox`,
  `QProgressDialog`, `QSettings`, `QUndoStack`. Use `pyqtgraph` for the waveform and markers.
- Audio: read and analyze it in `audio/` (no Qt; soundfile, block by block, with a progress callback), play it with
  `QMediaPlayer` + `QAudioOutput` (see `ui/common/audio_playback.py`), draw it from min/max peaks with
  pyqtgraph (`setClipToView(True)`, `setDownsampling(auto=True, mode="peak")`, zoom and pan on time only).
- Reuse the language system as it is: `easy_saga.i18n.LanguageManager`, `self.tr(...)`, and a
  `retranslate()` method, called on a language change through
  `follow_changes(self, on_language_change=self.retranslate)` at the end of `__init__` (`ui/common/retranslation.py`;
  `on_palette_change` for light/dark). Never write a `changeEvent` for it (`tests/test_code_quality.py` checks).
  `retranslate()` needs no docstring: this rule says what it does (`tests/test_comment_structure.py` knows it).
- A feature's tabs are a `ViewButtonRow` (`ui/common/view_button_row.py`: Script, Rushes); a characters view is laid out
  like Script ▸ Characters (`layout_helpers.stack_vertically`, a `DataTable` per list, folding sections on the right).
- Time codes the user may send to someone are copyable: selectable labels, Cmd/Ctrl+C and a Copy menu in tables.
- When the same UI block appears twice, extract it once into a small widget class: in the feature folder,
  or in `ui/common/` when two features use it.
- Qt boilerplate has one helper each, in `ui/common/`: retranslation on language change (`retranslation.py`),
  choosing a color (`color_choice.py`), drawing highlight + search selections in a text view (`text_view_selections.py`),
  a two-level tree model (`two_level_tree_model.py`: characters and their setups). `tests/test_code_quality.py` checks it.
- **The shared homes of the UI** (search them first; most are checked by `tests/test_code_quality.py`):
  - a search over a list or table (Esc empties it) → `search_field.py` (`SearchField`, `filter_list_items`,
    `filter_table_rows`, `SearchProxyModel`);
  - an episode's characters with their recording setups (search + tree, Lines, Words, First scene) →
    `character_setup_list.py` (`CharacterSetupList`, model `character_setup_tree_model.py`; Script inherits the model);
  - files dropped from the computer → `file_drop.py` (`FileDrop`, `list_local_dropped_paths`); a tab, a list button or
    a tree node dragged → `navigation_element_drag.py` (`ElementDragStarter`, `ElementDropTarget`);
  - a right-click or choice menu → built by a `build_…_menu` method (tests read it), shown by
    `context_menu.show_menu` (opened only with actions, always freed);
  - a character's Rename / Same character as / Export → `character_menu.add_character_actions`;
  - a color square or dot icon → `color_icons.py`; a muted wrapping hint, explanation or status → `hint_label.py`;
  - a model download (size, state, Download / Cancel, progress) → `model_download_box.py` on the app's
    `model_download.py`; a cancellable one-at-a-time queue of background analyses → `background_queue.py`;
  - the app's data or cache folder → `app_folders.py`; a splitter that keeps its sizes → `remembered_splitter.py`;
  - a picture fitted to the width it is given (the logo) → `scaled_image_label.py`; pictures shipped with the app go
    in `ui/common/images/` (listed in `package-data`), small copies, never the full-size originals;
  - Space plays the audio block used last → `audio_block.install_space_to_play`;
  - a dialog's Close → `QDialogButtonBox(Close)` (placed and translated by Qt), never a hand-made button row.
- A shared piece used by one feature only stays in that feature's folder (e.g. `rushes/analysis_status_bar.py`,
  `sound_library/analyze_action.py`) and moves to `ui/common/` once a second feature needs it.
- How a line type looks (translated name, plural, colors, icon) comes only from
  `ui/episode/script/line_type_presentation.py`; what a line type does comes from `core/episode/script/line_types.py`
  (see `expert-python-developer` § 5b).
- A tab or window **assembles collaborators**; it does not hold the feature logic. A new feature in a big widget
  (`ScriptTab`, `MainWindow`, `ScriptEditor`) = a new collaborator module it owns (see `expert-python-developer` § 5c).

## 1b. Every table is the app's table (`ui/common/tables/`)

All tables look and act alike; `tests/test_code_quality.py` checks that every table is built on `ui/common/tables/`.
- **A list of rows → `DataTable`** (`data_table.py`; `DataTree` for rows with child rows), described by its
  `TableColumn`s (`table_column.py`: text, sort value, tooltip, italics, icon, alignment, width cap) and a key per row.
  `set_rows` rebuilds and keeps the chosen row; `replace_row` / `append_row` change one row in place (a transcript
  marked clip by clip); `set_row_filter` / `set_search_text` filter. Examples: Rushes ▸ Takes, the transcript,
  the dialog picker.
- **A view with its own model** (drag and drop of lines, several rows selected, a tree model) →
  `attach_table_behavior(view, get_row_at, choice_columns=…, width_caps=…, has_row_menu=…)` (`table_behavior.py`).
  Examples: the Script lists (`script_occurrence_table.py`), Project ▸ Characters, the sound library lists.
- **Columns are resizable, always**: never `setSectionResizeMode` (Interactive is set once by the behavior); columns
  are fitted to their content (capped) until the user drags them, the last one stretches.
- **Re-assign = pick from a list, one way everywhere**: a value chosen from a set (a take's kind, a voice, a line's
  character, an actor, a contact's kind) is a column's `choices` (`ColumnChoices` of `Choice`s: the current one
  checked, or in bold when it has an icon such as a kind's color dot). A **click on the cell** opens the list under
  it, and the **row's right-click menu** has the same list as a submenu (a table with its own menu, e.g. several rows
  selected, puts the same list in it). Several rows selected: the pick goes to all of them through the parent
  (`ColumnChoices.choose_rows`, `TableBehavior.list_rows_to_change`), never a per-table copy of that rule. No combo
  box in a cell (`openPersistentEditor`, `setCellWidget(QComboBox…)`),
  no double-click to pick a value.
- **Free text** (a name, a description, a line's text, a contact) is typed in place: double-click or F2
  (`TableColumn.edit_text`).
- Cmd/Ctrl+C copies the current cell in every table (the behavior gives it).
- **Rows dragged between tables** (a catalog into a list, a list reordered): `DataTable.enable_row_drag(mime_type,
  encode_rows)` and `enable_row_drop(mime_types, on_drop(data, position))` (`row_drag.py`: a line shows where they
  land); a list the user orders is `DataTable(..., is_sortable=False)`. Never a hand-made drag on a table.

## 1c. Every audio block inherits `AudioBlock` (`ui/common/audio_block.py`)

An audio block is a card that shows and plays one audio file: `RushBlock` (a rush, Rushes tab), `ClipBlock` (a clip of a
rush, Rushes ▸ Characters and Takes), `AudioPlayerBlock` (a sound, the sound library) and `RecommendationBlock`
(inherits `AudioPlayerBlock`, Sound design). `tests/test_code_quality.py` checks that the waveform, the playback, the
controller and the volume are created only in `AudioBlock`.
- **The parent holds what every block has**: its parts (`waveform_view`, `transport_bar`, `playback`, `volume` and the
  "Volume changed" note), the layout (a `header_layout` the block fills, wrapping or not; `add_below` for its own
  parts), the wiring (playhead, seek, Play / Stop / Zoom / Whole file / time code, `activated` for Space,
  `playback_started`), `show_audio` / `show_waveform` / `forget_audio`, **one block plays at a time in the whole app**,
  and `get_waveform_cache_folder` (the waveforms are cached).
- **A block changes what differs through the hooks**: `on_position`, `on_playing_changed`, `toggle_play_pause`, `stop`,
  `show_whole`, `go_to_time`, `build_waveform_menu`, `retranslate` (each calls `super()` when it adds to the usual).
  Its own parts go in its header or below (a transcript, a clip's kinds, a text field, a score).
- **Adding a feature to an audio block: first decide where it goes, and say it in the plan.**
  - Every block would want it → `AudioBlock` (e.g. a loop button, a playback speed, a keyboard shortcut on the
    waveform, a new way to change the volume, a marker on the waveform, the cache). It then appears in every block.
  - Only one kind of audio needs it → that block (e.g. a transcript line from a selection: rushes; trimming the clip's
    edges or its kind: clips; tags, "To use": library and recommendations). Two blocks out of four → the closest
    common parent, or `AudioBlock` with a switch only if the others would never be harmed by it.
  - Never copy a part or a wiring of `AudioBlock` into a block: override its hook instead.

## 1d. Every area inherits `DockableArea` (`ui/common/docking/`)

A part of a page (tree, table with its search, panel) or a page (a tab, a view) is an area: the user undocks it, merges
it in a window, docks it beside any other area of the app, and puts it back.
- **A new area**: inherit `DockableArea("feature.page.part")` and lay out in `self.area_body` (never `self`), or give a
  ready widget (`DockableArea(key, content=widget)`). Its key is a path: the part's key starts with its page's key. Its
  name goes in `area_titles.py`. A page reached by a tab or a button has `has_title_bar=False`, goes in an `AreaStack`,
  and its button opens it elsewhere (`page_buttons.py`).
- **In a layout, put `area.home`**, never the area; hide or show the home. A splitter keeps its sizes
  (`remember_splitter_sizes`). `tests/test_code_quality.py` checks both.
- **An area may be elsewhere while its tab is hidden**: "is it shown?" is `is_shown_anywhere()`, not `isVisible()`; what
  is done when the tab is shown goes in `refresh_if_needed()`. Parents: `iterate_logical_ancestors` /
  `is_logically_inside` (as if at home), not `parentWidget()` / `isAncestorOf`.
- Audio stops when its block is hidden (`AudioBlock.hideEvent`): a tab does not pause its blocks itself.
- Where areas are changes only in `ui/docking_controller.py`, through `dock_layout.py` (data, tested without widgets).

## 2. No over-engineering

- Build the simplest thing that meets the feature spec in `features_txt/`. No speculative options or settings.
- No custom frameworks, base classes, plugin systems, MVC layers or event buses "for later".
- No abstract base class for a single implementation. No factories for one widget.
- Write layouts in plain Python code (`QVBoxLayout`, `QFormLayout`); no `.ui` files unless asked.
- Use `QSettings` for user preferences; do not invent a config system.

## 3. Keep the UI thin

- Widgets display state and forward user actions. Logic (parsing, analysis, export) lives in
  `core/`, `audio/` and `ml/` and is called from the UI.
- One file per window, page, tab or dialog, in its level and feature folder, named after it:
  `ui/episode/script/script_tab.py`, `ui/project/actors/actors_page.py`.
- Connect signals with explicitly named slots (`_on_open_script_clicked`), not long lambdas.
  A short lambda is fine only to pass a fixed argument.

## 4. Fast and responsive application

- The app must feel instant: startup, tab switches and clicks react in under ~100 ms.
- Start fast: imports stay at the top of files (see `expert-python-developer`), so do no heavy work
  at startup; load ML models only when a feature is first used, once, and keep them in memory.
- Display large data efficiently: model/view (`QTableView` + `QAbstractTableModel`) for long lists,
  downsampled peaks for waveforms, and cached analysis results instead of recomputing them.
- Batch UI updates (block signals or update once per batch) instead of refreshing on every item.
- Never run long work (file analysis, speech-to-text, sound tagging) on the GUI thread.
  Use `QThreadPool` + `QRunnable`, or a `QObject` worker moved to a `QThread`, and send results
  and progress back with signals.
- Show progress (`QProgressBar` / `QProgressDialog`) and allow cancelling long tasks.
- One heavy AI job at a time for the whole app when it already uses every core (speech to text:
  `ui/common/speech_transcription.py`, an app-wide queue); the others say they wait. A model is downloaded
  only on the user's click, from its Tools dialog (Tools ▸ AI analysis…, Tools ▸ Rush analysis…), never from a feature
  view: there, a link to the dialog and the action disabled until the model is ready.
- Prepare an episode's tabs when the episode is first opened, not when a tab is clicked nor when the project opens
  (`ui/episode/episode_preparation.py`: the saved rushes' blocks, their files read, the clips linked, then the
  Characters, Takes and Montage tabs refreshed, with a progress bar): the user waits once, then every tab switches at once
  (measured 15–110 ms). Heavy pure-Python work in the background still slows the window (it shares the interpreter):
  never let it run behind a click if it can run at opening. Stop what plays when its tab is hidden.
- **Pre-save what can be pre-saved** (opening a project must not redo work): anything costly derived from files or
  from saved data is cached, keyed by what it was computed from, and reused at the next opening; recomputed only
  when its inputs changed. Done: the rushes' waveforms and saturations (`audio/waveform_peaks_cache.py`, the cache
  folder, keyed by path + size + modification time), the clips' linking (`linking_signature.py`: the episode saves the
  signature of its inputs; same signature at opening → not run), similarity scores (remembered for the session).
  Opening Tasheman went from 11 s to 1.9 s. A new costly step at opening gets the same treatment, measured.
- Never touch widgets from a worker thread; only emit signals.

## 5. Interactivity is key

- Every action gives immediate visible feedback (busy cursor, status bar message, progress, highlighted result).
- Show partial results as they arrive (e.g. transcribed lines, tagged sounds) instead of waiting for the whole task.
- Waveforms behave like an audio editor (`ui/common/waveform_view_box.py`): left-drag selects a passage, a click
  moves the playhead, Shift-drag / middle-drag / horizontal swipe pans, the wheel zooms, right-click opens its menu;
  a vertical drag changes the volume. A rush is played through `audio_playback.py` (QAudioSink fed by
  `audio/gained_audio_stream.py`), never QMediaPlayer: its volume cannot go above 1.0. Audio files are only read.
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
- Still offer a button or menu for every drag and drop action (keyboard users, discoverability): the keyboard ways
  and every other accessibility rule are in the `expert-accessibility` skill.
- Show where a drop will land (highlight the target) and refuse invalid drops visibly.
- Sensible defaults, clear labels, and tooltips on every non-obvious control.

## 7. Pretty, but never at the cost of performance

- **Visual design (colors, spacing, type, themes, the review checklist) follows the `expert-ui-designer` skill.**
  Colors come from theme tokens (`ui/common/theme/`), never from a hex value or a `setStyleSheet` in a feature file.
- Aim for a clean, modern, consistent look: one stylesheet (QSS) applied once at startup, consistent
  spacing, alignment and icons, and readable fonts. Light and dark mode should follow the OS.
- Performance wins over looks: no effect that slows the UI.
  - Avoid `QGraphicsEffect` (shadows, blur) on lists or large widgets, and heavy per-widget stylesheets.
  - Keep animations short and rare, never on large lists or the waveform.
  - Avoid custom `paintEvent` on many items; prefer delegates or built-in styling.
- If a visual change makes scrolling, the waveform or startup noticeably slower, drop it.

## 8. Translations and platforms

- Every user-visible string uses `self.tr("...")`, including dialogs and tooltips. After adding or changing strings:
  1. `.venv/bin/pyside6-lupdate $(find src/easy_saga -name '*.py' | sort) -ts src/easy_saga/i18n/easy_saga_fr.ts`
  2. fill in every `type="unfinished"` entry in French (keep `{0}` and line breaks); delete the `type="vanished"`
     entries of texts you removed;
  3. `.venv/bin/pyside6-lrelease src/easy_saga/i18n/easy_saga_fr.ts -qm src/easy_saga/i18n/easy_saga_fr.qm`, which
     must say "0 unfinished". Commit both files.
- Use `self.tr("Found {0} characters").format(count)` for dynamic text; never concatenate translated pieces.
- Cross-platform: use `pathlib.Path`, `QStandardPaths` and `QFileDialog`; no hard-coded paths,
  fonts or OS-specific shortcuts (use `QKeySequence.StandardKey`).

## 9. Test the GUI

- Test widgets with pytest using `QT_QPA_PLATFORM=offscreen` (see `tests/test_main_window.py`).
- Test behavior (labels after a language switch, a signal emitted after a click), not pixel layout.
- A drop is tested by calling the watcher's `eventFilter` with a built `QDragEnterEvent` / `QDropEvent` (Qt only
  delivers drops of a real drag). Keep its `QMimeData` in a variable until the event is used: the event only points
  to it, and a freed one crashes Python.
- Audio in tests: write small files with `soundfile.write` in `tmp_path` (WAV, AIFF, FLAC, OGG and MP3 all work).
