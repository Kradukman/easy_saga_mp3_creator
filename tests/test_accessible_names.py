"""Every control a keyboard can reach has a name a screen reader says (EN 301 549 11.5, WCAG 4.1.2; see the
expert-accessibility skill): its text, its form label, or its accessible name.

The whole app is walked: the main window with two episodes (every feature's tabs built), the Settings dialog and the
Sound library window (children of the main window). Hidden pages count too: each one is shown some day.
"""

from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtGui import QAccessible
from PySide6.QtWidgets import (
    QAbstractScrollArea,
    QAbstractSpinBox,
    QComboBox,
    QKeySequenceEdit,
    QScrollArea,
    QTabWidget,
    QWidget,
)

from main_window_fixtures import _build_window, _import_two_episodes

_KEYBOARD_FOCUS = Qt.FocusPolicy.TabFocus.value


def _describe(widget: QWidget) -> str:
    """Where a control is, to find it in the code: its class, object name and its first named ancestors."""
    path = []
    parent = widget.parentWidget()
    while parent is not None and len(path) < 3:
        name = getattr(parent, "area_key", "") or type(parent).__name__
        if not name.startswith("Q"):
            path.append(name)
        parent = parent.parentWidget()
    tooltip = f" tooltip={widget.toolTip()!r}" if widget.toolTip() else ""
    return f"{type(widget).__name__}{tooltip} in {' < '.join(path) or type(widget.window()).__name__}"


def _is_part_of_a_field(widget: QWidget) -> bool:
    parent = widget.parentWidget()
    while parent is not None:
        if isinstance(parent, (QComboBox, QAbstractSpinBox, QKeySequenceEdit)):
            return True
        parent = parent.parentWidget()
    return False


def _has_name(interface) -> bool:
    """Its own name, or a label it is labelled by (a form row's label: screen readers say it)."""
    return bool(interface.text(QAccessible.Text.Name).strip() or interface.relations(QAccessible.Relation.Labelled))


def _list_unnamed_controls(root: QWidget) -> list[str]:
    unnamed = []
    for widget in root.findChildren(QWidget):
        if widget.isHidden() or not widget.focusPolicy().value & _KEYBOARD_FOCUS:
            continue
        if isinstance(widget.parentWidget(), QAbstractScrollArea) and widget is widget.parentWidget().viewport():
            continue  # the viewport is part of its view, which carries the name
        if type(widget) in (QScrollArea, QTabWidget):
            continue  # containers: their content and their tab bar are the controls
        if _is_part_of_a_field(widget):
            continue  # a combo box's list, a spin box's or shortcut field's text: said with that field
        interface = QAccessible.queryAccessibleInterface(widget)
        if interface is not None and not _has_name(interface):
            unnamed.append(_describe(widget))
    return sorted(set(unnamed))


def test_every_control_of_the_app_has_a_name(qtbot, tmp_path: Path):
    window = _build_window(qtbot)
    _import_two_episodes(qtbot, window, tmp_path)

    unnamed = _list_unnamed_controls(window)

    assert not unnamed, f"{len(unnamed)} controls without a name:\n" + "\n".join(unnamed)
