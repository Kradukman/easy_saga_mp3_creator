"""The wrapping layout of rows of controls: items on new lines when narrow, never a minimum width of the whole row."""

from PySide6.QtWidgets import QPushButton, QWidget

from easy_saga.ui.common.flow_layout import FlowLayout

_BUTTON_COUNT = 6


def _build_row(qtbot) -> tuple[QWidget, list[QPushButton]]:
    row = QWidget()
    qtbot.addWidget(row)
    layout = FlowLayout(row, horizontal_spacing=4, vertical_spacing=4)
    layout.setContentsMargins(0, 0, 0, 0)
    buttons = [QPushButton(f"Button {index}") for index in range(_BUTTON_COUNT)]
    for button in buttons:
        button.setFixedSize(100, 30)
        layout.addWidget(button)
    return row, buttons


def test_items_stay_on_one_line_when_there_is_room(qtbot):
    row, buttons = _build_row(qtbot)
    row.resize(1000, row.layout().heightForWidth(1000))
    row.show()

    assert {button.y() for button in buttons} == {0}
    assert row.layout().heightForWidth(1000) == 30


def test_items_wrap_to_new_lines_when_narrow(qtbot):
    row, buttons = _build_row(qtbot)
    row.resize(210, row.layout().heightForWidth(210))  # two buttons per line
    row.show()

    assert [button.y() for button in buttons] == [0, 0, 34, 34, 68, 68]
    assert row.layout().heightForWidth(210) == 98


def test_the_minimum_width_is_the_widest_item(qtbot):
    row, _buttons = _build_row(qtbot)

    assert row.layout().minimumSize().width() == 100
    assert row.minimumSizeHint().width() == 100


def test_insert_widget_puts_it_first(qtbot):
    row, buttons = _build_row(qtbot)
    first_button = QPushButton("First")
    row.layout().insertWidget(0, first_button)

    assert row.layout().itemAt(0).widget() is first_button
    assert row.layout().count() == _BUTTON_COUNT + 1
