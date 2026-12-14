# Feature map (hand-written)

Where each feature lives, how its pieces talk, and where a typical change goes. Kept short and up to
date by the `expert-software-architect` skill. For the details of a module (classes, signals, methods,
who uses it), search `code_index.md` (generated). Paths are under `src/easy_saga/`.

Levels (see `features_txt/00_architecture.txt`): **application** (the app's own settings), **project** (the
saga: episodes, characters, actors), **episode** (one episode: Script, Rushes, Sound design, Edit and Mix, Finish).
`ui/` and `core/` follow these levels; `core/` never imports Qt widgets.

**Vocabulary** (the user's words → the code's):
- **feature tabs**: the top tabs of an episode, Script | Rushes | Sound design | Edit and Mix | Finish → "sections"
  (`ui/episode/episode_page.py`).
- **the feature's tabs**: inside a feature, e.g. the Script feature's Script, Scenes, Characters, Dialog,
  Indications, Sound design, Music, Notes, To check → "views" / view buttons (`script_view_selector.py`,
  `VIEW_KEYS`). "The Script tab" is the Script feature's full-script tab (editor or original text).

## Window and project

**Main window** — `ui/main_window.py`
The page stack (episode pages, Characters, Actors), window title, routing of every page key (`show_page`).
It connects everything (`_connect_menus` / `_connect_dialogs` / `_connect_pages` / `_connect_project`): when two
features must talk, the wire is here. Its collaborators:
- `ui/main_menus.py` (`MainWindow.menus`): menus (File with Settings… before Quit, shown in the app's menu on macOS;
  Go; Language, ending with Edit translations…; View, starting with Sound library…; Tools) and actions, registered shortcuts, texts. New menu action:
  `_add_action(menu, "id", QKeySequence)` + text in `MainMenus.retranslate` + handler in `MainWindow._connect_menus`;
  shortcuts registry: `ui/application/shortcuts.py`.
- `ui/project_file_actions.py` (`MainWindow.project_files`): new / open / save / save as, unsaved changes, reopen;
  File ▸ Open recent (`fill_recent_menu` on `aboutToShow`) from `ui/recent_projects.py` (QSettings list, 10 newest, kept
  by `ProjectController.open_project` / `save`, missing folders dropped).
- `ui/character_rename_flow.py` (`MainWindow.rename_flow`): rename dialog, merge question, Rename shortcut.
- `ui/navigation/navigation_layout_controller.py` (`MainWindow.navigation`): the tree layout (one place where it
  changes), "Move to tree / Hide" menus, Customize tree dialog.
- `ui/application/sound_library/sound_library_window.py`: View ▸ Sound library… (see Application level).
- `ui/appearance_controller.py` (`MainWindow.appearance`): theme, appearance and accent color chosen in View ▸
  Theme / Appearance or Settings ▸ General → applied, saved, shown in both; themes folder and reload.

- `ui/page_layout_editing.py` (`MainWindow.page_layout_editing`): create and edit the user's page layouts.

**Dockable areas** — `ui/common/docking/` + `ui/docking_controller.py` (`MainWindow.docking`)
Every area inherits `DockableArea` (`dockable_area.py`: title bar `area_title_bar.py`, `home`, shortcuts borrowed while
away); names in `area_titles.py`. `dock_layout.py` (data: trees of areas per home or window, JSON) is changed by the
controller (`undock`, `dock`, `put_back`, `put_everything_back`), then drawn by the hosts (`dock_host.py`: `AreaHome`,
`DockWindow`). Dragging a bar: `area_drag.py`. Pages: `area_stack.py` (speaks in areas, `page_needed`) and
`page_buttons.py`; `view_section.py` (`ViewSection`: a feature as view buttons over its pages — Rushes, Edit and
Mix, Finish). Saved in QSettings `docking/layout` at each change and at quit (with the main and library geometry).
- Episode: `EpisodePages.current_episode_changed` → the previous page's areas go home, the new page's take their place;
  `page_removal_started` before a page is deleted. Quit: `MainWindow.closeEvent` → `begin_closing` / `close` /
  `cancel_closing`.
- View ▸ Undock / Put everything back: `ui/docking_menu.py`. Script pages away: `script_docking.py`, `script_pages.py`.
- New area: the class or widget (high), `area_titles.py` (high), its page's layout (high); see the GUI skill § 1d.

**Project controller** — `ui/project_controller.py` (owned by the window)
Holds the open `Project` (core), merges what the episode pages report, autosaves, syncs the global
characters. Flow: `ScriptTab.episode_changed` → `EpisodePages.episode_changed` → `ProjectController._on_episode_changed`
→ `project_changed` → `MainWindow._on_project_changed` (title, sidebar, Characters/Actors pages).
- Model and storage: `core/project/project_model.py` (Project, Episode), `project_storage.py` (folder `.esaga`,
  JSON; analysis via `analyzed_script_json.py`), `project_characters.py` (global characters across episodes),
  `project_actors.py`, `recording_setups.py`.
- A new field saved with the project: model (high) + storage (high) + controller (mid) + `tests/test_project_storage.py`.

## Project tree (navigation) — `ui/navigation/`
- The app's logo above the tree: `sidebar_panel.py` (`SidebarPanel`: logo + tree in one panel, shown and hidden
  together) with `ui/common/scaled_image_label.py` (`ScaledImageLabel`, `APP_LOGO_PATH` →
  `ui/common/images/app_logo.jpg`, a light copy of `image/`'s logo): fitted to the tree's width at each splitter drag,
  its height capped to a third of the window.
- `navigation_sidebar.py`: the tree (project pages, episodes and their nodes), episode rename/reorder/import,
  right-click menus, element drops. Emits `page_requested(page_key)` → `MainWindow.show_page`.
- `navigation_layout.py`: where each element goes (tree / tab / hidden), saved in QSettings; page keys
  (`episode:<id>/section:rushes`, `.../scene:<line>`, `.../list:dialog`); translated element names.
- `navigation_layout_dialog.py`: View ▸ Customize tree…
- `ui/common/navigation_element_drag.py`: drag data shared with the episode pages (tabs, list buttons).
- `ui/common/text_scrolling.py`: `scroll_cursor_to_top_third` (text views).
- `ui/common/dialog_buttons.py` (`build_ok_cancel_buttons`, `build_close_buttons`: every dialog's bottom buttons),
  `save_path_dialog.py` (`ask_save_path`: a file of one type, its extension added), `dialog_picker_dialog.py`
  (`DialogPickerDialog.ask`: a script dialog chosen for a clip or a subtitle). Tables: `DataTable.edit_cell` and F2
  (the current cell, else its row's first typed-in cell) on every platform.
- `ui/common/retranslation.py`: `follow_changes` (language and light/dark changes of every widget, instead of `changeEvent`).
- `ui/common/color_choice.py` (`ask_color`), `text_view_selections.py` (`SelectionLayers`: highlight under the find
  matches), `two_level_tree_model.py` (`TwoLevelTreeModel`: the Characters models' tree plumbing).
- `ui/common/color_swatch.py`: `ColorSwatch(read_color, save_color)`, a color picked from the color menu (the montage's
  `MontageColorSwatch` inherits it).
- **Take colors** — `ui/common/take_colors.py` (defaults: `core/episode/rushes/take_kind_colors.DEFAULT_TAKE_KIND_COLORS`):
  `TakeColorFeature` (Rushes: every kind; Montage: Good, Bad, Improvisation), `read_take_color(kind, feature)` /
  `save_take_color`, shared (`take_colors/shared`, default on) or each feature's own; every change →
  `get_take_colors_notifier().colors_changed` → Rushes' dots repaint (`ClipBlock`, `KindFilterButton`, the takes table,
  the transcript view); `montage_settings.read_montage_colors` takes its three take colors from it. A new feature
  showing take colors → a `TakeColorFeature` member, its kinds and keys. Set in Settings ▸ General ▸ Take colors
  (`ui/application/take_color_settings.py`: the Same check box, one `TakeColorRow` while shared, else one per feature);
  `MontageColorButtons` also follows the notifier.
- **Configuration files** — what may be tuned: `src/easy_saga/config/*.toml` (shipped) < app data `config/` (personal) <
  `MySaga.esaga/config/` (project). `core/common/configuration/`: `sections.py` (a field per value: type, limits),
  `loading.py` (the three levels, problems), `active.py` (`get_configuration()`, read when used, never at import;
  `forget_on_change` over `lru_cache`), `history.py` (every version kept). Put to use by
  `ui/common/configuration_files.py`, called by `ProjectController` (start, open, new, save as). A new tunable value → a
  field + a line in the shipped file (a rule a saved result depends on: also `rules_signature.py`; the linking process gets
  the configuration with each task: `linking_process.py`); `tests/hard_coded_numbers.json` lists the numbers left in the code (may only shrink).
  Files: rushes, finish, dictation (this computer only), sound_library (this computer only: the tags' fusion and the
  corrections' reach, read each time tags are chosen); a computer file has no project level (`COMPUTER_FILES`).
- **What is chosen in an episode** — `ui/common/episode_selection.py` (`EpisodeSelection`, owned by `EpisodePage`, given
  to `ScriptTab` and `RushesSection`): one character and dialogs (one or several) for the whole episode, and what leads
  (`focus`, `do_dialogs_lead`): the character in the characters tabs, the dialogs in the script and its lists. Writers and followers:
  `CharacterOverview` (its lines: `chosen_lines.py`), `CharacterDialogLists`, the Takes tab's Character combo; `RushCharactersTab` shows the chosen
  dialog's takes wherever they are docked; the Script lists' `lines_selected` and the cursor in the script's
  text write it (`script_cursor_selection.py`: the user's clicks and keys and `go_to_script_line`, after a pause, never a
  text loaded; `script_line_selection.py`: the lines selected, also for the re-assign; a character line or an
  indication → `find_dialog_in_speech`). Rushes ▸ Takes: Dialogs list (`set_shown_dialogs`), selects their first take;
  sounds (`cues`) are chosen like the dialogs; `lines`: those chosen last, shown by the areas below. Showing it never writes it
  (`_is_following`; a search that hides a row is not a choice). Followed through script edits
  (`follow_dialogs`, `follow_characters`, `rename_character`). A new area that depends on what is chosen → listen to it.
- **The sounds of the chosen script lines** — `ui/common/line_sounds/`: `LineSoundsArea` (a `DockableArea` that follows
  `EpisodeSelection.lines` on screen) → `LineSoundsPanel` (in script order, ~20 players at a time) → `LineSection` (one
  line; its players stay while listed). What they show comes from `LineSoundsSource`s: `TakesSource`
  (`rushes/characters/takes_source.py`) and `ProposalsSource` (`sound_design/proposals_source.py`), given to both areas
  (`rushes.characters.takes`, `sounds.proposals`) by `EpisodePage`. The two are one area for the docking
  (`dock_layout.TWIN_AREAS`): away once, away everywhere; back, back everywhere. `MatchLabel`: the match, in both players. Which line
  types have which sounds: `LineTypeSpec.sounds`. A new kind of line with sounds → a new source (or its field).
- **Audio blocks** — `ui/common/audio_block.py` (`AudioBlock`: card, waveform, controller, playback, volume, header
  row + `add_below`, hooks `on_position` / `on_playing_changed` / `toggle_play_pause` / `stop` / `show_whole` /
  `go_to_time` / `build_waveform_menu`, one block plays at a time app-wide, `get_waveform_cache_folder`). Children:
  `rushes/rush_block.py` (`RushBlock`), `rushes/clip_block.py` (`ClipBlock`), `common/audio_player_block.py`
  (`AudioPlayerBlock`) → `sound_design/recommendation_block.py` (`RecommendationBlock`). A feature for every block →
  `AudioBlock`; for one kind of audio → that block (`expert-gui-pyside-developer` § 1c).
  Keys: `install_space_to_play(owner)` (Space + the arrows) or `install_arrows_to_jump(owner)` (Finish: its table
  keeps Space); ← / → → `find_block_to_jump` (the block playing, else the one used last, else none) → `AudioBlock.jump`
  (the jump of Settings ▸ General: `read_jump_unit` / `read_jump_value`). A block is "used" when clicked, played,
  sought, or when the focus enters its parts or an area linked by `AudioBlock.link_area` (`QApplication.focusChanged`).
- **Tables** — `ui/common/tables/`: `table_column.py` (`TableColumn`, `ColumnChoices`, `Choice`, `SEPARATOR`),
  `data_table.py` (`DataTable` / `DataTree`: rows → items, kept choice, filters, `replace_row` / `append_row`,
  `is_sortable`), `row_drag.py` (`enable_row_drag` / `enable_row_drop`: rows dragged out, dropped at a position),
  `table_behavior.py` (`TableBehavior` / `attach_table_behavior`: Interactive columns fitted until dragged, a click on a
  choice cell opens its list, the row's right-click menu holds the same lists, Cmd/Ctrl+C; a table with
  `TableColumn.is_wrappable` columns offers "Wrap long texts", one choice for every table: `text_wrap.py`;
  `DataTable(is_always_wrapped=True)` always wraps, without that choice; a `TableColumn.is_multiline` cell is typed
  over several lines: `multiline_text_delegate.py`). Every table uses one of
  them (`tests/test_code_quality.py::test_every_table_is_built_on_the_shared_table`). Change how all tables behave →
  `table_behavior.py`; a new re-assign list → a column's `choices`. Several rows re-assigned at once (the selected
  rows when the clicked one is among them): `TableBehavior.list_rows_to_change` + `ColumnChoices.choose_rows`
  (`DataTable(is_multi_select=True)`: Rushes ▸ Takes; the Script list tabs' Re-assign to). Script list tabs'
  right-click ▸ Change type ▸ → `ScriptOccurrenceTable._add_change_type_menu` (shared `change_type_menu.py`).
- **One way each** (`ui/common/`, the list is in `expert-gui-pyside-developer` § 1): `search_field.py` (searches),
  `file_drop.py` (files dropped), `navigation_element_drag.py` (`ElementDragStarter` / `ElementDropTarget`: tabs, list
  buttons, tree), `context_menu.py` (`show_menu`), `character_menu.py`, `color_icons.py`, `hint_label.py`,
  `model_download_box.py` (on `model_download.py`), `background_process.py` (`run_in_python_process`: long
  pure-Python work in the app's one spawned process: the rushes' linking, Finish's alignment), `background_queue.py`
  (`CancellableTaskQueue`: transcripts,
  voices), `app_folders.py` (data / cache folders), `file_reveal.py` (Show in Finder / File Explorer: a file selected), `remembered_splitter.py`, `scaled_image_label.py` (a picture
  fitted to its width). Kept in their place by
  `tests/test_code_quality.py`.
- New tree element: `NAVIGATION_ELEMENTS` + `get_element_title` (high), sidebar `_rebuild_tree` (high),
  `MainWindow._show_episode_node` / `show_page` (high), where it shows as a tab (mid).

## Application level — `ui/application/`
Settings window (`settings_dialog.py`: General, Shortcuts, Highlight, …, Dictate (`dictation_settings_page.py`: the
dictation's language, pieces' length, names before "says", AI check, and the cues' `DataTable` (always wrapped; one
column per language: English, French), typed or recorded in a language by a `PhraseListener`; saved by `ui/common/dictation_settings.py`, read by `ScriptDictation` at each start); Highlight
(`highlight_colors_page.py`: selection
slot colors, saved by `ui/common/highlight_colors.py`; `MainWindow._change_highlight_slot_colors` →
`EpisodePages.set_highlight_slot_colors`); Edit and Mix ▸ Clip margin and Fades: saved by `ui/common/montage_settings.py`,
read by the Montage tab), shortcuts (`shortcuts.py`,
`shortcuts_page.py`), AI analysis models dialog (`ai_analysis_dialog.py`: the LLM chosen there, Qwen 2.5 0.5B or 1.5B
(`model_files.LANGUAGE_MODEL_CHOICES`, `ai_models.get_chosen_language_model`), serves every user of
`get_shared_ai_models().label_reranker`; `LabelReranker.answer` generates with the key/value cache; models in `ui/common/ai_models.py`,
`ml/`). Language: `i18n/__init__.py` (LanguageManager) + Language menu.

**Sound library** — `ui/application/sound_library/` + `core/application/sound_library/` + `ml/` (shared by every
project). `sound_library_window.py` assembles: Add folder… / Remove folder / Rescan / Analyze all / Stop / Analysis
settings…, `library_folder_drop.py` (drops → `folders_dropped` → `add_folders`), `library_folders_setting.py` (QSettings
`sound_library/folders`), `library_folder_tree.py` (folders, sound counts, `folder_selected`, right-click Analyze →
`analysis_requested`) → `library_sound_list.py` (sounds with their tags, `show_sound_tags` updates a row; dragged out as files, copy only, marked by
  `library_sound_drag.py` so the library refuses its own sounds).
- State: `library_content.py` (`LibraryContent`): the saved list (`core/.../library_index.py`, app data
  `sound_library/library_index.json`) shown at once (`folder_listed`), then each folder scanned (`library_scan.py`) and
  merged (`merge_scan` keeps a sound's analysis while size + mtime are unchanged); saved after scans and analyses.
- Analysis: `sound_analysis_queue.py` (one sound at a time, `BackgroundTask`) → `sound_models.analyze_library_sound` →
  `ml/sound_analysis.py` (`ml/sound_tagger.py` CED on sherpa-onnx, 10 s chunks; `ml/clap_model.py` + `clap_audio_features.py`
  CLAP on onnxruntime; word vectors cached by `CachingTextEmbedder`) → `sound_analysed` → `LibraryContent.set_analysis`.
  "Already analysed" = `needs_analysis` (model names + a signature of the user's words, `sound_analysis_settings.py`).
- File names: `core/.../file_name_words.py` (name + folders → English words; French via `sound_glossary.py`, data in
  `sound_glossary_fr_en.tsv` (~1,500 entries, French forms, one-letter typos), + the user's glossary;
  `get_text_words` reads a script direction as French)
- Words to check (Tools ▸ Sound analysis…): `unknown_words_box.py` ← texts from `LibraryContent.list_name_texts` and
  `EpisodePages.list_sound_design_texts` (given to `SoundLibraryWindow` by `MainWindow`; `script_overview.
  list_sound_design_texts`, `line_types.list_sound_design_types`) → `core/.../unknown_words.py` → proposals by
  `ml/word_translation.py` (Qwen, `LabelReranker.answer_briefly`) → `words_added` → `TagSettingsBox.add_glossary_lines`. → `LibraryContent.add_name_words` → queued with the sound → CLAP scores each kept label against the
  name (`SoundAnalysis.name_words`, `name_label_scores`).
- Tags: one place, `core/.../sound_tagging.py` (`SoundTagging.get_tags`, built by `LibraryContent.build_tagging`):
  `sound_tag_fusion.py` (cascade / weighted / union, then the name's words and agreement; numbers at its top) →
  `tag_corrections.py` (close sounds' corrections by CLAP vector, then the sound's own). Used by the list, the Reaper
  export and Edit tags… (`tag_edit_dialog.py` → `build_corrections` → `LibraryContent.set_corrections`). Settings in
  `tag_settings_box.py` (mode, tags, words, glossary) → `tags_changed` / `words_changed` → list refreshed.
- Sound list right-click: Analyze (`sounds_analysis_requested`, even if analysed) / Edit tags… (`tags_edit_requested`).
- Under the list: `ui/common/audio_player_block.py` (`AudioPlayerBlock`: the Rushes tab's `WaveformView` +
  `AudioPlayback` + `TransportBar`, file read in the background, latest wins) ← `current_sound_changed` (Auto play,
  QSettings `sound_library/auto_play`) / `sound_double_clicked`; Space toggles. Its volume drag: `ui/common/audio_volume.py`
  (`AudioVolume`, as in a rush) → `AudioPlayerBlock.gain_changed` → `LibraryContent.set_gain` (`LibrarySound.gain_passages`,
  saved in the index, given back by `_load_in_player`). Beside it `sound_tags_editor.py`
  (selected sounds' tags: double-click edits, Add, Delete → `tags_edited` → `_correct_tags`; also inside
  `tag_edit_dialog.py`). Tags shown again in place (`_show_new_tags`), the selection kept.
- Reaper: `reaper_export.py` after each analysis, a settings change or on demand → `core/.../reaper_file_list.py`
  (`MediaDB/EasySaga.ReaperFileList`) + `reaper_database.py` (reaper.ini `[reaper_sexplorer]`, only while Reaper is
  closed). Tests never touch the real Reaper (`conftest.no_real_reaper`).
- Dialog: `sound_analysis_dialog.py` (Tools ▸ Sound analysis…, also the window's button): `sound_models_box.py`
  (download via `ui/common/model_download.py`, shown by `ui/common/model_download_box.py`), `tag_settings_box.py`, Reaper state.

## Look (themes) — `ui/common/theme/` (rules and checklist: `expert-ui-designer` and `expert-accessibility` skills)
- Theme files: `themes/*.json` (built in: `studio` default, `classic` native look, `accessible`) + the user's folder
  (`theme_tokens.user_themes_folder`), loaded by `theme_tokens.load_themes` (missing tokens → Studio's).
- `active_theme.py`: `apply_saved_theme` (startup, follows the OS when the appearance is System; with no theme chosen,
  `read_chosen_theme_id` takes Accessible when the OS asks for more contrast, followed live), `apply_theme`
  (Fusion style + palette + stylesheet; Classic keeps the OS style), `current_tokens()` for widgets that paint
  colors (find matches, underlines, "to check"), read again in their `on_palette_change`.
- `theme_base.qss` (every theme) + `theme_custom.qss` (custom look): the only stylesheets, `$token` placeholders
  filled by `theme_stylesheet.py` (also the palette); arrow images: `theme_icons.py`.
- Accessibility options of a theme file (`ThemeDefinition`): `focus_width` (QSS `${focus_width}`, the paddings
  reduced by `_build_focus_values` so nothing moves), `text_scale` (`_build_text_size_rules`: font sizes of the
  interface widgets, never the script's text), `marks_with_symbols` (`color_icons` symbol on the completeness marks),
  `fades_secondary_text` (the type gutter's tags of other lines). Built-in `accessible.json` turns them all on and
  meets EN 301 549 contrasts (`test_theme_tokens.test_the_accessible_theme_meets_every_contrast_of_the_standard`).
  The line types' colors are tokens `type_*` (`line_type_presentation.get_type_color` → `active_theme.get_theme_tokens`).
- Widgets ask for a look by property: `style_state.py` (`set_style_state` "dropTarget", `set_style_role`
  "primary"/"toolbar", `set_text_role` "title"/"section"/"muted", `build_separator`). Spacing: `spacing.py`.
- Appearance (System / Light / Dark): `ui/common/color_theme.py` (Qt color scheme, `is_dark_palette`).
- New token: `ThemeTokens` + every built-in JSON (high), QSS (mid). New look for a kind of widget: QSS + a role.
- Screenshots of every screen per theme: `scripts/screenshot_ui.py`.
- Adaptive rows: `ui/common/flow_layout.py` (`FlowLayout` wraps, `build_control_group`, `compact_font_combo`) for the
  Script view buttons, editor and formatting toolbars ("Apply to" group first) and the info row: no row sets a
  minimum width, so the project tree and the navigator splitters move freely.

## Accessibility (EN 301 549; rules: `expert-accessibility` skill)
- Screen reader names: `ui/common/accessible_names.py` (`link_form_labels` after a form's rows, `name_icon_button`);
  shared widgets name themselves (`SearchField` by its placeholder, `ColorMenu` squares by color name, `ColorSwatch`
  by its owner, `DataTable.setAccessibleName` → its view). `tests/test_accessible_names.py` walks the whole app and
  fails on a focusable control without a name: a new control → a name in its `retranslate` (high).
- Look: the Accessible theme and the theme options (see Look above); the system's contrast preference picks it.
- The waveform (every audio block): `ui/common/waveform_keyboard.py` (`handle_waveform_key`, called by
  `WaveformView.keyPressEvent`: Shift+←/→ → `selecting_jump_requested` → `AudioBlock.jump(is_selecting=True)` →
  `WaveformView.extend_selection_to`; ↑/↓ → `gain_change_requested`; [ / ] → `set_clip_band`; Home/End, + − 0);
  `ui/common/waveform_accessibility.py` (`describe_waveform` → the view's accessible description, refreshed after each
  action and on pause, never at each tick; `announce` = `QAccessibleAnnouncementEvent`). Name "Waveform of <file>"
  from `AudioBlock.show_audio`; Shift+F10 → `WaveformView.contextMenuEvent`; focus frame in `theme_base.qss`.
- The statement: `easy_saga/help/accessibility.<language>.md` (`help.read_help_text`, English when no translation),
  shown by `ui/application/accessibility_dialog.py` from Help ▸ Accessibility… (`MainMenus.accessibility_action`).
- Keyboard ways of the drags: `ui/common/keyboard_context_menu.py` (Shift+F10 / Menu key → the focused control's
  right-click menu at its current row; installed by `MainWindow`); `row_drag.RowKeyboardMove` (Alt+↑/↓ in a
  `DataTable` whose rows are dropped in itself, through the same `on_drop`); `NavigationSidebar.move_episode`
  (Alt+↑/↓, right-click Move up/down); `docking/area_move_menu.py` (right-click an area's bar: undock, put back,
  Move to ▸ area ▸ side; the bar's buttons take Tab focus); `audio_file_drop.ask_audio_files` (Add sound files… on a
  sound line, Open rushes). Already there: right-click Re-assign, "is the same character as", Add to tree, Enter on a
  plugin, Import script / Browse….

## Project pages — `ui/project/`
- Characters (`characters/project_characters_tab.py`, model `project_characters_model.py`, detail
  `character_detail_panel.py`): global characters tree, merge, actor cell, recording setups
  (`ui/common/recording_setup_panel.py`), similar names (`ui/common/similar_names_panel.py`, on the shared `pair_suggestions_panel.py`). Signals go to
  MainWindow, which calls the project controller.
- Actors (`actors/actors_page.py`): actors, contacts, casting.

## Episode pages — `ui/episode/`
- `episode_pages.py`: one `EpisodePage` per episode (stack), add/import/remove/rename/reorder, relays the
  Script tab signals up, applies the tab choices of the navigation layout.
- `episode_page.py`: sections Script | Rushes | Sound design | Montage | Finish, tab bar of the sections shown as tabs,
  tab drag out / section drop back. `EpisodePage.get_episode()` = the script tab's episode + the rush paths + … +
  `FinishSection.save_into` (what is saved).
  `EpisodePage.set_recording_setups` (from `EpisodePages`, sent by `ProjectController`) feeds Script and Montage.
- `episode_preparation.py` (`EpisodePage.preparation`): started once by `EpisodePages._on_current_page_changed` (the
  episode opened, the project's first one at opening) → `RushesTab.prepare` (saved blocks built, files read, clips
  linked: `preparation_changed` / `is_preparing`, `DialogLinking.linking_finished`) → Characters, Takes and Montage
  tabs refreshed; a bar at the top of the page meanwhile. Afterwards tab switches do no heavy work.
  Pre-saved: the rushes' peaks (`audio/waveform_peaks_cache.py`, cache folder `waveforms/`, via
  `rush_loading.get_waveform_cache_folder`), the linking's signature (`core/.../linking_signature.py`, saved as
  `Episode.linking_signature`; `DialogLinking._start_linking` skips a run with the saved signature; `signature_changed`
  → `rushes_changed` saves it).

## Rushes tab — `ui/episode/rushes/`
`rushes_tab.py` (`RushesTab`) is the list: a scroll area of `RushBlock`s (`rush_block.py`, a `role="card"` frame: name,
sample rate, × to remove, waveform, controller), in the episode's order. It refuses a file already open, lets one rush
sound at a time (`playback_started` pauses the others) and sends Space to the active block (last used).
Each block owns its `ui/common/audio_playback.py` (`QMediaPlayer` in seconds), `waveform_view.py` (`ui/common/`, pyqtgraph peaks, movable
playhead, click to seek, time-only zoom/pan, follows the playhead while playing; theme colors) and `transport_bar.py`
(Play/Pause, Stop, zoom buttons, time code field / duration: Return → `audio/time_code.parse_time_code` →
`time_code_entered` → `RushBlock._go_to_time`, or `ClipBlock._go_to_clip_time` counted from the clip's start).
`rush_loading.py`: drops (one or more audio files, all supported) and the multi-file dialog → `rush_files_chosen`;
`open_rush_file` reads header + peaks in the background, several at once, each signal carrying its path.
Flow: drop → `add_rush_files` (block shown loading) → `rush_loaded(info, peaks)` → `RushBlock.show_rush` →
`rushes_changed` → `EpisodePages` marks the episode changed (autosave of `Episode.rush_paths`). The saved rushes get
their blocks when the episode is first opened (`episode_preparation.py`; or on the tab's show if earlier) (a missing
file: a "Missing" block to remove); everything pauses when hidden.
Saturation (clipping) is found on load, in the same read as the peaks: `audio/saturation_detection.py`
(`SaturationDetector`, per channel, before the mono mix) → `WaveformPeaks.saturations` / `saturated_peaks` →
red curve in `waveform_view.py`, "N saturations" button (text role "danger") in `rush_block.py`: a click goes to
the next one (`find_next_saturation`, wraps) and `center_on` keeps the zoom.
Speech to text: `rushes_transcripts.py` (`RushesTranscripts`, owned by the tab) decides which loaded rush needs a
transcript (none, or its file changed: `is_transcript_current`), queues it on the app-wide `ui/common/speech_transcription.py`
(one rush at a time, lines as they come, cancel; quitting cancels) and shows it in the block's
`rush_transcript_panel.py` (state + one button, the status row shared with the voices: `analysis_status_bar.py`; without the model: a link to Tools ▸ Rush analysis… and a disabled
Transcribe; automatic analysis off: `NOT_STARTED`, Transcribe starts it) and `rush_transcript_view.py` (table Start | End | Text; click → seek, current row highlighted; F2 / double-click edits
the text, right-click: Edit text / Delete line). Edits are pure functions of `core/episode/rushes/rush_transcript.py`
(`with_added_segment`, `with_segment_text`, `without_segment`); the panel emits `transcript_edited` (autosave).
Waveform mouse: `ui/common/waveform_view_box.py` (left-drag selects, Shift / middle-drag / horizontal swipe pans, wheel zooms,
right-click → `RushBlock.build_waveform_menu`: Add a transcript line for the selection). The models are downloaded
from `ui/application/rush_analysis_dialog.py` (Tools ▸ Rush analysis…, `ui/common/model_download.py`, shown by `ui/common/model_download_box.py`), which
also saves the chosen model (`ai_models.get_chosen_speech_model`: light Whisper small, multilingual large-v3-turbo or
English distil-large-v3.5, `SPEECH_MODEL_CHOICES` in `ml/model_files.py`); `waiting_rushes_can_start` → `EpisodePages.start_waiting_rushes`.
Its `analysis_resources_box.py` sets, per computer (QSettings, `ai_models`), the processor cores the analyses use
(`get_cpu_thread_count`, half by default, passed to faster-whisper and sherpa-onnx) and whether rushes are analysed automatically when
added (`is_automatic_analysis_enabled`, off by default; also in the Rushes tab header's Automatic analysis ▸ menu). Off: a rush waits
(`NOT_STARTED`) for its Analyse button (`RushesTranscripts._start_asked_transcript`: its transcription, then its
voices: `transcript_finished(path, is_asked_by_user)` → `RushesVoices.on_transcribed`). Turning it on concerns only
new rushes; `start_waiting_rushes` starts only the rushes that waited for a model.
Each finished transcription records its model's speed here (`speech_transcription._transcribe_audio`, model
loading excluded → `ai_models.record_speech_speed`); the dialog's model rows show it (`show_measured_speeds`).
Engine: `ml/speech_transcriber.py` (faster-whisper, int8, VAD tuned to keep cries, interjection prompt, word times:
each segment cut into its sentences by `ml/transcript_sentences.py`) on samples decoded by `audio/speech_audio.py` (16 kHz
mono, PyAV; faster-whisper's own decoder breaks with PyAV 19). Saved: `Episode.rush_transcripts` →
`core/project/transcript_storage.py` (transcripts/*.srt).
Clips ↔ script: the speeches (`script_dialogs.py`: `DialogLine`, `list_dialog_lines`), then
`core/episode/rushes/dialog_matching.py` (`link_clips_to_dialogs`: in
recording order, near the expected dialog, good / bad take, joins the parts of a dialog said with pauses (a breath,
or partial takes of the same voice, never over another voice's clip: `_find_rows_to_join`); a clip saying only a part
of a dialog (interleaved exchanges, the director reading the other lines) is a take of that part (`ClipLink.part`,
`dialog_parts.py`: `find_dialog_part`, Good when whole sentences or clauses said well, `find_sentence_ends`); after a
first pass, each voice's characters (`dialog_coverage.find_voice_characters`) favour their dialogs and accept a
one-word part ("Hi") at its place; compared in words and in letters
without silent endings (`_ClipMatch.is_said_alike`: diction, "hyper espace" / "hyperspace", "vient" / "viens");
`MatchingSettings` (partial takes' pause, said-alike threshold) from `ai_models.get_matching_settings`, set in
`ui/application/dialog_matching_box.py` (Tools ▸ Rush analysis…: `matching_settings_changed` →
`EpisodePages.link_rushes_again` → each `DialogLinking.schedule`), `measure_similarity` (shown
in the Kind cell's tooltip by `RushTranscriptPanel._describe_kind`); `find_similar_clips`; the takes by dialog and
character: `dialog_takes.py` (`list_takes_by_dialog`, `count_takes_by_speaker`, `list_take_rows`)) on
`RushTranscript.clip_marks` (`ClipMarks`: `ClipLink` index + text, `TakeKind`, set by user or not; edits
`with_clip_kind / with_clip_linked / with_clip_unlinked / with_segment_times / with_segments_joined /
with_segment_split`, a split clip `is_kept_apart`; saved as `"clips"` next to the SRT).
New clips (lines joined or split, a line written by hand once typed): `core/episode/rushes/new_clip_linking.py`
`link_new_clip` matches them at once among the dialogs between the takes around them (`_TakePlaces.list_window`), with
the voice's excluded characters, through `ui/episode/rushes/rush_split_takes.py` (`RushSplitTakes`, owned by the
panel; casting from `DialogLinking.get_casting`); `RushTranscriptPanel._rearrange(..., False)` then skips the full
linking. `find_split_takes` (consecutive lines, same voice, pause ≤ 1.5 s, together more like a dialog than alone,
≥ `SPLIT_TAKE_SMALLEST_SIMILARITY`) → `RushTranscriptView.set_split_takes`: tinted rows (`accent_soft` / `surface_alt`)
and a tooltip telling which dialog; the user joins them.
Set aside: `is_outtake` (`rush_transcript.py`) is the one rule: the user's kind decides (`SET_ASIDE_KINDS`: Outtake,
Blooper; a kind of take brings a clip of a voice set aside back), else its voice. `RushTranscriptPanel.set_kind` runs the
linking when it changes; Characters ▸ clip blocks have all the kinds (`ALL_KINDS_IN_MENU_ORDER`).
Voices: `ClipMarks.voice` (1, 2…, by number of clips) and `RushTranscript.outtake_voices` (per rush, the user's
choice; `with_clip_voices` / `with_voice_as_outtakes` / `with_clip_voice`, `is_outtake`, `list_voices`; saved as
`"voice"` and `"outtake_voices"`). Outtakes are never linked, joined or counted (`dialog_matching`), but a cue
read from the script still moves the expected dialog; clips of two voices are never joined.
Coherence: after a first linking, `dialog_coverage.find_excluded_speakers` lists per voice of the rush (the rush,
without voices) the characters it cannot be playing: with the casting (`ProjectCharacter.actor_id`, from
`EpisodePage.set_recording_setups` → `RushesTab.set_project_characters` → `DialogLinking`, mapped by
`project_characters.map_actor_ids_by_speaker`), another actor's character than the voice's main one; else under 25 % of
its dialogs (`DialogCoverage.is_stray`, `STRAY_DIALOG_COVERAGE`) or 1 dialog of its 2+ while the main one has 2+.
`dialog_matching._link_rush` then links the rush again with those characters left out for that voice
(`_DialogMatcher.excluded_speakers`); a clip whose only match is excluded keeps that link hidden as an automatic Outtake
(`_find_excluded_take`); the Kind cell's tooltip says why (`RushTranscriptPanel._get_kind_reason`). A casting change
restarts the character sync (`ProjectController._change_characters_and_actors`), so the episodes relink.
Finding the voices: `ml/voice_embedder.py` (`VoiceEmbedder`: one signature per clip, sherpa-onnx speaker embedding,
the cores setting) then `core/episode/rushes/voice_grouping.py` (`group_voices`: average linkage on clips ≥ 0.8 s,
nearest centre, small voices merged, numbered by size). Models: `VOICE_MODEL_CHOICES` in
`ml/model_files.py` (CAM++ default, ERES2Net), chosen in the Voices section of Tools ▸ Rush analysis…
(`ai_models.get_chosen_voice_model`, `get_shared_voice_embedder`).
In the tab: `rushes_voices.py` (`RushesVoices`, owned by the tab) looks for a rush's voices after its transcription
(`RushesTranscripts.transcript_finished`, automatic analysis on) or on Find the voices, through the app-wide queue
`rush_voices.py` (one rush at a time, cancel, speed recorded); the result goes to
`RushTranscriptPanel.set_found_voices` (dropped if the clips changed; the linking runs again). The block's
`rush_voices_panel.py` (under the transcript status: `add_below_status`) shows the search and one row per voice
(a name → `RushBlock._go_to_next_clip_of_character`: `dialog_takes.list_take_rows` +
`core/episode/cycling.find_next_wrapping`, the rule of Script's navigator `find_next_cue_line`;
(▶ → `RushBlock._play_voice`: its clips longest first, `play_clip` stops at the clip's end; Plays / Outtakes →
`set_voice_as_outtakes`, the linking runs again). Similar voices (under the rows): `core/episode/rushes/voice_merging.find_similar_voice_pairs` (every pair not said
different; verdict from the likeness of the characters they play) shown by `similar_voices_panel.py` (on the shared
`ui/common/pair_suggestions_panel.py`, like the similar names); Same voice → `RushTranscriptPanel.merge_voices`
(`with_voices_merged`, the linking runs again), Different → `set_voices_different` (`different_voice_pairs`, saved).
`RushesTab.start_waiting_rushes` starts both the transcripts and
the voices that waited for a model.
Improvisations: after the linking, `core/episode/rushes/improvisation_detection.py` (`detect_improvisations`): per rush,
the "current dialog" is the one of the last take; an automatic bad take that is a variation (`is_variation_of_dialog`)
with no retake after → Improvisation; an unlinked clip among the current dialog's takes (short pause, next take near,
same voice, no `has_talk_words`, e5 meaning margin via `ai_models.get_shared_text_embedder` when downloaded) →
Improvisation linked to it; a piece of a next dialog → left; the rest → Not a take. `NOT_TAKE_KINDS`
(`rush_transcript.py`) are never takes (`list_takes_by_dialog` / `_iter_takes` / coverage; Rushes ▸ Characters shows
the improvisations with `is_improvisation_included`).
`rushes_tab.DialogLinking` (`dialog_linking.py`, `link_and_mark_clips`: linking + improvisations) runs it in the background (script changed: `EpisodePage` →
`RushesTab.set_script`; rush transcribed), drops stale results; `RushesTab.set_transcript` writes back and saves.
Double-click on a clip's Dialog cell → `dialog_open_requested` → `RushTranscriptPanel.script_line_requested` →
`RushesTab.script_line_requested` → `EpisodePage.show_script_line` (Script section, `ScriptTab.go_to_line`).
Completeness: `core/episode/rushes/character_completeness.py` (`measure_completeness`: a character's dialogs with a
take in any rush, via `list_takes_by_dialog`); `RushesTab.refresh_completeness` (on each `speakers_changed`, a removed
rush, the block's Analyse completeness button `completeness_requested`, the header's Automatic analysis ▸ "Analyse
completeness automatically" (`ai_models.is_automatic_completeness_enabled`, off by default); only for the rushes asked or all when
automatic) → the header's `rush_characters_label.py` ("Luc 93 %", links, "+N" menu) → `missing_dialogs_requested` →
`RushesTab.show_missing_dialogs` → `missing_dialogs_dialog.py` (on the shared `ui/common/dialogs_table.py`, also used by
`ui/common/dialog_picker_dialog.py`; double-click → `script_line_requested`).
Table: Voice (hidden until found) / Kind / Dialog columns + row menu (`rush_transcript_view.py`: `set_voices`,
a click on a Kind cell → `build_kind_menu` (also in the row menu); outtake rows greyed, their kind "Outtake" in
italics when it comes from the voice; Voice ▸ → `voice_chosen` →
`RushTranscriptPanel.set_voice`, the linking runs again), `dialog_picker_dialog.py`.
`rushes_section.py`: view buttons Rushes (n) | Characters (n) | Takes (n) (`ui/common/view_button_row.py`, shared with Script).
Kind names and dots: `ui/common/take_kind_presentation.py` (`get_take_kind_name`, `get_take_kind_icon`: a dot in the
Rushes take color, `take_colors.py`), used by the transcript view, `clip_block.py`, the Takes lists and Kinds menu,
and the settings' take colors.
Shared by Characters and Takes: `clip_block.py` (a take's player; not `ui/common/audio_player_block.py`, which is the
sound library's / sound design's) and `clip_editing.py` (`ClipEditing`: every edit of a clip block through
`RushesTab.set_transcript`, `is_writing`, `clips_changed`).
Who says a dialog: `DialogLine.speakers` (the user's splits and group line choices, `ClassifiedLine.speaker_names`):
counts and filters read it; `DialogLine.speaker` is the label shown, and what the linking reads.
`characters/`, laid out like Script ▸ Characters: `rush_characters_tab.py` (assembles; edits through
`ClipEditing`), `character_dialog_lists.py` (searchable, sortable tree views: characters with a red /
orange / green mark — `get_completeness_token`, theme tokens `danger` / `warning` / `success` —, their dialogs with take
counts, Next missing dialog button), `takes_source.py` (the takes for the area of the chosen lines), `../clip_block.py` (waveform around
the clip with a band whose edges trim it, Play plays the clip only, kind buttons, Unlink, Move to another line…),
`similar_clips_table.py` (Similarity, Play through `RushBlock.play_clip`, Link here; a row can be several lines to join:
`SimilarClipRow`, joined by `ClipEditing.link_clip`). Its rows: `new_clip_linking.list_possible_takes`
(`find_similar_clips` + the split takes of each rush pointing to the dialog, cached per transcripts); a dialog without
a take opens the section as "Possible takes (N)" (`SimilarClipsPart`).
`takes/`: `rush_takes_tab.py` (`RushTakesTab`: every clip listed once by `core/.../character_takes.list_rush_clips`
(linked ones in dialog then recording order, then those linked to no dialog; score = `measure_similarity`, None
without a dialog); Rush combo "All rushes" / each rush, Character combo "All characters" / the rush's characters /
"Not linked to a character" (`takes_table.NOT_LINKED`) (`_fill_combo`, choices kept), `kind_filter_button.py`
(`KindFilterButton`: menu Select all / Deselect all + one checkable entry per kind, stays open on a click;
"Not a take" unticked at first), "N of M takes", the chosen take's `ClipBlock` under the table) and `takes_table.py`
(Dialog | Character | Kind | Score | Rush | Start; an unlinked clip shows its own text in italics; `_TakesFilterModel`
filters on rush, character and kinds — a `DataTable`; the Kind column's choices = `take_kind_presentation.list_kind_choices`
(a click on the cell or the right-click menu, as in the transcript) → `kind_chosen` → `ClipEditing.set_kind`; right-click
also Move to another line… / Unlink through `ClipEditing`). Section button "Takes (N)": every clip of the rushes.
Volume (never written into the audio file): `core/episode/rushes/rush_gain.py` (`RushGain` passages in dB, add / reset,
`get_gain_factors`, `apply_gain_to_peaks`; saved as `Episode.rush_gains`). A vertical drag (`rush_view_box.gain_dragged`)
→ `WaveformView.gain_change_requested` (clip, else selection, else whole rush; "+6.0 dB" label) → `ui/common/audio_volume.py`
(`AudioVolume`, owned by a rush block or a clip block: redraws the peaks, gives the gain to the playback, "Volume
changed" note, reset entries of the right-click menu) → `RushesTab.rushes_changed` (saved). Playback:
`audio_playback.py` plays through `QAudioSink` from `audio/gained_audio_stream.py` (`GainedAudioReader`: blocks read with
soundfile, gain applied, clipped), since Qt's media player cannot raise the volume.
- Change the waveform look → `ui/common/waveform_view.apply_theme_colors`; a control → `transport_bar.py`;
  what a block shows → `rush_block.py`; adding / removing / order → `rushes_tab.py`.

## Sound design tab — `ui/episode/sound_design/` + `core/episode/sound_design/`
The fourth feature tab (Script | Rushes | Sound design | Montage; Go ▸ Ctrl+5). `sound_design_tab.py` assembles:
`sound_cue_tree.py` (Scene ▸ Ambiance ▸ sound, recursive search, `sound_chosen`, double-click →
`script_line_requested` → `EpisodePage.show_script_line`) and `sound_cue_details.py` (scene, ambiance, English words,
Show in script) in `proposals_source.py` (Suggest / Suggest others, one `recommendation_block.py` per sound:
`AudioPlayerBlock` + To use + remove; audio files or library sounds dropped on a sound line's
section via `ui/common/audio_file_drop.py`; no part of an audio block takes drops, so they reach the section). "Sound library…" →
`sound_library_requested` → `EpisodePages` → `SoundLibraryWindow.show_window`. Data: `core/.../sound_cues.list_scene_sounds` (the
script's sound-design and place lines, `line_types.list_types_with(LineSounds.LIBRARY)` / `list_place_types`; the ambiance in
force = the last place line of the scene; English words by `file_name_words.get_text_words`). Fed by
`EpisodePage._on_script_changed` (`set_script`: rebuilt when shown) and filled at opening by `EpisodePreparation`.
- Recommendations: `ProposalsSource` keeps `Episode.sound_recommendations` (`core/.../sound_recommendations.py`:
  `CueRecommendations` per line, found again by text; `recommendations_changed` → `EpisodePages` saves) and searches
  through `library_recommender.py` (`BackgroundTask` → `search_user_library`: the library index
  `ui/common/sound_analysis_settings.get_library_index_path`, `sound_tagging.build_library_tagging`, CLAP text vectors
  of `ui/common/sound_models`) → `core/.../library_sound_ranking.py` (`SIMILAR_ENOUGH`, words take turns).
  First showing of a cue searches at once, one search at a time; tune the ranking / threshold there.

## Edit and Mix (code: montage) — `ui/episode/montage/`
`montage_section.py` (`MontageSection`, area `montage`): view buttons Characters | Places | Before | Ongoing | Mapping over an
`AreaStack`, like `RushesSection` (Characters shown first). It owns the episode's plugin chains,
`episode_plugin_chains.py` (`EpisodePluginChains`: `chains` = `Episode.plugin_chains`, `find` / `set_plugins` /
`import_chains` / `list_reusable` / `describe` by `ChainTarget`; `changed` → `EpisodePages._on_episode_page_changed`;
`read_episodes_chains` ← `EpisodePages._list_episodes_chains`), shared by Characters and Mapping.
`plugin_chains_tab.py` (`PluginChainsTab`, the parent of the tabs that give rows plugins): three areas
`<key>.list` / `.chain` / `.plugins`, `get_chosen_row` → `ChosenRow(title, target, note)` from the child,
`add_reuse_actions`. Places = `places_tab.py` (`PlacesTab(PluginChainsTab)`, area `montage.places`: a `DataTable` of
`script_places.list_places` from `EpisodePage`, a row's target `build_place_target(place.key)`). Characters =
`montage_characters_tab.py`
(`MontageCharactersTab(PluginChainsTab)`, area `montage.characters`), three areas: the shared `CharacterSetupList`
(`montage.characters.list`; stats from `EpisodePage._read_character_stats`, setups from `set_recording_setups`; its
row menu "Re-use the plugins of ▸" through `add_row_actions`) beside `plugin_chain_panel.py` (`PluginChainPanel`,
`montage.characters.chain`: the chosen row's chain, `DataTable(is_sortable=False)`, Preset column (`ColumnChoices`,
`list_presets` from `reaper_presets.list_presets`: the user's, then factory ones marked "Factory preset"), ✕ / Delete / menu Remove, drops
of `PLUGINS_MIME_TYPE` inserted at the position and of `CHAIN_MIME_TYPE` moved), above `plugin_catalog_panel.py`
(`PluginCatalogPanel`, `montage.characters.plugins`: search, categories `QListWidget`, plugins `DataTable` with
`enable_row_drag`; double-click → `plugin_activated` → `add_plugin`; catalog read on first show from
`read_reaper_resource_folder`, QSettings `reaper/resource_folder`). The lists are per episode
(`Episode.plugin_chains`, `"plugin_chains"`, a place's with `"place_key"`), a row without its own re-uses the closest
earlier episode's (`core/episode/montage/plugin_chains.py`: `ChainTarget` = a character's folder, a setup or a place
(`place_key`, `script_places.py`); `find_plugin_chain`, `list_reusable_chains`, `with_chain`;
`EpisodePages._list_episodes_chains` → `read_episodes_chains`; setting `montage_settings.read_is_plugins_reused`,
Settings ▸ Edit and Mix); `build_folder_plugins` → `MontageInputs.folder_plugins` → `MontageOptions.folder_plugins`. Before = `montage_tab.py` (area `montage.before`; `EpisodePage.montage_tab` points to it); Ongoing =
`ongoing_montage_tab.py` (area `montage.ongoing`): tidy a Reaper project being edited (below); both Before and Ongoing
show `open_in_reaper_button.py` (`OpenInReaperButton.show_project`: Generate's project, Ongoing's open one); Mapping =
`mapping_tab.py` (area `montage.mapping`, below). Ongoing and Mapping choose their project with
`reaper_project_picker.py` (`ReaperProjectPicker`: Choose…, a `FileDrop` on the tab, the `GeneratedProjectsList` and its
recovery menus; `project_opened`, `project_relocated`).
`montage_tab.py` (`MontageTab`): Generate Reaper project… → save dialog (`<episode title>.rpp`, then `_v2`, `_v3`… when taken:
`file_writing.find_free_path(…, "_v{0}")`; beside the latest generated project, else the last montage folder
in QSettings, else the first rush's folder) → `reaper_project.save_reaper_project`; then Open in Reaper
(`show_generated_project`, also given the episode's latest remembered project by `MontageSection`) →
`QDesktopServices.openUrl` (the system's app for `.rpp`); the summary and the button's state
are read when the tab is shown (`refresh`), through `EpisodePage._read_montage_inputs` (`MontageInputs`: title,
`list_dialog_lines` of the corrected script, rush transcripts, gains, sound cues). Two sections above the button:
Rushes (`montage_takes_choices.py`, `MontageTakesChoices`: a check box + color swatch per kind, Good / Bad /
Improvisation then Not a take / Outtakes / Bloopers enabled only with a track per rush,
`montage_settings.read_is_take_kind_included` = QSettings `montage/include_<kind>`; the `TakesLayout` radios,
`read_takes_layout`; `choices_changed` → `refresh`) and Sound design (Add = QSettings
`montage/add_sound_design`, default on, also in Settings ▸ Edit and Mix: `ui/common/montage_settings.py`; the tab
reads it again at each `refresh`; it reads the sounds' lengths, header only, `audio_file_info`). Folder names are
translated by `montage_names.build_montage_names` (context MontageTab; also used by Ongoing to know the take folders)
and passed to the core with `MontageOptions` (with the clip margin and fades).
Colors: `ui/common/montage_color_buttons.py`: `MontageColorSwatch` (one color, `ColorMenu`; Rushes: one per kind next to
its check box) and `MontageColorButtons` (a row of labeled swatches + Reset, which also resets `other_swatches`), also in
Settings ▸ Edit and Mix; saved by `montage_settings.read_montage_colors` / `save_montage_color` (QSettings
`montage/colors/<MontageColors field>`), shown again by `show_saved_colors` at `refresh` / `show_choices`.
Core `core/episode/montage/`: `montage_model.py` (the data: `MontageNames`, `MontageColors`, `TakesLayout`,
`MontageOptions`, `MontageClip` / `MontageTrack` / `MontageFolder` / `MontagePlan`), `montage_plan.py` (`build_montage_plan`: `list_takes_by_dialog` with improvisations
(a dialog's parts, `montage_parts.group_takes_by_part`: one after the other in its slot, after its whole takes' tracks) →
the kinds left out dropped → one slot per dialog in script order, every clip widened by the margin (start clamped at 0,
speech kept aligned), all its clips start together, next slot after the latest end + `DIALOG_GAP_SECONDS`;
folders character → setup (only when it uses more than one: `CharacterLine` ranges of `EpisodeRecordingSetups`) →
Good / Bad / Improvisation → tracks re-used by every dialog, or with `MontageOptions.takes_layout` COLORED_CLIPS
(`montage_settings`, the Before tab's Takes radios) plain "<character> N" tracks (`_lay_out_takes`,
`_build_mixed_tracks`), or with TRACK_PER_RUSH a track per (character, rush) straight in the character folder
(`rush_tracks.build_rush_tracks`: every clip of the included kinds at its rush time; an unlinked clip goes to the
nearest linked clip's speaker, same voice first; `cut_rush_clip` / `build_clip_name` shared with the other layouts);
every take clip named "<kind>: …" and colored by kind (`_mark_take_kinds`, item `COLOR`); any
folder without clips is left out (character, setup, kind); every track `is_muted` except Good take 1 / "<character> 1"; gain = `rush_gain.get_gain_db_at`
the clip's middle) and `reaper_project.py` (`write_reaper_project`: flat `<TRACK>` list, `ISBUS` opens / closes the
folders, `MUTESOLO 1` on muted tracks, one `<ITEM>` per clip with `FADEIN` / `FADEOUT` (`MontagePlan.clip_fade_seconds`, at most half the clip), `SOFFS`,
`VOLPAN`, `<SOURCE WAVE|MP3|FLAC|VORBIS>`; every folder of `MontagePlan.list_folders()`: Characters (holding the
character folders, `MontagePlan.characters_folder`) then Sound design; `PEAKCOL` for a colored track or folder,
`MontageColors`: take tracks by kind in `_build_tag_folders`, folders and sound tracks by `_color_folder`).
Plugins: with `MontageOptions.is_plugins_on_folders` (Before ▸ Rushes "Set plugins on character folder track",
`montage_settings.read_is_plugins_on_folders`) a character's and a setup's folder get their plugins from
`MontageOptions.folder_plugins` (`MontageFolder.plugins`); `reaper_project._write_track` adds `reaper_fx_chain.write_fx_chain`
(`<FXCHAIN>`, one `<VST`/`<AU`/`<JS` chunk per plugin; a plugin's chosen preset, `ReaperPlugin.preset_name`, found by
`core/reaper/reaper_presets.find_preset` (the user's in Reaper's `presets/vst-*.ini`, `vst3-<file name>.ini`,
`au-<Maker: Plugin>.ini`,
`js-<path _>.ini`; then factory: a JS effect's `Effects/<path>.rpl`, an AU's read from the plugin by
`core/reaper/au_factory_presets.list_au_factory_presets`: `ctypes` on AudioToolbox, Apple's in the app, others in a
child process, remembered for the session; given as `find_factory_presets`) through
`MontageTab._find_preset`, is written as Reaper does (`write_preset_lines`): a VST's header line, settings by 96 bytes,
name line; an AU's state by 96 bytes (`frame_au_state`); a JS effect's slider line; then `PRESETNAME`. A VST without one
gets `write_empty_state_lines`, an empty settings block Reaper loads with the plugin's defaults; AU and JS without a
block; a VST3 written as a VST, its file name with spaces and its {GUID} closed, its preset's name line kept).
Plugins read back from a project: `core/.../reaper_fx_reading.py` (`ReaperTrack.list_fx_chain_lines` →
`read_fx_chain`: VST/AU/JS kept with their chunk, `ReaperPlugin.chunk_lines`, and `PRESETNAME`; envelopes
(`<PARMENV>`) and pins skipped; a `<CONTAINER Container <name>` read as `FxContainer`; `list_tracks_with_plugins`: one
`TrackPlugins` per track with plugins and one per container under it (`container_name`, `row_key`), each proposed a
`ChainTarget` by `match_name`: a character and setup by name (`match_track`, inherited inside a character's folder),
else a place (`script_places.match_place`)); a plugin with `chunk_lines` is written back unchanged
(`reaper_fx_chain._write_saved_chunk`).
Mapping (`MappingTab`): the picker's project → `list_tracks_with_plugins(project, characters, places)` (places from
`EpisodePage` → `script_places.list_places`) → `plugin_mapping_table.py` (`PluginMappingTable`: a `DataTable`, Maps to
column = `ColumnChoices` of characters, setups, places; duplicates said; `get_chains`) → Import →
`EpisodePluginChains.import_chains`; the chain panel's Preset cell shows "Settings from Reaper" for `chunk_lines`.
Sound design: `montage_sound_cues.py` (`list_montage_sound_cues`: the Sound design tab's cues, `sound_cues.list_sound_cues`,
+ their "To use" recommendations, `find_cue_recommendations`) → `build_montage_plan(..., sound_cues, sound_lengths_by_path)`:
dialogs and cues share one timeline sorted by line (`_place_clips`), a cue's sounds (whole files) start together and the
next slot waits for the longest; `MontagePlan.sound_design_folder` (after the characters): "Sound N" tracks, Nth sound of
each cue, only Sound 1 heard.
Places (Before ▸ Places, `ui/common/montage_places_choices.py`: `MontagePlacesChoices` also in Settings ▸
Edit and Mix; QSettings `montage/add_places`, `montage/places_layout`, `montage/places_one_track_routing`,
`montage/places_track_routing`, None until chosen → `ask_places_choices` (`QInputDialog.getItem`) at the first Generate;
`build_places_options` → `MontageOptions.places`, `MontagePlacesOptions`). `EpisodePage._read_montage_inputs` gives
`MontageSection.build_montage_places` (each place's chain) and `script_places.list_place_lines`.
`montage_plan._place_clips` also returns the `PlacedSlot`s → `montage_places.build_places_folder`
(`place_ranges.build_place_ranges`: a slot's place = last place line in its scene; a place lasts until the next slot
elsewhere) → `MontagePlan.places_folder` (a track per place with `MontageReceive` from Characters, or one track:
a folder around Characters, or a track with a send; `PlacesLayout.is_folder`: the same as folder tracks, each holding
an empty "<name> ambiance" track for the user's clips, `MontageFolder.receives`; `is_one_track` picks the routing) with `ReaperContainer`s (`reaper_fx_chain.write_container` via
`write_fx_chain(..., containers)`) whose bypass is `core/reaper/reaper_envelopes.py` (`0:bypass`,
`build_switch_points`); `reaper_project._write_receive` writes `AUXRECV` + `<AUXVOLENV>`.
Ongoing ▸ Move the places' automation (`OngoingMontageTab.move_places_automation`, enabled by
`place_automation.has_place_containers`) → `reaper_tidying_flow.change_reaper_project` (shared with Tidy: backup,
change, write over or `choose_places_project_path`) → `place_automation.move_place_automation` (`list_heard_clips` →
`map_dialog_clips` → `build_place_ranges`; each container named after a place: its bypass `PT` lines replaced by
`replace_envelope_points`, or one added; a single-place track's `<AUXVOLENV>` too). Its UI and Add places' are in
`ui/episode/montage/place_automation_flow.py` (the tab calls `_change_places`, one ending for Tidy, Move and Add).
Ongoing ▸ Add places (`OngoingMontageTab.add_places`, enabled when the script has places) →
`place_automation_flow.add_places_to_project`: inside `change_reaper_project`, `PlaceMappingDialog` (tracks outside
Characters, `place_adding.propose_place_tracks` by name) → `ask_place_tracks_choice` → `ask_places_choices(parent,
layout)` → `ask_existing_automation` (only when `place_adding.find_last_user_point` finds the user's own automation
points; an `explained_choice_dialog.ask_explained_choice` of `UserAutomationChoice`) → Tidy's
`ask_kept_tracks(..., explanation)` → `place_adding.add_places`: new
tracks (folders when Before's layout `is_folder`: `PlaceAddingRequest.is_folder`) from Before's `build_places_folder` + `reaper_project.write_montage_tracks(source_indexes=Characters)`, put in
the tree (`find_characters_folder`, wrapped or appended) and renumbered (`reaper_project_reading.rebuild_tracks`); a
user's place track: each effect's bypass by `place_automation.set_effect_bypass` in an `AutomationMode`
(`reaper_envelopes.write_points_in_mode`: KEEP, OVERWRITE, or AROUND a kept window), or its effects moved into a
container (`read_fx_chain`). The user's automation windows (`PlaceWindow`: before their last point, or each envelope's
own) are cut out of the places' times (`place_ranges.cut_place_ranges`) before both the effects and the new tracks
(`build_places_folder(..., ranges)`) are written.
Generated projects: `MontageTab.project_generated` and `OngoingMontageTab.project_written` (Tidy into a new file) →
`MontageSection._on_project_written` (`core/.../montage_projects.remember_montage_project`: latest first, max 20) →
`MontageSection.montage_project_paths` (saved as `Episode.montage_project_paths`, `"montage_projects"`; read back by
`EpisodePage.get_episode`; `generated_projects_changed` → `EpisodePages._on_episode_page_changed`) →
`OngoingMontageTab.set_generated_projects` / `MappingTab.set_generated_projects` → the picker's
`generated_projects_list.py` (`GeneratedProjectsList`, a `DataTable`;
`row_activated` → `project_chosen` → `open_reaper_project`; a row dragged as a file URL (`enable_row_drag("text/uri-list")`)
→ the tab's `FileDrop` → `open_reaper_project`; a missing file in italics; menu Show in Finder →
`file_reveal.reveal_in_file_manager`, Remove → `project_forgotten`,
Browse… → `reconnect_requested`, Use a backup ▸ → `restore_requested`) → `ReaperProjectPicker` with
`reaper_project_recovery.py` (`ask_reaper_project_path`, shared with Choose…; `restore_backup`: copy back where it
was, the current file backed up first) → `project_relocated` → `montage_projects.replace_montage_project`.
Backups: `core/.../reaper_backups.py` (`back_up_reaper_project`: Tidy's flow, Generate, a restore over a project;
`list_project_backups`: reads `build_backup_path`'s names, newest first); `MontageSection.set_project_folder` gives
both tabs the Easy Saga project's folder.
Ongoing (`OngoingMontageTab`): an `.rpp` dropped (`FileDrop`) or chosen → `reaper_project_reading.read_reaper_project`
→ `reaper_project_tidying.list_project_tracks` in a multi-select `DataTree` (Kind column: `ColumnChoices.choose_rows`,
Character for folders only; `_Context.recognize`: chosen, saved, a character's name as a whole word
(`build_whole_word_pattern`), `recognize_track_kind`, then a folder right inside Characters/Personnages; the same
recognition drives `plan_tidying`), the characters found named above it; "Also tidy" Sound design / Music / Ambiance and Edit the
original / Create a new project (QSettings `montage/tidy/<kind>`, `montage/tidy_creates_new_project`, the latter also in
Settings ▸ Edit and Mix) → Tidy → `reaper_tidying_flow.tidy_reaper_project`: backup (`build_backup_path`:
`<project>/reaper_backups/<episode id>/<name> <date>.rpp`) → `plan_tidying` → `AskedTracksDialog` for removable tracks
with effects / sends / automation → `apply_tidying` → `write_text_atomically` (original, or `choose_tidied_project_path`).
Kinds chosen by hand → asked → `track_kinds_saved` → `EpisodePages.reaper_track_kinds_saved` →
`ProjectController.add_reaper_track_kinds` (`Project.reaper_track_kinds`, project.json); the controller also pushes the
project folder and the kinds down (`EpisodePages.set_project_folder` / `set_reaper_track_kinds`, like the dictionary).
Core: `reaper_project_reading.py` (`ReaperProject`: head lines, `ReaperTrack` own lines + `ReaperItem`s, tail lines;
written back unchanged but for NAME / ISBUS / MUTESOLO / AUXRECV / items; `build_track_tree` from ISBUS) and
`reaper_project_tidying.py` (a character folder = a folder named after a project character or a speaker; its take folders
merged, its other folders packed apart with "<character> <folder>" as prefix; packing = interval partitioning of clip
blocks (overlaps on one track stay together) → "<prefix> N", unmuted; `_prune` removes leftovers and emptied folders, or
asks; `apply_tidying` re-flattens with `reaper_project.flatten_tree` and re-indexes AUXRECV).
- Another montage format → a writer next to `reaper_project.py` from the same `MontagePlan`; a new folder rule →
  `montage_plan.py`; what the tab shows → `montage_tab.py`. A new tidying rule → `reaper_project_tidying.py`; another
  setting of a Reaper track read or changed → `ReaperTrack` in `reaper_project_reading.py`.

## Finish — `ui/episode/finish/` + `core/episode/finish/`
The fifth feature tab (Go ▸ Finish, Ctrl+7). `finish_section.py` (`FinishSection`, area `finish`): view buttons Tags | SRT
Analysis over an `AreaStack`, like Rushes, and `final_audio_box.py` (the finished episode's file: Choose…, or one audio
file dropped anywhere on the feature, `FileDrop`) shared by both pages; `changed` → `EpisodePages._on_episode_page_changed`
(saved: `Episode.final_audio_path`, `final_transcript`, `final_subtitles`, `final_tags`, `final_srt_path`;
`core/project/finish_storage.py`, the transcript in `transcripts/<id>-final.srt` by `transcript_storage.py`).
- **Tags** (`tags_page.py`, area `finish.tags`): a form; at first show and on "Fill the empty tags",
  `episode_tags.prefill_tags` (the saga's tags from the closest earlier tagged episode, the episode's own from the
  project) through `read_context` = `episode_tag_context.build_tag_context` (set by `EpisodePages._connect_finish_section`;
  project name and actors from `ProjectController` via `EpisodePages.read_project_identity`, the characters' actors
  from `EpisodePage.recording_setups`). "Write tags to the MP3" → `core/episode/finish/mp3_tags.write_mp3_tags`
  (mutagen, ID3 2.3).
- **SRT Analysis** (`srt_page.py`, area `finish.srt`): `final_audio_player.py` (`FinalAudioPlayer(AudioPlayerBlock)`:
  `position_changed` → the table follows; selection ▸ Add a subtitle), `final_analysis_runner.py`
  (`FinalAnalysisRunner`: the shared `ui/common/speech_transcription.py` queue with `TranscriptionOptions(
  is_voice_filtered=False)`, then each line's voice (`get_shared_voice_embedder().compute_signatures`, VOICES state,
  `voices_ready` → `Episode.final_voices`, transcripts/<id>-final.voices.npz; reused while `HeardVoices.is_for` the
  lines and model), then `core/.../final_analysis.analyze_final_episode` in a `BackgroundTask` (alignment in the app's
  Python process, `align_transcript_with`, with the voices and the casting from `EpisodePage.recording_setups` via
  `SrtPage.read_casting`), with `sound_listening.ClapSoundScorer` when the sound models are downloaded), `subtitle_kind_choices.py` (QSettings
  `finish/show_<kind>`), `subtitle_table.py` (`SubtitleTable(DataTable)`) whose signals go to `subtitle_editor.py`
  (`SubtitleEditor`: `core/.../subtitle_editing.py`, the shared `ui/common/dialog_picker_dialog.py` to link a row), Next
  to check (F8), Check all, Save / Export SRT (`subtitle_timing.build_srt_segments` → `audio/srt_file.write_srt`;
  quick lines grouped, a line each with a dash, when `ui/common/finish_settings.read_is_grouping_quick_lines`, with
  `read_timing_rules`: the user's thresholds over finish.toml's). The grouping choices are one widget,
  `ui/common/subtitle_grouping_choices.py` (`SubtitleGroupingChoices`), shown in SRT Analysis (refreshed on show) and
  Settings ▸ Finish (`SettingsDialog._build_finish_tab`, refreshed by `show_choices`), like `MontagePlacesChoices`.
- Core pipeline (`core/episode/finish/`): `finish_script_items.list_finish_items` (speeches with their inline
  indications, character sounds, sound design, indications) → `transcript_alignment.align_transcript` (ordered DP on
  candidate dialogs: bundles of heard lines in a row, `_list_line_bundles`, each measured whole, a line not the
  dialog's words kept only when it makes the bundle more alike; then moved parts, then the parts of exchanges: `dialog_exchanges.find_exchange_parts` on the
  rushes' `dialog_parts.find_dialog_part`, `AlignedLine.part`; with voices, `character_voices.build_voice_part_chooser`
  decides close calls and one-word parts; then the gaps between two dialogs linked in order: `gap_filling.fill_gaps`
  tries every grouping of the lines left there (a sound or another voice skipped, `make_line_voice` from
  `final_analysis._make_line_voice`) against the dialogs missing there, `_Link.segment_indexes` for lines not in a row;
  a gap with one dialog only, missing or heard in part: its lines in its character's voice, `_find_voiced_link`;
  exchange parts keep each character's order, `dialog_exchanges._keeps_character_order`; with the text model, a
  bundle of the alignment's own (`_list_line_bundles`, given as `GapMeaning.list_bundles`) whose meaning is the
  missing dialog's by Rushes' rule (`improvisation_detection.measure_meaning_margin`) is a variation: VARIED, the
  heard words shown, checked (MATCHED, the script's text, when its words are `variation_largest_similarity` alike); the model is built in the alignment process from `ai_models.get_text_embedder_maker`)
  → `character_voices` (each character's voice from its confident lines,
  `pick_speaker`, `find_line_speakers`: the characters of the added lines) → `non_spoken_placement.place_sounds`
  (between the dialogs around each sound: a short added line of the right voice, else the `SoundScorer`, else
  guessed) → `final_subtitles.build_subtitle_rows` (a part shows its words: `finish_script_items.build_part_text`,
  `SubtitleRow.script_part`) + `merge_user_edits` (by `script_key`) → `subtitle_timing` for the SRT. Rules in
  `config/finish.toml` (`FinishConfiguration`); `compute_final_signature` says when an analysis is outdated.
  `scripts/check_finish_alignment.py` runs it on real episodes to tune the rules.
- A new subtitle rule → `subtitle_timing.py`; a new way to find a sound → `non_spoken_placement.py` / `sound_listening.py`;
  what a row shows → `final_subtitles.py` (core) and `subtitle_table.py`.

## Script tab — `ui/episode/script/` (the biggest feature)
`script_tab.py` (`ScriptTab`, ~390 lines) only assembles and wires: widgets built by `script_tab_widgets.py`
(`build_script_tab_widgets`, like `setupUi`: widgets as tab attributes, no connections), then the collaborators
(`_build_collaborators`), then `_connect_texts` / `_connect_tools` / `_connect_lists`.
- **State** — `core/project/episode_state.py` (`ScriptTab.state`: rule-based, AI, corrections, decisions, edited or not,
  corrected script, structure; `load`/`to_episode`, `set_imported_script`, `set_automatic_script`, `set_corrections`,
  `set_edited_elements`, `get_line_lookup`). Line questions (cue? speakers? element ↔ line):
  `core/episode/script/script_line_lookup.py`.
- **Collaborators** (attributes of the tab):
  `views` (`script_views.py`: shown view, display modes `EDIT_MODE` / `READ_MODE` / `ORIGINAL_MODE`, go to a line,
  next line of a character, Cmd+F target, which tools show), `navigator_layout` (`script_navigator_layout.py`: ☰ and
  splitter, QSettings), `corrections` (`script_corrections.py`: undo stack, Undo/Redo, `corrections_applied`),
  `loading` (`script_loading.py`: file dialog, drops via an event filter on the tab and on the texts' viewports
  (`watch_drops_on`: script files only, other drops stay in the text), background analysis, latest request wins),
  `export_actions` (`script_export_actions.py`), `ai_refinement` (`ai_refinement_controller.py`: runs on the state,
  `script_refined`), `picks` (`script_picks.py`), `character_actions` (`character_actions.py`: which cue lines a
  right-click acts on), `renaming` (`character_renaming.py`: rename / merge / re-assign, rewrites cues through the
  editor), `context_menus` (`script_context_menus.py`: structure actions, list rows), `layout_controller`
  (`script_layout_controller.py`, owns `script_formatting`). Info row texts: `script_info.py`.
- **The feature's tabs** — `script_view_selector.py`: Script + one button per list (colors = legend, counts;
  `list_view_occurrences`, `count_items_per_view` say what each list shows),
  list drag/drop to the tree.
- **Follows Reaper's playhead** — `playhead_follow.py` (`PlayheadFollow`, `ScriptTab.playhead_follow`, placed by
  `attach_playhead_follow` at the end of `build_script_tab_widgets`): shown while Settings ▸ Reaper's follow is on; a
  bar (project combo: the episode's `montage_project_paths` + Browse…, saved as `Episode.followed_reaper_project`
  through `followed_project_changed`; a message whose click → `reaper_settings_requested` → `EpisodePages` →
  `MainWindow.show_reaper_settings`). The project is read when chosen and when Reaper saves it or writes a copy
(`QFileSystemWatcher` on the file and its `Backups` folder), from the newest of the project and its copies
(`core/reaper/reaper_project_files.find_newest_project_file`, Reaper's dated copies found by
`file_writing.list_dated_copies`, shared with `reaper_backups.list_project_backups`);
  `core/episode/script/playhead_lines.py` (`map_dialog_clips`: heard clip → dialog by its rush's transcript, else by
  its name; `find_playhead_lines`: the dialogs played, or the directions and notes between) → a third
  `SelectionLayers` layer (`set_playhead_ranges` in both views), kept in view unless the user scrolled or typed < 3 s.
  `EpisodePage._give_sources_to_playhead_follow` gives the projects and the transcripts. One Reaper project per episode
  (`Episode.followed_reaper_project`): `EpisodePage._share_reaper_project` wires Ongoing's and Mapping's
  `ReaperProjectPicker.project_opened` → `PlayheadFollow.follow_project`, and `followed_project_changed` →
  `_open_followed_project` (both pickers; also at opening). Right-click a line (read view,
  editor: the line under the mouse; list row) → `ScriptContextMenus` → `PlayheadFollow.add_go_to_dialog_action`
  (`find_dialogs_at`, else `script_dialogs.find_dialogs_of_speeches` for a character's line or an indication; the dialog's
  earliest `DialogClip`) → `ReaperOscListener.send_playhead` (`/time`, `reaper_osc.encode_osc_message`, to the port
  Reaper listens on, `read_reaper_listen_port`).
- **Tools row of the Script tab** — `script_tab_widgets._build_tools`: ☰ navigator toggle + editor toolbar
  (editor only). `ScriptViews.update_tools_visibility`: the row and the navigator show on the Script tab only.
- **Dictation (Livetyping and one line)** — `script_dictation.py` (`ScriptDictation`, `ScriptTab.dictation`, created in
  `script_tab_widgets._build_tools`) drives both; `live_typing.py` (`LiveTyping`: 🎤 button, Ctrl+Shift+D, the shared
  status text; shown while editing only, hidden → `cancel`) and `line_dictation.py` (`LineDictation`: Ctrl+D action on
  the editor, `ScriptEditor.set_edit_menu_actions` entry, `ElementTypeGutter.dictation_clicked` 🎤/⏹; lines where
  `LineTypeSpec.is_dictated_alone`). Listening: `ui/common/phrase_listener.py` (`PhraseListener`:
  `ui/common/microphone_capture.py` → `ml/phrase_detection.PhraseDetector` pieces every N s, cut at the quietest
  moment, and the whole phrase at the pause → `BackgroundTask(SpeechTranscriber.transcribe_phrase)` on the rushes'
  shared model, GPU when there is one; `piece_heard` / `phrase_heard`, numbered across starts; `stop` finishes,
  `cancel` drops). Each phrase number → a `editor/editor_dictation.DictatedSentence` (rewritten in place, one undo
  step, left alone once the user edits it). At the pause: `core/.../editing/dictation_correction.fix_doubtful_words`
  (names, glossary, script words; both dictionaries) → `dictation_commands.parse_dictation` (Livetyping: the user's
  cues of the language spoken, `dictation_cues.py` `DictationCues.get_language_cues`, resolved once per start in
  `ScriptDictation._build_start`, and "<name> says") → written; then, if on and downloaded, the chosen LLM
  (`label_reranker.model.answer`) in the background → `keep_safe_changes`. Numbers: `config/dictation.toml`
  (`DictationConfiguration`). Settings: `ui/common/dictation_settings.py` (QSettings `dictation/*`).
- **Formatting (WYSIWYG)** — data: `core/episode/script/text_format.py` (`TextFormat`, `FormatRun` in `ScriptLine` /
  `ScriptElement.format_runs`, `EpisodeFormatting` in `Episode.formatting`: line-type changes, characters' and setups'
  formats); layouts carry `text_formats` (`with_type_formats` = the episode's modified layout). Editor: format runs as
  `FORMAT_*` char properties (`editor_block_properties.py`), drawn in layers by `script_editor_highlighter.py`
  (layout → type text format → setup cue → character name → runs); `editor/text_format_toolbar.py` (B I U S, font, size,
  colors, clear) and Cmd+B/I/U → `ScriptFormatting` (`script_formatting.py`) decides: letters, the character's cues,
  the setup's cues, or the line type, as the "Apply to" list says (`format_scope_choice.py`, next to the toolbar:
  `ScriptFormatting.list_targets_at_cursor`, `chosen_target`, fallback setup → character → line; no question). Colors:
  `ColorMenu` (`ui/common/color_choice.py`: squares + Other color…), the buttons give their color on a click. Layouts also keep characters' and setups'
  formats (drawn under the episode's: `ScriptFormatting.set_layout`). Save layout / Save as a new layout… (layout list,
  `layout_save_requested`) → `layout_saving.py` (`plan_layout_save`: one format per type, one popup `LayoutSaveChoicesDialog` for
  the types formatted several ways —
  `core/.../editing/layout_formats.py`) → `layout_editing_requested` → `MainWindow._edit_page_layout` (popup) →
  `ScriptTab.show_page_layout` → `ScriptLayoutController.show_page_layout` finishes the save (episode rules cleared,
  redundant line formats removed). Layout choice, formatting toolbar and layout saving: `script_layout_controller.py`
  (`ScriptTab.layout_controller`; it owns `text_format_toolbar` and `script_formatting`).
  Layout popup (`page_layout_dialog.py`): the sample is formatted directly with a `TextFormatToolbar` (per line type).
- **Export** — File ▸ Export… (Cmd+E) → `ScriptExportActions.open_export_dialog` (`script_export_actions.py`, reads the tab
  through `ExportedScript`; `script_export_dialog.py`: whole script, scenes, a character's lines in 3 modes; a format list
  `EXPORT_FORMATS` = PDF, Fountain, Word, LibreOffice, RTF, Final Draft, text, Markdown, opened on the imported file's format, `get_source_format`)
  → `core/.../editing/script_export.py` (`select_scene_elements`, `select_character_elements`) → a writer by format
  (`_WRITERS_BY_FORMAT`: `fountain_writer`, `docx_writer`, `odt_writer` and `rtf_writer` (page look: `script_page_look.py`), `fdx_writer` (types: `LineTypeSpec.fdx_paragraph_type`),
  `plain_text_writer`: .txt, and .md with "##" scene headings, read back by `read_markdown_file`) or `editor/pdf_export.save_pdf_file` (hidden editor, drawn styles copied, `QPdfWriter`).
  Right-clicks: navigator scenes (multi-select) and the Scenes tab rows "Export these scenes…" go straight to the save dialog
  (`export_scenes`: every format, the imported one first); a character "Export the lines of X…" opens the dialog preselected
  (navigator, Characters tab, script, lists).
- **Search** — Script tab: `script_find_bar.py` (`ScriptFindBar`, a panel floating over the top right of the text
  (`place_over(script_area)`: in no layout, so it never widens the area), opened by Cmd+F or 🔍 (`find_button`),
  closed by Esc or × (`close_panel`); Find next /
  previous keys (Cmd+G / Shift+Cmd+G, F3) are its `next_match_action` / `previous_match_action`, added to the tab; replace row
  (⇄, `replace_action` Cmd+Option+F / Ctrl+H: Replace / Replace all, editor only, `editor_document.replace_document_ranges`); matches of one
  line type or all, drawn with `set_find_selections` of the editor / original text, `get_type_at`). Lists: `SearchField`
  (`ui/common/search_field.py`) above the shared list table (`ScriptViews._list_search_texts`: one search per tab,
  `ScriptOccurrenceTable.set_filter_text`), above the Characters tab's characters and lines, above the navigator's scenes and characters.
- **Navigator** — `script_navigator.py` (Script tab only): vertical splitter, scene panel on top, character
  panel below. Show/hide: ☰, right-click Hide, View ▸ Show ▸ Navigator (`MainWindow._toggle_navigator`, also selects
  the Script tab), QSettings. The scenes alone: `ScriptNavigator.set_scenes_shown` (scenes' right-click Hide scenes,
  characters' right-click Show scenes, View ▸ Show ▸ Scenes = S; QSettings, shared by the episodes).
- **Scene panel** — `scene_navigation_panel.py`: list of scenes (`QListWidget`), "no scenes" hint,
  right-click Hide scenes (only the scenes). Data: `ScriptTab._refresh_analysis_views` → `set_scenes(list_scenes(...))`
  (`core/episode/script/script_overview.py`). Click: `scene_activated(line)` → `ScriptViews.go_to_script_line`
  → editor `go_to_element` or read view selection. Scroll sync: scroll bar of the original text (`ScriptTab._connect_texts`) →
  `highlight_scene_at`.
- **Character highlight** — `character_highlight_panel.py`: episode characters (`set_characters` from
  `_refresh_analysis_views`), multi-selection, color squares (click → own color), right-click menu. Colors:
  `core/episode/script/character_highlight.py` (`assign_highlight_colors`, `list_cue_highlight_ranges`,
  `move_ranges_to_elements`). `highlight_changed` → `ScriptTab.apply_character_highlight` → `set_highlight_ranges`
  of `script_text_view.py` and `editor/script_editor.py` (extra selections, `build_highlight_selections` in
  `script_highlighter.py`). Own color: `character_color_chosen` → `EpisodePages` → `ProjectController.
  set_character_highlight_color` (`ProjectCharacter.highlight_color`) → `set_highlight_own_colors` back to every
  tab. Right-click Highlight colors… → `highlight_settings_requested` → Settings, Highlight tab.
  Click on a name (if right-click ▸ Jump to the next line on click, QSettings): `character_clicked` →
  `ScriptViews.go_to_next_line_of_character` (`find_next_cue_line`) → `go_to_script_line(..., is_focus_moved=False)`,
  then `scroll_cursor_to_top_third`. Own colors are never given as selection colors (`assign_highlight_colors`).
- **Editor** — `editor/script_editor.py` (the QTextEdit: content, events, read-only view; delegates to):
  `editor_document.py` (elements ↔ blocks, writing an element, a line's block format), `editor_line_types.py`
  (`EditorLineTypes`: Return, Tab / Shift+Tab, retyping), `editor_clipboard.py` (copy / paste with types),
  `editor_user_formatting.py` (the user's formats in the document, Cmd+B/I/U), `line_name_completer.py`
  (names proposed in a Character line, places in a Place line: this episode's, then the other episodes', from
  `ScriptViews.refresh_proposed_names`, lists from `core/episode/script/proposed_names.py`); `editor_block_properties.py` (line state stored in blocks),
  `element_type_gutter.py` (CHAR/DIAL column), `script_editor_highlighter.py` (page layout look), `script_editor_toolbar.py`
  (type, layout, font), `page_layout_dialog.py` + `script_page_layouts.py` (user layouts).
- **Spelling of the dialogs** — core `core/episode/script/dialog_spelling.py` (`DialogSpellChecker`: pyspellchecker
  dictionaries fr/en, `detect_dialog_language`; elisions, names, the user's words accepted; spacing issues with their fix).
  UI `script_spelling.py` (`ScriptTab.spelling`): underlines drawn by `script_editor_highlighter.py` (dialog lines only,
  `ScriptEditor.set_spelling_check`), right-click fixes at the top of the editor menu (via `ScriptContextMenus.add_actions_at_element`),
  fixes through `editor_document.replace_text_ranges` (one undo step, formats kept). "Add to the dictionary" →
  `dictionary_word_added` → `EpisodePages` → `ProjectController.add_dictionary_word` (`Project.dictionary_words`, saved
  in project.json) → `EpisodePages.set_dictionary_words` → every tab. "Check spelling" switch: QSettings.
- **Original text view** — `script_text_view.py` (read-only, right-click Change type → `type_change_requested`),
  `script_highlighter.py` (draws the type colors), `change_type_menu.py`.
- **Line type presentation** — `ui/common/line_type_presentation.py`: the one place for a type's translated
  name (singular, plural of the list tabs), light/dark colors, style and color icon; used by the menus, view selector,
  find bar, gutter, highlighters, layout popup. Dark mode test: `is_dark_palette` in `ui/common/color_theme.py`.
- **Lists** — `script_occurrence_table.py` (Dialog, Sound design, To check… rows → `line_activated`; several
  rows selectable, right-click filled by `set_lines_menu_extender`). Also the Characters tab's line list.
- **Characters of the episode** — `character_review/` (overview, stats model, shared/group lines panels); the list
  itself is the shared `ui/common/character_setup_list.py` (`CharacterSetupList`: search + tree, `chosen_changed`) on
  `character_setup_tree_model.py` (`CharacterSetupTreeModel`, `build_setup_rows_by_name`), which Script's
  `CharacterStatsTreeModel` inherits (rename in place, drags). Drag a character
  onto another (`CharacterStatsTreeModel.merge_dropped`) → `character_rename_typed` (the rename flow asks once). Drag rows
  of the selected character's lines (`ScriptOccurrenceTable.enable_line_dragging`, data in `script_line_drag.py`) onto
  a character (`lines_dropped` → `CharacterOverview.lines_reassign_requested` → `CharacterActions.reassign_rows`).
- **Structure menu** — `script_structure_menu.py` (speech relations, indication targets: right-click actions).
- **Rename characters** — everywhere: "Rename…" (navigator, script area, Characters tab, list tabs, project
  Characters page and its inline name edit) or Tools ▸ Rename character… (F2 / ⌘⇧R, `CharacterRenameFlow.rename_focused_character`)
  → `character_rename_requested` → `CharacterRenameFlow.rename_character` (dialog; merge question via
  `ProjectController.find_other_character_name`) → `ProjectController.rename_character` (`with_character_renamed` in
  `core/project/project_characters.py`, then `EpisodePages.rename_character` → each `ScriptTab.rename_character`;
  the cues of names merged into the character are rewritten too: episode merges `list_merged_variants`, project
  `script_names`; `rename_names_in_text`).
  Double-click a name: Characters tab table (`CharacterStatsTreeModel.character_name_edited` → `ScriptTab.character_rename_typed`
  → rename everywhere); a click on the Character cell of a list row: Re-assign to ▸ the characters / New character…
  (`ScriptOccurrenceTable.set_character_choices` → `CharacterActions.reassign_rows_or_ask`: the selected rows' cues
  only); other cells still jump to the line on a double-click.
  "X is the same character as ▸" (`add_character_actions` / `add_same_character_menu` in `ui/common/character_menu.py`, also the navigator and Project ▸ Characters: script and list menus via
  `CharacterActions.merge_requested`, episode Characters table) → `character_rename_typed` → the rename flow asks once.
  F2 / ⌘⇧R where names are edited in place (tree, Characters tables) opens the name cell instead of the dialog.
  Merging = renaming the merged name to the kept one: `ProjectController.merge_characters` (Characters page) and
  the episode's "Same character" (`CharacterOverview.characters_merge_requested` → `CharacterRenaming.merge_characters`,
  then `EpisodePages.characters_merge_requested` → `ProjectController.rename_character`) rewrite every script.
  Undo of a rename or merge (whatever started it): `ProjectController.rename_character` keeps the project before and
  right after (`_rename_undo_point`) and emits `character_renamed` → `CharacterRenameFlow` shows "Undo" in the status bar;
  Tools ▸ Undo the rename (⌥⌘Z) → `ProjectController.undo_rename` (refused when anything changed since).
  A merged name no cue uses any more is forgotten (free again): `without_unused_merges` at each edit
  (`EpisodeScriptState.set_edited_elements`), unused `script_names` dropped by `sync_project_characters`.
  Chosen cue lines only: in the editor / original text, Shift+Cmd/Ctrl-click picks one cue (`cue_pick_requested`,
  `is_cue_pick_click`; Shift-click alone extends the text selection), drawn with the highlight; the menu acts on all
  picks, else on the cue lines of a selection over several lines (`CharacterActions._list_selected_cue_lines`). Or rows selected in a list → "Re-assign to ▸" (names, then "New character…";
  `ui/common/character_menu.py`) → `CharacterRenaming.reassign_cue_lines`. Both rewrite cues with `_rewrite_elements`
  (editor `replace_element_texts`, then the usual edit path; `core/episode/script/character_rename.py` for the
  text and decisions; edited scripts' structure decisions follow via `renamed_line_texts` + `with_current_line_texts`).

## Script core — `core/episode/script/`
- **Directions typed** — `analysis/direction_classification.py`: keywords (sure), else the sound library's glossary
  (`core/application/sound_library/sound_glossary_fr_en.tsv`, a kind per word: sound / voice / action / movement /
  ambience / place…; `file_name_words.find_word_kinds`): more sound than acting words → sound design to check; a
  sound-design line naming a place → `PLACE` ("Place and ambience"). `script_analyzer.RULES_VERSION`: a saved episode
  with older rules (text not edited) is classified again on load (`project_storage._read_analyses`).
- New line type recipe: `script_element_type.py` + a `LineTypeSpec` (high); `line_type_presentation.py` color / names
  (high); `page_layouts.py` built-in formats and sample (high); Fountain prefix in `fountain_reader.py`, a native name
  in `script_line_classifier._NATIVE_TYPES_BY_FDX_TYPE` (mid); tests listing the catalog's order and Tab cycles (mid).
- **Line types** — `line_types.py`: the catalog (`LineTypeSpec` per type: direction, cue, dialog, spoken, Return/Tab
  rules, editor type, default tag, Fountain prefix…). Logic that depends on the type asks it; `ClassifiedLine` gives
  `cue_segment`, `is_cue_line`, `is_scene_heading_line`, `dialog_segments`. `tests/test_code_quality.py` keeps type names
  in their homes (allow-list that only shrinks).
- **Names** — `name_matching.py`: `name_key` (identity of a name: case, spaces and accents ignored, "Élise" = "elise"),
  `build_whole_word_pattern` (names as whole words in a text, same tolerance; rename, highlight, editor highlighter),
  `remove_accents`. Saved character formats are re-keyed with `name_key` on load.
- Models: `script_line.py` (lines, text runs), `script_element_type.py`, `loaded_script.py`, `classified_script.py`.
- `loading/`: `script_loader.py` + `readers/` (one per format). New format: a reader (high) + `SCRIPT_READERS_BY_EXTENSION` in the loader (high).
- `analysis/`: `script_analyzer.py` (entry), `script_line_classifier.py`, `script_line_markers.py`,
  `character_cue_parsing.py`, `direction_classification.py`, `script_format_profile.py`, `type_corrections.py`,
  `ai_type_refinement.py` (+ `ml/`), `paragraph_joining.py`, `cue_filtering.py` (which parsed cues are real: formatted
  like the main characters' names, not a speech said right after a name; used by the profile and the classifier).
  Pipeline (`analyze_script`): reader → profile → `join_wrapped_lines` (only lines a reader marked
  `continues_previous_line`: PDF geometry, hard-wrapped .txt/.md; kept apart when they start a known cue, a heading or "[…]") →
  profile again → classifier. The classifier also reads paragraphs: with inline cues a paragraph after a speech
  goes on with it (`dialog_continuation`, to check); a "[…" direction over several paragraphs
  (`find_multiline_direction_lines` in `script_line_markers.py`) holds no cue. A wrongly typed line that continues
  a paragraph: the reader's wrap test (high), `paragraph_joining` or the classifier's speech state (high).
- `editing/`: `script_elements.py` (editor model ↔ analysis), `element_type_navigation.py` (Return/Tab rules),
  `script_element_clipboard.py`, `page_layouts.py`, `fountain_writer.py` (export).
- `script_overview.py` (scenes, occurrences, stats), `script_structure.py` (speeches, targets),
  `character_identity.py` (the user's decisions: merges, splits, group lines; applied to the analysis),
  `character_suggestions.py` (similar names with a verdict, shared names, group lines; `ProjectNameKnowledge`).

## Shared core — `core/common/` (no Qt; `audio/` and `ml/` may use it too)
- `text_folding.py` (accents, œ/æ/ß, words), `file_writing.py` (written whole: project, transcripts, library list,
  Reaper list, AI cache, waveform cache; `read_json_or_none`; `format_file_date` for dated copies: configuration
  history, Reaper backups; `find_free_path`; `make_safe_file_stem` / `with_extension`: file names from the user's text,
  valid on every system), `vectors.py` (`normalize`, `normalize_rows`, `dot`, `centroid`), `model_protocols.py`
  (`TextEmbeddingModel`, `LabelRankingModel`, `AudioEmbeddingModel`, `TextsEmbedder`: what the core asks of a model), `spelling_dictionaries.py` (loaded once),
  `sentence_ends.py` (`is_sentence_end`: transcripts and subtitles), `path_keys.py` (`make_path_key`: a path compared
  whatever its writing, e.g. Reaper's clips against the rushes).

## Reaper — `core/reaper/` (no Qt, no feature) and `ui/common/reaper/`
- `reaper_text.py` (`quote_for_reaper`: .rpp and media explorer list; `split_reaper_line` reads a line back;
  `find_chunk_end`, `count_depth_change`, `list_own_line_indexes`, `list_sub_chunks`: a chunk's settings and sub-chunks),
  `reaper_project_reading.py` (an .rpp read to be changed and written back: tracks, items, `list_fx_chain_lines`),
  `reaper_folders.py` (`flatten_tree`, `write_isbus`: folder depths), `reaper_fx_chain.py` (`<FXCHAIN>` written),
  `reaper_plugins.py` (`ReaperPlugin`, `read_plugin_catalog` from Reaper's resource folder: VST/VST3, AU, JS, tags;
  `PluginCatalog.list_categories` / `filter_plugins`; `find_reaper_resource_folder`; chosen per episode in
  `plugin_chains.py`), `reaper_presets.py` (VST, VST3, AU and JS presets).
- `reaper_install.py` (`find_reaper_resource_folder` / `get_reaper_resource_folder`, `is_reaper_installed`,
  `is_reaper_running` (None: cannot tell, treated as running): shared by the plugins and the sound library's Media
  Explorer database; `find_default_reaper_program` and `build_open_command`: Open in Reaper), `reaper_osc.py`
  (`decode_osc_packet`, `encode_osc_message`), `reaper_project_clips.py` (`list_heard_clips`: a project's heard clips,
  their rush (a name alone resolved from the project's folder) and offset), `reaper_project_files.py` (the newest copy).
- `ui/common/reaper/reaper_settings.py` (QSettings `reaper/…`: Reaper's folder, its program, `read_is_playhead_followed`,
  `read_playhead_color`; `get_reaper_settings_notifier`), `reaper_osc_listener.py` (`get_osc_listener`: a
  `QUdpSocket` on 127.0.0.1:`reaper/osc_port`, `time_changed` / `playing_changed`, `is_receiving`, `port_error`;
  `follow_setting` starts it while following is on; `send_playhead` to `reaper/osc_reaper_port`, 8000). Settings ▸ Reaper: `ui/application/reaper_settings_page.py`
  (`SettingsDialog.REAPER_TAB_INDEX`, `MainWindow.show_reaper_settings`). `reaper_file_filter.py`
  (`get_reaper_project_filter`: `*.rpp *.RPP` in every file dialog).
- The montage's own Reaper logic stays in montage: `reaper_project.py` (writer of a `MontagePlan`), tidying, backups,
  `reaper_fx_reading.py` (plugins matched to characters).
- `core/episode/script/line_anchor.py`: a saved decision found again on its line after edits (structure, types,
  speakers, clip links, sound recommendations). `ml/onnx_session.py`: ONNX models on the CPU.

## Audio core — `audio/` (no Qt)
- `audio_formats.py` (accepted extensions), `audio_file_info.py` (sample rate, frames, channels, duration),
  `waveform_peaks.py` (min/max per 256 samples, read block by block with progress; soundfile/libsndfile),
  `time_code.py` (hh:mm:ss.mmm, any decimal separator), `srt_file.py` (SubRip read / write), `speech_audio.py` (16 kHz mono for speech to text), `saturation_detection.py` (clipping: 3+ samples at >= 0.999 on a channel, runs
  closer than 50 ms merged; its rule and constants are at its top).

## Translations — `i18n/`
Every visible string: `self.tr()` (or `QCoreApplication.translate` outside a QObject), then lupdate → French in
`easy_saga_fr.ts` → lrelease (`.qm` committed). Contexts are class names. `LanguageManager` (`i18n/__init__.py`)
installs the app's `.qm` and Qt's own, then the user's rewritten texts last (asked first, English too):
`i18n/translation_catalog.py` (`TranslationOverrides(QTranslator)`, saved in the app data folder's
`translations.json` given by `app.py`; `read_ts_entries` reads the shipped `.ts`; `is_translation_safe` checks the
placeholders). Language ▸ Edit translations… → `ui/application/translation_editor_dialog.py` (a `DataTable`, always
wrapped, multi-line English and French cells; each change → `LanguageManager.apply_overrides`, the whole app
retranslated); Location and Description: `ui/application/translation_places.py` (the `ui/` folder → a place).

## Tests — `tests/`
Flat, `test_<module>.py`; GUI tests offscreen with pytest-qt (`conftest.py` isolates the app data and clears the
tests' own QSettings before each test). A test file never imports another one: data and helpers shared by several
files live in `<source>_fixtures.py` (the fixtures of `test_<source>.py`, e.g. `dialog_matching_fixtures.py`) or in a
module named after what it does (`waveform_gestures.py`: real mouse drags on a waveform).
Main integration tests: `test_main_window.py`, `test_script_tab.py`, `test_rushes_tab.py`.

## Hotspots (to watch)
- Repeated: the view buttons over an `AreaStack` with `PageButtons` are wired the same way in `rushes_section.py`,
  `montage_section.py` and `finish_section.py` (a shared parent section would hold it).
- Fragile: QObjects that own timers must have a Qt parent (a parentless one outlived its window in tests).
- Fragile: never change a QTextDocument while walking its fragments (list them first: `clear_user_format_between`).
- Fragile: a pyqtgraph item that accepts drags on hover gets the whole drag, and no other item is tried. A band whose
  body must not move (`_EdgesOnlyRegion`: clips, selections) overrides `hoverEvent` too, else a drag inside it reaches
  nothing. Tests of mouse drags hover first, as a real mouse does (`_hover` in `tests/waveform_gestures.py`).
- Fragile: a QMimeData made in Python must outlive its use by the clipboard (`editor_clipboard._keep_alive`); else the
  app crashed on quit after a copy (`tests/test_editor_clipboard.py`). Same in tests: keep the QMimeData of a
  built QDragEnterEvent / QDropEvent in a variable, or reading the event crashes.
