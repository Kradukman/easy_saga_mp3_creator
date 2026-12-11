"""The comment structure of expert-python-developer § 4: every module and package says its role, every public class
and function has a docstring, every signature has type hints.

Not asked: a docstring for a dunder method (the class's says it), for a framework override (a capital letter in the
name: Qt's `keyPressEvent`, pyqtgraph's `mouseDragEvent`), for a property's setter (its getter's says it), for a
method overriding one of easy_saga's base classes (the base's says it), nor for the convention methods documented
once by the skills (`retranslate`; Qt's item-model `data`, `flags`, `index`, `parent`).
The same rules as easy_documentation_creator's comment report (`targets/easy_saga.toml`). The lists of exceptions
below are empty: keep them so, write the docstring or the hint.
"""

import ast
from dataclasses import dataclass
from pathlib import Path

SOURCE_ROOT = Path(__file__).resolve().parents[1] / "src" / "easy_saga"
CONVENTION_METHODS = ("retranslate", "data", "flags", "index", "parent")
_ACCESSOR_DECORATOR_SUFFIXES = (".setter", ".deleter")
_IMPLICIT_PARAMETERS = ("self", "cls")
_FunctionNode = ast.FunctionDef | ast.AsyncFunctionDef

# Places allowed without a docstring or a type hint: none (never add one).
UNDOCUMENTED = set()
UNTYPED = set()


@dataclass(frozen=True)
class _Module:
    relative_path: str
    tree: ast.Module


def test_every_module_says_its_role():
    undocumented_modules = [
        module.relative_path for module in _read_modules() if ast.get_docstring(module.tree) is None
    ]
    assert not undocumented_modules, f"Write the module docstring (its role): {undocumented_modules}"


def test_every_public_class_and_function_has_a_docstring():
    modules = _read_modules()
    method_names_by_class = _list_method_names_by_class(modules)
    undocumented = []
    for module in modules:
        for class_node in _list_classes(module.tree):
            if not class_node.name.startswith("_") and ast.get_docstring(class_node) is None:
                undocumented.append(f"{module.relative_path} {class_node.name}")
            inherited_names = _list_inherited_method_names(class_node, method_names_by_class)
            for method in _list_functions(class_node):
                if _needs_docstring(method, is_method=True, inherited_names=inherited_names):
                    undocumented.append(f"{module.relative_path} {class_node.name}.{method.name}")
        for function in _list_functions(module.tree):
            if _needs_docstring(function, is_method=False, inherited_names=set()):
                undocumented.append(f"{module.relative_path} {function.name}")
    new_undocumented = sorted(set(undocumented) - UNDOCUMENTED)
    assert not new_undocumented, f"Write a docstring (what it does or gives, in one sentence): {new_undocumented}"


def test_every_signature_has_type_hints():
    untyped = []
    for module in _read_modules():
        for owner_name, function in _list_all_functions(module.tree):
            missing_names = _list_missing_hints(function)
            if missing_names:
                untyped.append(f"{module.relative_path} {owner_name}{function.name}: {', '.join(missing_names)}")
    new_untyped = sorted(set(untyped) - UNTYPED)
    assert not new_untyped, f"Add the type hints: {new_untyped}"


def _read_modules() -> list[_Module]:
    return [
        _Module(module_path.relative_to(SOURCE_ROOT).as_posix(), ast.parse(module_path.read_text(encoding="utf-8")))
        for module_path in sorted(SOURCE_ROOT.rglob("*.py"))
    ]


def _list_classes(tree: ast.Module) -> list[ast.ClassDef]:
    return [statement for statement in tree.body if isinstance(statement, ast.ClassDef)]


def _list_functions(owner: ast.Module | ast.ClassDef) -> list[_FunctionNode]:
    return [statement for statement in owner.body if isinstance(statement, _FunctionNode)]


def _list_all_functions(tree: ast.Module) -> list[tuple[str, _FunctionNode]]:
    """The module's functions and its classes' methods, each with the name of its class ("Class." or "")."""
    functions = [("", function) for function in _list_functions(tree)]
    for class_node in _list_classes(tree):
        functions.extend((f"{class_node.name}.", method) for method in _list_functions(class_node))
    return functions


def _needs_docstring(function: _FunctionNode, is_method: bool, inherited_names: set[str]) -> bool:
    if ast.get_docstring(function) is not None or function.name.startswith("_"):
        return False
    if any(ast.unparse(decorator).endswith(_ACCESSOR_DECORATOR_SUFFIXES) for decorator in function.decorator_list):
        return False
    if not is_method:
        return True
    is_framework_override = any(character.isupper() for character in function.name)
    return (
        not is_framework_override and function.name not in CONVENTION_METHODS and function.name not in inherited_names
    )


def _list_method_names_by_class(modules: list[_Module]) -> dict[str, tuple[list[str], set[str]]]:
    """Each class of easy_saga by its name: its base names and its method names (a name used twice keeps the first)."""
    method_names_by_class: dict[str, tuple[list[str], set[str]]] = {}
    for module in modules:
        for class_node in _list_classes(module.tree):
            base_names = [ast.unparse(base).rpartition(".")[2] for base in class_node.bases]
            method_names = {method.name for method in _list_functions(class_node)}
            method_names_by_class.setdefault(class_node.name, (base_names, method_names))
    return method_names_by_class


def _list_inherited_method_names(
    class_node: ast.ClassDef, method_names_by_class: dict[str, tuple[list[str], set[str]]]
) -> set[str]:
    inherited_names: set[str] = set()
    waiting_bases = [ast.unparse(base).rpartition(".")[2] for base in class_node.bases]
    seen_bases: set[str] = set()
    while waiting_bases:
        base_name = waiting_bases.pop()
        if base_name in seen_bases or base_name not in method_names_by_class:
            continue
        seen_bases.add(base_name)
        base_bases, base_methods = method_names_by_class[base_name]
        inherited_names.update(base_methods)
        waiting_bases.extend(base_bases)
    return inherited_names


def _list_missing_hints(function: _FunctionNode) -> list[str]:
    arguments = function.args
    all_arguments = [*arguments.posonlyargs, *arguments.args, *arguments.kwonlyargs]
    all_arguments.extend(argument for argument in (arguments.vararg, arguments.kwarg) if argument is not None)
    missing_names = [
        argument.arg
        for argument in all_arguments
        if argument.annotation is None and argument.arg not in _IMPLICIT_PARAMETERS
    ]
    if function.returns is None:
        missing_names.append("return")
    return missing_names
