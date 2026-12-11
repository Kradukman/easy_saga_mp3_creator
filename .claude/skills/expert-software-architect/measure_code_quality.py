"""Measure the code quality of src/easy_saga (standard library only): sizes, complexity, duplication, scattered logic.

Run: python .claude/skills/expert-software-architect/measure_code_quality.py
`tests/test_code_quality.py` uses the same measures to enforce the limits of the coding skills.
"""

import ast
import collections
import re
import statistics
import sys
from dataclasses import dataclass
from pathlib import Path

REPOSITORY_ROOT = Path(__file__).resolve().parents[3]
SOURCE_ROOT = REPOSITORY_ROOT / "src" / "easy_saga"
_BRANCH_NODES = (ast.If, ast.For, ast.While, ast.Try, ast.ExceptHandler, ast.BoolOp, ast.IfExp, ast.comprehension, ast.With, ast.Match)
_LINE_TYPE_MEMBER = re.compile(r"\bScriptElementType\.[A-Z_]+\b")
_REPEATED_BLOCK_LINES = 6


@dataclass(frozen=True)
class CodeUnit:
    """A function or a class: where it is and how big it is."""

    module: str  # path under src/easy_saga
    name: str
    line_number: int
    line_count: int
    complexity: int  # 1 + branches (functions only)


def list_modules() -> list[Path]:
    return sorted(SOURCE_ROOT.rglob("*.py"))


def get_module_name(module_path: Path) -> str:
    return module_path.relative_to(SOURCE_ROOT).as_posix()


def measure_module_lines() -> dict[str, int]:
    return {get_module_name(path): len(path.read_text(encoding="utf-8").splitlines()) for path in list_modules()}


def list_functions() -> list[CodeUnit]:
    return [unit for unit in _list_units() if not unit.name.startswith("class ")]


def list_classes() -> list[CodeUnit]:
    return [unit for unit in _list_units() if unit.name.startswith("class ")]


def count_line_type_members() -> dict[str, int]:
    """Module -> number of `ScriptElementType.<member>` it names (logic that depends on the line type)."""
    counts = {}
    for path in list_modules():
        member_count = len(_LINE_TYPE_MEMBER.findall(path.read_text(encoding="utf-8")))
        if member_count:
            counts[get_module_name(path)] = member_count
    return counts


def find_repeated_blocks() -> list[list[str]]:
    """Places of identical blocks of 6 meaningful lines (copy-paste), one list per block."""
    places_by_block = collections.defaultdict(set)
    for path in list_modules():
        meaningful_lines = [
            (line_number, line.strip())
            for line_number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), start=1)
            if line.strip() and not line.strip().startswith(("#", '"""', "import ", "from ", ")", "]"))
        ]
        for start in range(len(meaningful_lines) - _REPEATED_BLOCK_LINES + 1):
            block = tuple(line for _number, line in meaningful_lines[start : start + _REPEATED_BLOCK_LINES])
            if sum(len(line) for line in block) >= 200:
                places_by_block[block].add(f"{get_module_name(path)}:{meaningful_lines[start][0]}")
    return [sorted(places) for places in places_by_block.values() if len(places) > 1]


def find_identical_functions() -> list[list[str]]:
    """Functions with the same body (docstring aside), one list per body."""
    places_by_body = collections.defaultdict(list)
    for path in list_modules():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, ast.FunctionDef):
                body = node.body[1:] if ast.get_docstring(node) else node.body
                body_dump = ast.dump(ast.Module(body=body, type_ignores=[]))
                if len(body_dump) > 300:
                    places_by_body[body_dump].append(f"{get_module_name(path)}:{node.lineno} {node.name}")
    return [places for places in places_by_body.values() if len(places) > 1]


def find_private_uses_from_outside() -> list[str]:
    """Uses of another object's private member (`other._name`): a class whose inside leaks."""
    private_uses = []
    for path in list_modules():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            is_private = isinstance(node, ast.Attribute) and node.attr.startswith("_") and not node.attr.startswith("__")
            if is_private and not (isinstance(node.value, ast.Name) and node.value.id in ("self", "cls")):
                private_uses.append(f"{get_module_name(path)}:{node.lineno} .{node.attr}")
    return private_uses


def _list_units() -> list[CodeUnit]:
    units = []
    for path in list_modules():
        for node in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
                complexity = 1 + sum(isinstance(sub_node, _BRANCH_NODES) for sub_node in ast.walk(node))
                units.append(CodeUnit(get_module_name(path), node.name, node.lineno, node.end_lineno - node.lineno + 1, complexity))
            elif isinstance(node, ast.ClassDef):
                code_line_count = node.end_lineno - node.lineno + 1 - _count_docstring_lines(node)
                units.append(CodeUnit(get_module_name(path), f"class {node.name}", node.lineno, code_line_count, 0))
    return units


def _count_docstring_lines(class_node: ast.ClassDef) -> int:
    """The lines of the docstrings in a class (its own and its methods'): a class's size is its code, so documenting
    it never pushes it over the limit."""
    docstring_line_count = 0
    for node in ast.walk(class_node):
        if not isinstance(node, (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)) or not node.body:
            continue
        first_statement = node.body[0]
        if isinstance(first_statement, ast.Expr) and isinstance(first_statement.value, ast.Constant):
            if isinstance(first_statement.value.value, str):
                docstring_line_count += first_statement.end_lineno - first_statement.lineno + 1
    return docstring_line_count


def _print_report() -> None:
    functions = list_functions()
    function_lengths = [function.line_count for function in functions]
    print(f"Functions: {len(functions)}, median {statistics.median(function_lengths)} lines, "
          f"{sum(length > 30 for length in function_lengths)} over 30, {sum(length > 50 for length in function_lengths)} over 50")
    print("Most complex:", ", ".join(f"{f.module}:{f.line_number} {f.name} ({f.complexity})" for f in sorted(functions, key=lambda f: -f.complexity)[:5]))
    print("Biggest classes:", ", ".join(f"{c.module} {c.name[6:]} ({c.line_count})" for c in sorted(list_classes(), key=lambda c: -c.line_count)[:6]))
    print("Biggest modules:", ", ".join(f"{name} ({lines})" for name, lines in sorted(measure_module_lines().items(), key=lambda item: -item[1])[:6]))
    print("Line type logic per module:", dict(sorted(count_line_type_members().items(), key=lambda item: -item[1])))
    print("Repeated blocks:", find_repeated_blocks())
    print("Identical functions:", find_identical_functions())
    print("Private members used from outside:", find_private_uses_from_outside())


if __name__ == "__main__":
    sys.exit(_print_report())
