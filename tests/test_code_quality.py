"""The code keeps the limits of the coding skills: no god class, short functions, line type logic in one place.

The allow-lists hold what is over a limit today. They may only shrink: when a class is split or type logic moves
to the line type catalog, lower or remove the entry (the test says which). Never raise them: split first.
"""

import importlib.util
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[1]
_MEASURE_PATH = REPOSITORY_ROOT / ".claude" / "skills" / "expert-software-architect" / "measure_code_quality.py"
_MEASURE_SPEC = importlib.util.spec_from_file_location("measure_code_quality", _MEASURE_PATH)
measure_code_quality = importlib.util.module_from_spec(_MEASURE_SPEC)
_MEASURE_SPEC.loader.exec_module(measure_code_quality)

MAX_CLASS_LINES = 400
MAX_MODULE_LINES = 600
MAX_FUNCTION_LINES = 50

# Today's god classes, modules and long functions (to split; lines may only go down).
OVERSIZED_CLASSES = {
    "ui/episode/script/script_tab.py ScriptTab": 1407,
    "ui/main_window.py MainWindow": 716,
    "ui/episode/script/editor/script_editor.py ScriptEditor": 625,
}
OVERSIZED_MODULES = {
    "ui/episode/script/script_tab.py": 1604,
    "ui/main_window.py": 794,
    "ui/episode/script/editor/script_editor.py": 775,
    "core/episode/script/character_identity.py": 642,
}
LONG_FUNCTIONS = {
    "ui/episode/script/script_tab.py _build_script_page": 61,
    "core/episode/script/script_structure.py remap_structure_decisions": 51,
}

# Where the logic of each line type may live: the catalog, its presentation, and what produces types.
LINE_TYPE_HOMES = (
    "core/episode/script/script_element_type.py",
    "core/episode/script/line_types.py",
    "ui/episode/script/line_type_presentation.py",
    "core/episode/script/analysis/",
    "core/episode/script/loading/",
)
# Today's modules naming line types elsewhere, with how many times (to move to the catalog; may only go down).
SCATTERED_LINE_TYPE_LOGIC = {
    "core/episode/script/character_highlight.py": 1,
    "core/episode/script/character_identity.py": 6,
    "core/episode/script/editing/element_type_navigation.py": 23,
    "core/episode/script/editing/fountain_writer.py": 9,
    "core/episode/script/editing/page_layouts.py": 34,
    "core/episode/script/editing/script_elements.py": 21,
    "core/episode/script/editing/script_export.py": 6,
    "core/episode/script/script_overview.py": 7,
    "core/episode/script/script_structure.py": 5,
    "core/project/recording_setups.py": 4,
    "ui/episode/script/change_type_menu.py": 14,
    "ui/episode/script/character_review/character_overview.py": 2,
    "ui/episode/script/editor/editor_block_properties.py": 1,
    "ui/episode/script/editor/page_layout_dialog.py": 11,
    "ui/episode/script/editor/script_editor.py": 5,
    "ui/episode/script/editor/script_editor_highlighter.py": 1,
    "ui/episode/script/script_formatting.py": 2,
    "ui/episode/script/script_highlighter.py": 11,
    "ui/episode/script/script_structure_menu.py": 1,
    "ui/episode/script/script_tab.py": 9,
    "ui/episode/script/script_text_view.py": 1,
    "ui/episode/script/script_view_selector.py": 14,
}


def test_classes_stay_small():
    class_lines = {
        f"{class_unit.module} {class_unit.name.removeprefix('class ')}": class_unit.line_count
        for class_unit in measure_code_quality.list_classes()
    }
    _check_limit(class_lines, MAX_CLASS_LINES, OVERSIZED_CLASSES, "OVERSIZED_CLASSES", "Split the class (a collaborator per job)")


def test_modules_stay_small():
    _check_limit(measure_code_quality.measure_module_lines(), MAX_MODULE_LINES, OVERSIZED_MODULES, "OVERSIZED_MODULES", "Split the module")


def test_functions_stay_short():
    function_lines = {f"{function.module} {function.name}": function.line_count for function in measure_code_quality.list_functions()}
    _check_limit(function_lines, MAX_FUNCTION_LINES, LONG_FUNCTIONS, "LONG_FUNCTIONS", "Split the function into named steps")


def test_line_type_logic_stays_with_the_line_types():
    scattered_counts = {
        module_name: member_count
        for module_name, member_count in measure_code_quality.count_line_type_members().items()
        if not module_name.startswith(LINE_TYPE_HOMES)
    }
    problems = [
        f"{module_name} names line types {member_count} times: ask the line type catalog (core/episode/script/line_types.py)"
        for module_name, member_count in scattered_counts.items()
        if member_count > SCATTERED_LINE_TYPE_LOGIC.get(module_name, 0)
    ]
    problems += [
        f"{module_name}: {scattered_counts.get(module_name, 0)} now, lower SCATTERED_LINE_TYPE_LOGIC (was {allowed_count})"
        for module_name, allowed_count in SCATTERED_LINE_TYPE_LOGIC.items()
        if scattered_counts.get(module_name, 0) < allowed_count
    ]
    assert not problems, "\n".join(problems)


def _check_limit(sizes: dict[str, int], limit: int, allowed_sizes: dict[str, int], allow_list_name: str, advice: str) -> None:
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
