"""The names screen readers say, given one way (EN 301 549 11.5; rules: the expert-accessibility skill).

A control is named by its own text, by the label it is the buddy of (a form row), or by `setAccessibleName`:
- `link_form_labels`: every row label of a form says its field (Qt reads a label to the field that is its buddy);
- `name_icon_button`: a button showing only an icon says the same words as its tooltip.
`tests/test_accessible_names.py` finds any control left without a name.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QAbstractButton, QFormLayout, QLabel, QWidget


def link_form_labels(form_layout: QFormLayout) -> None:
    """Each row's label becomes its field's buddy: said when the field gets the focus. Call it once the rows are in.

    A field made of several controls (a list and its buttons) gives the label to its first control.
    """
    for row in range(form_layout.rowCount()):
        label_item = form_layout.itemAt(row, QFormLayout.ItemRole.LabelRole)
        field_item = form_layout.itemAt(row, QFormLayout.ItemRole.FieldRole)
        if label_item is None or field_item is None or field_item.widget() is None:
            continue
        if isinstance(label_item.widget(), QLabel):
            label_item.widget().setBuddy(_find_first_control(field_item.widget()))


def _find_first_control(field: QWidget) -> QWidget:
    """The field itself when the keyboard reaches it, else the first control inside it that it reaches."""
    if field.focusPolicy() & Qt.FocusPolicy.TabFocus:
        return field
    controls = (child for child in field.findChildren(QWidget) if child.focusPolicy() & Qt.FocusPolicy.TabFocus)
    return next(controls, field)


def name_icon_button(button: QAbstractButton, text: str) -> None:
    """The tooltip of a button without text, and its name for screen readers: the same words."""
    button.setToolTip(text)
    button.setAccessibleName(text)
