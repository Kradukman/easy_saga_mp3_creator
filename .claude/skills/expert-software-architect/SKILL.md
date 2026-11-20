---
name: expert-software-architect
description: Software architect of this project (Easy Saga MP3 Creator). Use BEFORE editing code whenever the files to change are not obvious from a single file — a feature request, a UI tweak ("add a line between scenes", "highlight on click"), a bug whose location is unknown, "where is X / which files", planning a feature — to rank files by their chance to be edited from the code index instead of reading the code. Use AFTER a change that adds, moves or rewires a feature, a file or a signal, to keep docs/architecture/ up to date.
---

# Expert software architect

Find where a change goes **from the maps, not by reading the code**, then keep the maps true.

- `docs/architecture/feature_map.md`: **hand-written**, short. It lists each feature with its files, the flows
  between them (signals, calls), the change recipes and the hotspots. Read it first.
- `docs/architecture/code_index.md`: **generated** by `build_code_index.py` (this folder). It lists every module
  with its role, `uses` / `used by`, classes with Qt signals and public methods, functions, constants, and
  every `sender.signal → handler` connection. Search it (grep); never edit it by hand.

## 1. Before a change: rank the files

1. **Feature map**: find the feature(s) the request touches, their files, flows and any matching recipe.
2. **Code index**: grep it for the names involved: the widget or class, its signals (`signals:`), who
   handles them (`connects:`), and who depends on the module (`used by:`) when a public API may change.
3. **Rank** every candidate file in a short table, one reason per line:

   | Chance | Meaning | Action |
   |---|---|---|
   | **High** | the change surely lands here | open it first |
   | **Mid** | wiring or callers: a new signal, parameter or data may be needed | open only if the High file needs it |
   | **Low** | same feature, unlikely to change | don't open unless the High/Mid files point to it |
   | **None** | everything else | never opened |

   Add the test file(s) to update (`tests/test_<module>.py`, or the integration tests named in the map).
4. Open the High files and read only the relevant part (search the symbol, read around it). Never read
   whole folders "to understand".
5. If the ranking was wrong (the change landed in a Low/None file), fix the map: a recipe or a flow is missing.

### Examples (from the user)

*"Add a line separating the scenes (and characters) in the scene area of the Script tab."*

| Chance | File | Why |
|---|---|---|
| High | `ui/episode/script/scene_navigation_panel.py` | the scene area is its `QListWidget`: separators/spacing are drawn there |
| Mid | `ui/episode/script/script_tab.py` | only if the panel needs new data (`set_scenes` is called in `_refresh_analysis_views`) |
| Low | `core/episode/script/script_overview.py` | `ScriptScene` data; only if a scene needs a new field |
| None | everything else | |

*"Highlight on click in the scene area."* → High: `scene_navigation_panel.py` (`_on_scene_item_clicked`,
`highlight_scene_at`). Mid: `script_tab.py` (`_go_to_script_line` receives `scene_activated`). Low:
`editor/script_editor.py` (`go_to_element`), if the script itself must highlight the line.

## 2. After a change: keep the maps true (same commit)

- Always run `python .claude/skills/expert-software-architect/build_code_index.py`. `tests/test_code_index.py`
  fails while the index is stale.
- Update `feature_map.md` when a feature, a file, a flow between files or a recipe changed (new feature, file
  moved or split, new signal path between levels). Remove what no longer exists. Keep it a few screens long:
  details belong in the generated index, not in the map.
- Commit the map and the index with the code they describe (see `expert-git`).

## 3. Architect duties

- The folder rules live in `expert-python-developer` (core/, by level then feature) and
  `expert-gui-pyside-developer` (ui/). Place new files by those rules; the map must agree with them.
- Watch the **hotspots** section of the map: files over ~600 lines, a class doing two jobs, a cross-feature
  import that breaks the import directions. Note new ones there and mention them to the user; don't refactor
  them unasked.
- When planning a feature, start the plan with the ranking table: it shows the scope before any code is read.
- A feature from `features_txt/NN_*.txt`: the plan starts by writing its status file
  `features_txt/features_claude/NN_*.txt` (see `expert-python-developer` § 1); the last step marks it DONE / PARTIAL.

## 4. Quality checks

- `tests/test_code_quality.py` enforces the limits of `expert-python-developer` (§ 5b, 5c): class ≤ 400 lines, module ≤ 600,
  function ≤ 50, `ScriptElementType.<member>` only in the allowed modules. Its allow-lists hold today's exceptions and may
  only shrink: when you split a class or move type logic to the catalog, remove the entry. They are empty today: keep them
  so (split before going over). It also keeps Qt boilerplate in its `ui/common` helper and runs `ruff check` and
  `ruff format --check` (`[tool.ruff]` in `pyproject.toml`, line length 120): run `.venv/bin/ruff format src tests` after
  editing.
- Coverage: `.venv/bin/pytest --cov=easy_saga --cov-report=term` (93 % on 2026-11-21).
- `python .claude/skills/expert-software-architect/measure_code_quality.py` prints the audit (sizes, complexity, repeated
  blocks, identical functions, private members used from outside, type checks per module). Run it when planning a refactor
  and to update the hotspots of the feature map.

## 5. The generator

`build_code_index.py` uses only the standard library (`ast`): it imports nothing from the app, so it runs in
any Python ≥ 3.11 in a fraction of a second. `--check` exits 1 when the saved index differs from the code.
If the index misses something useful (e.g. a new kind of wiring), improve the generator rather than writing
it by hand.
