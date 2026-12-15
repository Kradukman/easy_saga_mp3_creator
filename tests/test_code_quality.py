"""The code keeps the limits of the coding skills: no god class, short functions, line type logic in one place.

The allow-lists are empty: nothing is over a limit. Keep them so: never add an entry, split first. (They held the
classes and modules to split; an entry could only go down.)
"""

import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

from hard_coded_numbers import count_inline_numbers, list_named_numbers, read_module

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
SOURCE_ROOT = REPOSITORY_ROOT / "src" / "easy_saga"
_MEASURE_PATH = REPOSITORY_ROOT / ".claude" / "skills" / "expert-software-architect" / "measure_code_quality.py"
_MEASURE_SPEC = importlib.util.spec_from_file_location("measure_code_quality", _MEASURE_PATH)
measure_code_quality = importlib.util.module_from_spec(_MEASURE_SPEC)
_MEASURE_SPEC.loader.exec_module(measure_code_quality)

MAX_CLASS_LINES = 400
MAX_MODULE_LINES = 600
MAX_FUNCTION_LINES = 50

# God classes, modules and long functions allowed over the limits: none (never add one).
OVERSIZED_CLASSES = {}
OVERSIZED_MODULES = {}
LONG_FUNCTIONS = {}

# Where the logic of each line type may live: the catalog, its presentation, and what produces types.
LINE_TYPE_HOMES = (
    "core/episode/script/script_element_type.py",
    "core/episode/script/line_types.py",
    "ui/common/line_type_presentation.py",
    "core/episode/script/analysis/",
    "core/episode/script/loading/",
    "core/episode/script/editing/page_layouts.py",  # the built-in layouts: a format per line type
)
# Modules allowed to name line types outside their homes: none (never add one).
SCATTERED_LINE_TYPE_LOGIC = {}


def test_classes_stay_small():
    class_lines = {
        f"{class_unit.module} {class_unit.name.removeprefix('class ')}": class_unit.line_count
        for class_unit in measure_code_quality.list_classes()
    }
    _check_limit(
        class_lines, MAX_CLASS_LINES, OVERSIZED_CLASSES, "OVERSIZED_CLASSES", "Split the class (a collaborator per job)"
    )


def test_modules_stay_small():
    _check_limit(
        measure_code_quality.measure_module_lines(),
        MAX_MODULE_LINES,
        OVERSIZED_MODULES,
        "OVERSIZED_MODULES",
        "Split the module",
    )


def test_functions_stay_short():
    function_lines = {
        f"{function.module} {function.name}": function.line_count for function in measure_code_quality.list_functions()
    }
    _check_limit(
        function_lines, MAX_FUNCTION_LINES, LONG_FUNCTIONS, "LONG_FUNCTIONS", "Split the function into named steps"
    )


def test_line_type_logic_stays_with_the_line_types():
    scattered_counts = {
        module_name: member_count
        for module_name, member_count in measure_code_quality.count_line_type_members().items()
        if not module_name.startswith(LINE_TYPE_HOMES)
    }
    problems = [
        f"{module_name} names line types {member_count} times: "
        "ask the line type catalog (core/episode/script/line_types.py)"
        for module_name, member_count in scattered_counts.items()
        if member_count > SCATTERED_LINE_TYPE_LOGIC.get(module_name, 0)
    ]
    problems += [
        f"{module_name}: {scattered_counts.get(module_name, 0)} now, "
        f"lower SCATTERED_LINE_TYPE_LOGIC (was {allowed_count})"
        for module_name, allowed_count in SCATTERED_LINE_TYPE_LOGIC.items()
        if scattered_counts.get(module_name, 0) < allowed_count
    ]
    assert not problems, "\n".join(problems)


def _check_limit(
    sizes: dict[str, int], limit: int, allowed_sizes: dict[str, int], allow_list_name: str, advice: str
) -> None:
    """Over the limit only if allowed, never more than allowed; an allowed size that went down must be lowered."""
    problems = [
        f"{name}: {size} lines (limit {limit}). {advice}."
        for name, size in sizes.items()
        if size > max(limit, allowed_sizes.get(name, 0))
    ]
    problems += [
        f"{name}: {sizes.get(name, 0)} lines now, lower {allow_list_name} (was {allowed_size})"
        for name, allowed_size in allowed_sizes.items()
        if sizes.get(name, 0) < allowed_size
    ]
    assert not problems, "\n".join(problems)


# What may be tuned is in the configuration files (`easy_saga/config/*.toml`). The numbers still in the code, by module:
# those left to move, and the facts of a model, a format or Qt. The list may only shrink.
HARD_CODED_NUMBERS_PATH = REPOSITORY_ROOT / "tests" / "hard_coded_numbers.json"
CONFIGURATION_LIMITS_HOME = "core/common/configuration/sections.py"


def test_no_new_hard_coded_number():
    """A new threshold, size, delay or count goes in a configuration file (or is a named fact, listed on purpose)."""
    allowed_numbers = json.loads(HARD_CODED_NUMBERS_PATH.read_text(encoding="utf-8"))
    problems = []
    for module_path in SOURCE_ROOT.rglob("*.py"):
        module_name = module_path.relative_to(SOURCE_ROOT).as_posix()
        if module_name == CONFIGURATION_LIMITS_HOME:
            continue
        allowed = allowed_numbers.pop(module_name, {"named": [], "inline": 0})
        module_tree = read_module(module_path)
        named_numbers, inline_count = list_named_numbers(module_tree), count_inline_numbers(module_tree)
        if named_numbers != set(allowed["named"]) or inline_count != allowed["inline"]:
            new_names, gone_names = named_numbers - set(allowed["named"]), set(allowed["named"]) - named_numbers
            problems.append(
                f"{module_name}: new {sorted(new_names)}, gone {sorted(gone_names)}, "
                f"written inline {inline_count} (listed {allowed['inline']})"
            )
    problems += [f"{module_name}: gone, remove it from the list" for module_name in allowed_numbers]
    assert not problems, "Use a configuration file, or make the list smaller:\n" + "\n".join(problems)


# Qt boilerplate with one helper each in ui/common: what only the helper may write.
QT_HELPER_HOMES = {
    "Type.LanguageChange": "ui/common/retranslation.py",
    "Type.PaletteChange": "ui/common/retranslation.py",
    "QColorDialog": "ui/common/color_choice.py",
    "setExtraSelections": "ui/common/text_view_selections.py",
    "createIndex(": "ui/common/two_level_tree_model.py",
    "Reason.Keyboard": "ui/common/keyboard_context_menu.py",
}


def test_qt_boilerplate_goes_through_the_shared_helpers():
    """No widget writes its own changeEvent, color dialog, extra-selection layering, tree index plumbing or keyboard
    context menu."""
    scattered_uses = [
        f"{_relative_path(module_path)} uses {written_text} (use {helper_home})"
        for module_path in SOURCE_ROOT.rglob("*.py")
        for written_text, helper_home in QT_HELPER_HOMES.items()
        if _relative_path(module_path) != helper_home and written_text in module_path.read_text(encoding="utf-8")
    ]

    assert not scattered_uses, "\n".join(scattered_uses)


def test_ruff_finds_nothing():
    """Lint and format rules of pyproject.toml ([tool.ruff]: line length 120)."""
    for ruff_arguments in (["check"], ["format", "--check"]):
        ruff_run = subprocess.run(  # through Python: ruff's program is in Scripts\ on Windows, not next to python
            [sys.executable, "-m", "ruff", *ruff_arguments, "src", "tests"],
            capture_output=True,
            text=True,
            cwd=REPOSITORY_ROOT,
        )
        assert ruff_run.returncode == 0, ruff_run.stdout + ruff_run.stderr


# Colors of content, not of the app's chrome: they stay where they are (see the expert-ui-designer skill).
CONTENT_COLOR_HOMES = (
    "ui/common/theme/",  # the theme files and their tokens
    "ui/common/line_type_presentation.py",  # the color of each line type
    "ui/common/take_kind_presentation.py",  # the color of each kind of take (and its dot's outline)
    "ui/episode/script/editor/text_format_toolbar.py",  # the user's default text and background colors
    "ui/episode/script/layout_saving.py",  # a color in an example of a docstring
    "ui/common/color_choice.py",  # the swatches the user picks from
    "ui/common/highlight_colors.py",  # the border of those swatches, on any background
    "ui/common/color_icons.py",  # the outline of every color icon, on any background
)
_HEX_COLOR_PATTERN = re.compile(r'#[0-9a-fA-F]{6}\b|QColor\("[a-z]+"\)')


def test_ui_colors_come_from_the_theme():
    """No hex color or named color in a UI file: chrome colors are theme tokens (current_tokens())."""
    scattered_colors = [
        f"{_relative_path(module_path)}: {color_match.group()} (use current_tokens())"
        for module_path in (SOURCE_ROOT / "ui").rglob("*.py")
        if not _relative_path(module_path).startswith(CONTENT_COLOR_HOMES)
        for color_match in _HEX_COLOR_PATTERN.finditer(module_path.read_text(encoding="utf-8"))
    ]

    assert not scattered_colors, "\n".join(scattered_colors)


def test_only_the_theme_writes_stylesheets():
    """Widgets ask for a look with set_style_state / set_style_role / set_text_role, styled in the theme's QSS."""
    styled_modules = [
        _relative_path(module_path)
        for module_path in SOURCE_ROOT.rglob("*.py")
        if not _relative_path(module_path).startswith("ui/common/theme/")
        and "setStyleSheet(" in module_path.read_text(encoding="utf-8")
    ]

    assert not styled_modules, "\n".join(styled_modules)


# Every table is built on ui/common/tables/ (DataTable, or TableBehavior for a view with its own model).
_TABLE_WIDGET_NAMES = ("QTableView", "QTableWidget", "QTreeView", "QTreeWidget")
_SHARED_TABLE_NAMES = ("DataTable", "DataTree", "attach_table_behavior", "TableBehavior")
_TABLE_EXCEPTIONS = (
    "ui/navigation/navigation_sidebar.py",  # one column, no header: a navigation tree, not a table
)
# What only ui/common/tables/ may do to a table: the user resizes every column; values are re-assigned from lists.
_TABLE_HOME_ONLY = ("setSectionResizeMode", "openPersistentEditor", "setItemDelegateForColumn", "configure_list_view")


def test_every_table_is_built_on_the_shared_table():
    """Resizable columns, re-assign by a list (a click on the cell, or the right-click menu), Cmd/Ctrl+C: alike."""
    table_modules = [
        module_path
        for module_path in (SOURCE_ROOT / "ui").rglob("*.py")
        if not _relative_path(module_path).startswith(("ui/common/tables/", *_TABLE_EXCEPTIONS))
    ]
    hand_made_tables = [
        _relative_path(module_path)
        for module_path in table_modules
        if any(name in (text := module_path.read_text(encoding="utf-8")) for name in _TABLE_WIDGET_NAMES)
        and not any(name in text for name in _SHARED_TABLE_NAMES)
    ]
    home_only_uses = [
        f"{_relative_path(module_path)} uses {written_text}"
        for module_path in table_modules
        for written_text in _TABLE_HOME_ONLY
        if written_text in module_path.read_text(encoding="utf-8")
    ]

    assert not hand_made_tables, "Build these tables on ui/common/tables/: " + ", ".join(hand_made_tables)
    assert not home_only_uses, "\n".join(home_only_uses)


# Every audio block inherits ui/common/audio_block.py: its parts are created there only.
_AUDIO_BLOCK_PARTS = ("AudioPlayback", "WaveformView", "TransportBar", "AudioVolume")


def test_every_audio_block_inherits_the_shared_audio_block():
    """A new audio block inherits AudioBlock; a feature every block wants goes to AudioBlock, not to one block."""
    hand_made_parts = [
        f"{_relative_path(module_path)} creates {part}"
        for module_path in (SOURCE_ROOT / "ui").rglob("*.py")
        if _relative_path(module_path) != "ui/common/audio_block.py"
        for part in _AUDIO_BLOCK_PARTS
        if re.search(rf"(?<!class )\b{part}\(", module_path.read_text(encoding="utf-8"))
    ]

    assert not hand_made_parts, "\n".join(hand_made_parts)


# Shared homes of the core (core/common/): what only they may write.
_CORE_SHARED_HOMES = {
    "unicodedata.normalize": "core/common/text_folding.py",  # accents and ligatures fold one way
    "os.replace(": "core/common/file_writing.py",  # files written whole or not at all
    "linalg.norm": "core/common/vectors.py",  # vectors made unit length one way (never divided by zero)
    "InferenceSession(": "ml/onnx_session.py",  # ONNX models loaded on the CPU one way
    "SpellChecker(language": "core/common/spelling_dictionaries.py",  # the dictionaries loaded once for the app
    "menu.exec(": "ui/common/context_menu.py",  # a menu shown when it has actions, always freed
    "QStandardPaths.writableLocation(": "ui/common/app_folders.py",  # the app's data and cache folders
}


def test_the_core_shared_pieces_live_in_one_place():
    """Text folding, file writing, vectors, ONNX sessions (the shared pieces): written once, used everywhere."""
    scattered_uses = [
        f"{_relative_path(module_path)} uses {written_text} (use {home})"
        for module_path in SOURCE_ROOT.rglob("*.py")
        for written_text, home in _CORE_SHARED_HOMES.items()
        if _relative_path(module_path) != home and written_text in module_path.read_text(encoding="utf-8")
    ]

    assert not scattered_uses, "\n".join(scattered_uses)


def test_every_search_is_a_search_field():
    """Esc empties every search: a QLineEdit used as a search is a SearchField (ui/common/search_field.py)."""
    plain_searches = [
        _relative_path(module_path)
        for module_path in (SOURCE_ROOT / "ui").rglob("*.py")
        if re.search(r"search_field = QLineEdit\(|setFilterFixedString\(", module_path.read_text(encoding="utf-8"))
    ]

    assert not plain_searches, "Use SearchField / SearchProxyModel: " + ", ".join(plain_searches)


def test_file_drops_are_watched_one_way():
    """A drop of files is a FileDrop (ui/common/file_drop.py): no other drag-enter / drop event filter for files."""
    hand_made_drops = [
        _relative_path(module_path)
        for module_path in (SOURCE_ROOT / "ui").rglob("*.py")
        if _relative_path(module_path) != "ui/common/file_drop.py"
        and "QEvent.Type.Drop" in (text := module_path.read_text(encoding="utf-8"))
        and ".urls()" in text
    ]

    assert not hand_made_drops, "Use FileDrop: " + ", ".join(hand_made_drops)


# Splitters that hold no area themselves: the layout's own, and the one around the navigator and the script's pages.
_SPLITTERS_WITHOUT_AREAS = (
    "ui/common/docking/dock_host.py",
    "ui/episode/script/script_tab_widgets.py",
)


def test_every_splitter_holds_dockable_areas():
    """A part of a page is a `DockableArea`, put in its splitter by its home (`expert-gui-pyside-developer` § 1d)."""
    problems = []
    for module_path in sorted((SOURCE_ROOT / "ui").rglob("*.py")):
        relative_path = module_path.relative_to(SOURCE_ROOT).as_posix()
        source = module_path.read_text(encoding="utf-8")
        if "QSplitter(" not in source or relative_path in _SPLITTERS_WITHOUT_AREAS:
            continue
        if ".home)" not in source or "remember_splitter_sizes(" not in source:
            problems.append(relative_path)
    assert not problems, "Use area.home and remember_splitter_sizes: " + ", ".join(problems)


def _relative_path(module_path: Path) -> str:
    """The module's path in the package, with "/" on every system (the lists above are written so)."""
    return module_path.relative_to(SOURCE_ROOT).as_posix()
