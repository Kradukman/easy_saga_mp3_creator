"""The right-click menu from the keyboard (Shift+F10, Menu key): at the current row of a list, in the middle of a
button, with the control's own right-click code."""

from PySide6.QtCore import QPoint, Qt
from PySide6.QtWidgets import QListWidget, QPushButton

from easy_saga.ui.common.keyboard_context_menu import install_keyboard_context_menu, open_focused_context_menu


def test_a_list_opens_its_menu_at_its_current_row(qtbot):
    fruit_list = QListWidget()
    qtbot.addWidget(fruit_list)
    fruit_list.addItems(["apple", "pear", "plum"])
    fruit_list.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    asked_positions: list[QPoint] = []
    fruit_list.customContextMenuRequested.connect(asked_positions.append)
    fruit_list.show()
    qtbot.waitExposed(fruit_list)
    fruit_list.setCurrentRow(2)
    fruit_list.setFocus()
    qtbot.waitUntil(fruit_list.hasFocus)

    open_focused_context_menu()

    assert fruit_list.itemAt(asked_positions[0]).text() == "plum"


def test_shift_f10_opens_the_menu_of_the_focused_button(qtbot):
    button = QPushButton("Go")
    qtbot.addWidget(button)
    install_keyboard_context_menu(button)
    button.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
    asked_positions: list[QPoint] = []
    button.customContextMenuRequested.connect(asked_positions.append)
    button.show()
    qtbot.waitExposed(button)
    button.setFocus()
    qtbot.waitUntil(button.hasFocus)

    qtbot.keyClick(button, Qt.Key.Key_F10, Qt.KeyboardModifier.ShiftModifier)

    assert asked_positions == [button.rect().center()]
