# Feature map (hand-written)

Where each feature lives, how its pieces talk, and where a typical change goes. Kept short and up to
date by the `expert-software-architect` skill. For the details of a module (classes, signals, methods,
who uses it), search `code_index.md` (generated). Paths are under `src/easy_saga/`.

Levels (see `features_txt/00_architecture.txt`): **application** (the app's own settings), **project** (the
saga: episodes, characters, actors), **episode** (one episode: Script, later Rushes and Montage).
`ui/` and `core/` follow these levels; `core/` never imports Qt widgets.

**Vocabulary** (the user's words → the code's):
- **feature tabs**: the top tabs of an episode, Script | Rushes | Montage → "sections" (`ui/episode/episode_page.py`).
- **the feature's tabs**: inside a feature, e.g. the Script feature's Script, Scenes, Characters, Dialog,
  Indications, Sound design, Music, Notes, To check → "views" / view buttons (`script_view_selector.py`,
  `VIEW_KEYS`). "The Script tab" is the Script feature's full-script tab (editor or original text).

## Window and project

**Main window** — `ui/main_window.py`
The page stack (episode pages, Characters, Actors), window title, routing of every page key (`show_page`).
It connects everything (`_connect_menus` / `_connect_dialogs` / `_connect_pages` / `_connect_project`): when two
features must talk, the wire is here. Its collaborators:
- `ui/main_menus.py` (`MainWindow.menus`): menus and actions, registered shortcuts, texts. New menu action:
  `_add_action(menu, "id", QKeySequence)` + text in `MainMenus.retranslate` + handler in `MainWindow._connect_menus`;
  shortcuts registry: `ui/application/shortcuts.py`.
- `ui/project_file_actions.py` (`MainWindow.project_files`): new / open / save / save as, unsaved changes, reopen.
- `ui/character_rename_flow.py` (`MainWindow.rename_flow`): rename dialog, merge question, Rename shortcut.
- `ui/navigation/navigation_layout_controller.py` (`MainWindow.navigation`): the tree layout (one place where it
  changes), "Move to tree / Hide" menus, Customize tree dialog.
- `ui/application/sound_library_window.py`: the sound library placeholder.

**Project controller** — `ui/project_controller.py` (owned by the window)
Holds the open `Project` (core), merges what the episode pages report, autosaves, syncs the global
characters. Flow: `ScriptTab.episode_changed` → `EpisodePages.episode_changed` → `ProjectController._on_episode_changed`
→ `project_changed` → `MainWindow._on_project_changed` (title, sidebar, Characters/Actors pages).
- Model and storage: `core/project/project_model.py` (Project, Episode), `project_storage.py` (folder `.esaga`,
  JSON; analysis via `analyzed_script_json.py`), `project_characters.py` (global characters across episodes),
  `project_actors.py`, `recording_setups.py`.
- A new field saved with the project: model (high) + storage (high) + controller (mid) + `tests/test_project_storage.py`.

## Project tree (navigation) — `ui/navigation/`
- `navigation_sidebar.py`: the tree (project pages, episodes and their nodes), episode rename/reorder/import,
  right-click menus, element drops. Emits `page_requested(page_key)` → `MainWindow.show_page`.
- `navigation_layout.py`: where each element goes (tree / tab / hidden), saved in QSettings; page keys
  (`episode:<id>/section:rushes`, `.../scene:<line>`, `.../list:dialog`); translated element names.
- `navigation_layout_dialog.py`: View ▸ Customize tree…
- `ui/common/navigation_element_drag.py`: drag data shared with the episode pages (tabs, list buttons).
- `ui/common/text_scrolling.py`: `scroll_cursor_to_top_third` (text views).
- `ui/common/retranslation.py`: `follow_changes` (language and light/dark changes of every widget, instead of `changeEvent`).
- `ui/common/color_choice.py` (`ask_color`), `text_view_selections.py` (`SelectionLayers`: highlight under the find
  matches), `two_level_tree_model.py` (`TwoLevelTreeModel`: the Characters models' tree plumbing).
- New tree element: `NAVIGATION_ELEMENTS` + `get_element_title` (high), sidebar `_rebuild_tree` (high),
  `MainWindow._show_episode_node` / `show_page` (high), where it shows as a tab (mid).

## Application level — `ui/application/`
Settings window (`settings_dialog.py`: General, Shortcuts, Highlight (`highlight_colors_page.py`: selection
slot colors, saved by `ui/common/highlight_colors.py`; `MainWindow._change_highlight_slot_colors` →
`EpisodePages.set_highlight_slot_colors`)), shortcuts (`shortcuts.py`,
`shortcuts_page.py`), AI analysis models dialog (`ai_analysis_dialog.py`; models in `ui/common/ai_models.py`,
`ml/`). Theme: `ui/common/color_theme.py`. Language: `i18n/__init__.py` (LanguageManager) + Language menu.

## Project pages — `ui/project/`
- Characters (`characters/project_characters_tab.py`, model `project_characters_model.py`, detail
  `character_detail_panel.py`): global characters tree, merge, actor cell, recording setups
  (`ui/common/recording_setup_panel.py`), similar names (`ui/common/similar_names_panel.py`). Signals go to
  MainWindow, which calls the project controller.
- Actors (`actors/actors_page.py`): actors, contacts, casting.

## Episode pages — `ui/episode/`
- `episode_pages.py`: one `EpisodePage` per episode (stack), add/import/remove/rename/reorder, relays the
  Script tab signals up, applies the tab choices of the navigation layout.
- `episode_page.py`: sections Script | Rushes | Montage, tab bar of the sections shown as tabs, tab drag
  out / section drop back.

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
  `loading` (`script_loading.py`: file dialog, drops via an event filter, background analysis, latest request wins),
  `export_actions` (`script_export_actions.py`), `ai_refinement` (`ai_refinement_controller.py`: runs on the state,
  `script_refined`), `picks` (`script_picks.py`), `character_actions` (`character_actions.py`: which cue lines a
  right-click acts on), `renaming` (`character_renaming.py`: rename / merge / re-assign, rewrites cues through the
  editor), `context_menus` (`script_context_menus.py`: structure actions, list rows), `layout_controller`
  (`script_layout_controller.py`, owns `script_formatting`). Info row texts: `script_info.py`.
- **The feature's tabs** — `script_view_selector.py`: Script + one button per list (colors = legend, counts;
  `list_view_occurrences`, `count_items_per_view` say what each list shows),
  list drag/drop to the tree.
- **Tools row of the Script tab** — `script_tab_widgets._build_tools`: ☰ navigator toggle + editor toolbar
  (editor only). `ScriptViews.update_tools_visibility`: the row and the navigator show on the Script tab only.
- **Formatting (WYSIWYG)** — data: `core/episode/script/text_format.py` (`TextFormat`, `FormatRun` in `ScriptLine` /
  `ScriptElement.format_runs`, `EpisodeFormatting` in `Episode.formatting`: line-type changes, characters' and setups'
  formats); layouts carry `text_formats` (`with_type_formats` = the episode's modified layout). Editor: format runs as
  `FORMAT_*` char properties (`editor_block_properties.py`), drawn in layers by `script_editor_highlighter.py`
  (layout → type text format → setup cue → character name → runs); `editor/text_format_toolbar.py` (B I U S, font, size,
  colors, clear) and Cmd+B/I/U → `ScriptFormatting` (`script_formatting.py`) decides: letters, the character's cues,
  the setup's cues, or the line type (questions via `ask_format_target`). Layouts also keep characters' and setups'
  formats (drawn under the episode's: `ScriptFormatting.set_layout`). Save layout / Save as a new layout… (layout list,
  `layout_save_requested`) → `layout_saving.py` (`plan_layout_save`: one format per type, asked when several —
  `core/.../editing/layout_formats.py`) → `layout_editing_requested` → `MainWindow._edit_page_layout` (popup) →
  `ScriptTab.show_page_layout` → `ScriptLayoutController.show_page_layout` finishes the save (episode rules cleared,
  redundant line formats removed). Layout choice, formatting toolbar and layout saving: `script_layout_controller.py`
  (`ScriptTab.layout_controller`; it owns `text_format_toolbar` and `script_formatting`).
  Layout popup (`page_layout_dialog.py`): the sample is formatted directly with a `TextFormatToolbar` (per line type).
- **Export** — File ▸ Export… (Cmd+E) → `ScriptExportActions.open_export_dialog` (`script_export_actions.py`, reads the tab
  through `ExportedScript`; `script_export_dialog.py`: whole script, scenes,
  a character's lines in 3 modes; Fountain or PDF) → `core/.../editing/script_export.py` (`select_scene_elements`,
  `select_character_elements`) → `fountain_writer.save_fountain_file` or `editor/pdf_export.save_pdf_file` (hidden
  editor, drawn styles copied, `QPdfWriter`). Right-clicks open it preselected: navigator scenes (multi-select) and the
  Scenes tab rows "Export these scenes…"; a character "Export the lines of X…" (navigator, Characters tab, script, lists).
- **Search** — Script tab: `script_find_bar.py` (`ScriptFindBar`, always shown top right of the text, Cmd+F; matches of one
  line type or all, drawn with `set_find_selections` of the editor / original text, `get_type_at`). Lists: `SearchField`
  (`ui/common/search_field.py`) above the shared list table (`ScriptViews._list_search_texts`: one search per tab,
  `ScriptOccurrenceTable.set_filter_text`), above the Characters tab's characters and lines, above the navigator's scenes and characters.
- **Navigator** — `script_navigator.py` (Script tab only): vertical splitter, scene panel on top, character
  panel below. Show/hide: ☰, right-click Hide, View ▸ Show ▸ Navigator (`MainWindow`, also selects the Script
  tab), QSettings.
- **Scene panel** — `scene_navigation_panel.py`: list of scenes (`QListWidget`), "no scenes" hint,
  right-click Hide scenes. Data: `ScriptTab._refresh_analysis_views` → `set_scenes(list_scenes(...))`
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
  `editor_user_formatting.py` (the user's formats in the document, Cmd+B/I/U), `character_name_completer.py`
  (names proposed in a Character line); `editor_block_properties.py` (line state stored in blocks), `element_type_gutter.py`
  (CHAR/DIAL column), `script_editor_highlighter.py` (page layout look), `script_editor_toolbar.py`
  (type, layout, font), `page_layout_dialog.py` + `script_page_layouts.py` (user layouts).
- **Original text view** — `script_text_view.py` (read-only, right-click Change type → `type_change_requested`),
  `script_highlighter.py` (draws the type colors), `change_type_menu.py`.
- **Line type presentation** — `ui/episode/script/line_type_presentation.py`: the one place for a type's translated
  name (singular, plural of the list tabs), light/dark colors, style and color icon; used by the menus, view selector,
  find bar, gutter, highlighters, layout popup. Dark mode test: `is_dark_palette` in `ui/common/color_theme.py`.
- **Lists** — `script_occurrence_table.py` (Dialog, Sound design, To check… rows → `line_activated`; several
  rows selectable, right-click filled by `set_lines_menu_extender`). Also the Characters tab's line list.
- **Characters of the episode** — `character_review/` (overview, stats model, shared/group lines panels).
- **Structure menu** — `script_structure_menu.py` (speech relations, indication targets: right-click actions).
- **Rename characters** — everywhere: "Rename…" (navigator, script area, Characters tab, list tabs, project
  Characters page and its inline name edit) or Tools ▸ Rename character… (F2 / ⌘⇧R, `CharacterRenameFlow.rename_focused_character`)
  → `character_rename_requested` → `CharacterRenameFlow.rename_character` (dialog; merge question via
  `ProjectController.find_other_character_name`) → `ProjectController.rename_character` (`with_character_renamed` in
  `core/project/project_characters.py`, then `EpisodePages.rename_character` → each `ScriptTab.rename_character`;
  the cues of names merged into the character are rewritten too: episode merges `list_merged_variants`, project
  `script_names`; `rename_names_in_text`).
  Double-click a name: Characters tab table (`CharacterStatsTreeModel.character_name_edited` → `ScriptTab.character_rename_typed`
  → rename everywhere); Character cell of a list row (`ScriptOccurrenceTable.speaker_edited` → `CharacterRenaming.on_speaker_edited`
  → that line's cue only); other cells still jump to the line.
  Merging = renaming the merged name to the kept one: `ProjectController.merge_characters` (Characters page) and
  the episode's "Same character" (`CharacterOverview.characters_merge_requested` → `CharacterRenaming.merge_characters`,
  then `EpisodePages.characters_merge_requested` → `ProjectController.rename_character`) rewrite every script.
  A merged name no cue uses any more is forgotten (free again): `without_unused_merges` at each edit
  (`EpisodeScriptState.set_edited_elements`), unused `script_names` dropped by `sync_project_characters`.
  Chosen cue lines only: in the editor / original text, Shift+Cmd/Ctrl-click picks one cue (`cue_pick_requested`,
  `is_cue_pick_click`; Shift-click alone extends the text selection), drawn with the highlight; the menu acts on all
  picks, else on the cue lines of a selection over several lines (`CharacterActions._list_selected_cue_lines`). Or rows selected in a list → "Re-assign to ▸" (names, then "New character…";
  `character_rename_menu.py`) → `CharacterRenaming.reassign_cue_lines`. Both rewrite cues with `_rewrite_elements`
  (editor `replace_element_texts`, then the usual edit path; `core/episode/script/character_rename.py` for the
  text and decisions; edited scripts' structure decisions follow via `renamed_line_texts` + `with_current_line_texts`).

## Script core — `core/episode/script/`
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
  `ai_type_refinement.py` (+ `ml/`).
- `editing/`: `script_elements.py` (editor model ↔ analysis), `element_type_navigation.py` (Return/Tab rules),
  `script_element_clipboard.py`, `page_layouts.py`, `fountain_writer.py` (export).
- `script_overview.py` (scenes, occurrences, stats), `script_structure.py` (speeches, targets),
  `character_identity.py` (the user's decisions: merges, splits, group lines; applied to the analysis),
  `character_suggestions.py` (similar names with a verdict, shared names, group lines; `ProjectNameKnowledge`).

## Translations — `i18n/`
Every visible string: `self.tr()` (or `QCoreApplication.translate` outside a QObject), then lupdate → French in
`easy_saga_fr.ts` → lrelease (`.qm` committed). Contexts are class names.

## Tests — `tests/`
Flat, `test_<module>.py`; GUI tests offscreen with pytest-qt (`conftest.py` isolates QSettings and app data).
Main integration tests: `test_main_window.py`, `test_script_tab.py`.

## Hotspots (to watch)
- Fragile: QObjects that own timers must have a Qt parent (a parentless one outlived its window in tests).
- Fragile: never change a QTextDocument while walking its fragments (list them first: `clear_user_format_between`).
- Fragile: a QMimeData made in Python must outlive its use by the clipboard (`editor_clipboard._keep_alive`); else the
  app crashed on quit after a copy (`tests/test_editor_clipboard_exit.py`).
