"""How the numbers written in the code are counted, for `test_no_new_hard_coded_number`."""

import ast
from pathlib import Path

# Numbers that are not values to tune: nothing, one, a pair, the next one, a half, a whole in percent.
_PLAIN_NUMBERS = {0, 1, 2, 0.5, 100}


def list_named_numbers(module_tree: ast.Module) -> set[str]:
    """The constants of the module that hold a number, or a row of numbers."""
    names = set()
    for node in module_tree.body:
        if isinstance(node, ast.Assign | ast.AnnAssign) and node.value is not None:
            target = node.targets[0] if isinstance(node, ast.Assign) else node.target
            if isinstance(target, ast.Name) and target.id.lstrip("_").isupper() and _is_number(node.value):
                names.add(target.id)
    return names


def count_inline_numbers(module_tree: ast.Module) -> int:
    """The numbers written elsewhere than in a constant of the module."""
    constants = {
        id(inner)
        for node in module_tree.body
        if isinstance(node, ast.Assign | ast.AnnAssign)
        for inner in ast.walk(node)
    }
    return sum(
        isinstance(node, ast.Constant) and id(node) not in constants and _is_number(node) and not _is_plain(node)
        for node in ast.walk(module_tree)
    )


def read_module(module_path: Path) -> ast.Module:
    return ast.parse(module_path.read_text(encoding="utf-8"))


def _is_number(node: ast.expr) -> bool:
    if isinstance(node, ast.Constant):
        return type(node.value) in (int, float)
    if isinstance(node, ast.UnaryOp):
        return _is_number(node.operand)
    if isinstance(node, ast.BinOp):
        return _is_number(node.left) and _is_number(node.right)
    if isinstance(node, ast.List | ast.Tuple):
        return bool(node.elts) and all(_is_number(element) for element in node.elts)
    return False


def _is_plain(node: ast.Constant) -> bool:
    return node.value in _PLAIN_NUMBERS
