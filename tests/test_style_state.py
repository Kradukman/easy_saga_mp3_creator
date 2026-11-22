"""Style states: a widget's look follows a property the stylesheet reads."""

from PySide6.QtWidgets import QLabel

from easy_saga.ui.common.theme.style_state import set_style_state


def test_a_style_state_changes_the_widget_property(qtbot):
    label = QLabel()
    qtbot.addWidget(label)

    set_style_state(label, "dropTarget", True)
    assert label.property("dropTarget") is True
    set_style_state(label, "dropTarget", False)
    assert label.property("dropTarget") is False
