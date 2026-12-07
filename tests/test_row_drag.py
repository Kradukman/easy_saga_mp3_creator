"""Rows dragged out of a shared table and dropped into one at a place (`DataTable.enable_row_drag` / `_drop`)."""

from PySide6.QtCore import QMimeData, QPoint, Qt

from easy_saga.ui.common.tables.data_table import DataTable
from easy_saga.ui.common.tables.table_column import TableColumn

FRUITS_MIME_TYPE = "application/x-test-fruits"


def _build_table(qtbot, rows, is_sortable=True) -> DataTable:
    table = DataTable([TableColumn(title=lambda: "Fruit", text=str)], row_key=str, is_sortable=is_sortable)
    qtbot.addWidget(table)
    table.resize(300, 300)
    table.show()
    table.set_rows(rows)
    return table


def _row_center(table: DataTable, row: int) -> QPoint:
    return table.view.visualRect(table.view.model().index(row, 0)).center()


def test_a_dragged_row_carries_its_data(qtbot):
    table = _build_table(qtbot, ["apple", "pear"])
    drag = table.enable_row_drag(FRUITS_MIME_TYPE, lambda rows: ",".join(rows).encode())

    mime_data = drag.build_mime_data(["pear"])

    assert bytes(mime_data.data(FRUITS_MIME_TYPE)) == b"pear"


def test_a_drop_gives_the_place_between_the_rows(qtbot):
    table = _build_table(qtbot, ["apple", "pear", "plum"], is_sortable=False)
    drops = []
    target = table.enable_row_drop((FRUITS_MIME_TYPE,), lambda data, position: drops.append(position))
    mime_data = QMimeData()
    mime_data.setData(FRUITS_MIME_TYPE, b"kiwi")
    pear_rect = table.view.visualRect(table.view.model().index(1, 0))

    target.drop(mime_data, pear_rect.center() - QPoint(0, 2))  # upper half of pear: before it
    target.drop(mime_data, pear_rect.center() + QPoint(0, 2))  # lower half: after it
    target.drop(mime_data, QPoint(5, table.view.viewport().height() - 2))  # below the rows: at the end

    assert drops == [1, 2, 3]


def test_a_type_not_accepted_is_refused(qtbot):
    table = _build_table(qtbot, ["apple"])
    drops = []
    target = table.enable_row_drop((FRUITS_MIME_TYPE,), lambda data, position: drops.append(position))
    other_data = QMimeData()
    other_data.setText("apple")

    assert not target.drop(other_data, _row_center(table, 0))
    assert drops == []


def test_the_line_shows_where_the_rows_will_land(qtbot):
    table = _build_table(qtbot, ["apple", "pear"], is_sortable=False)
    target = table.enable_row_drop((FRUITS_MIME_TYPE,), lambda data, position: None)

    target._show_indicator(1)

    assert target.indicator.isVisible()
    assert target.indicator.y() <= table.view.visualRect(table.view.model().index(1, 0)).top()


def test_a_table_the_user_orders_does_not_sort_on_a_header_click(qtbot):
    table = _build_table(qtbot, ["pear", "apple"], is_sortable=False)

    table.view.horizontalHeader().sectionClicked.emit(0)

    assert [row[0] for row in table.list_shown_rows()] == ["pear", "apple"]
    assert not table.view.isSortingEnabled()


def test_alt_up_and_down_move_the_current_row_through_the_same_drop(qtbot):
    table = _build_table(qtbot, ["apple", "pear", "plum"], is_sortable=False)
    table.enable_row_drag(FRUITS_MIME_TYPE, lambda rows: ",".join(rows).encode())
    drops = []
    table.enable_row_drop(
        (FRUITS_MIME_TYPE,), lambda data, position: drops.append((bytes(data.data(FRUITS_MIME_TYPE)), position))
    )
    table.view.setCurrentIndex(table.view.model().index(1, 0))  # pear

    qtbot.keyClick(table.view, Qt.Key.Key_Down, Qt.KeyboardModifier.AltModifier)
    qtbot.keyClick(table.view, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)
    table.view.setCurrentIndex(table.view.model().index(0, 0))
    qtbot.keyClick(table.view, Qt.Key.Key_Up, Qt.KeyboardModifier.AltModifier)  # already first: nothing

    # Pear after plum; the current row follows it (row 3 here: the test's drop moves nothing, so plum is there).
    assert drops == [(b"pear", 3), (b"plum", 1)]


def test_a_table_dropping_only_other_rows_has_no_keyboard_move(qtbot):
    table = _build_table(qtbot, ["apple", "pear"], is_sortable=False)
    table.enable_row_drop((FRUITS_MIME_TYPE,), lambda data, position: None)

    assert getattr(table, "row_keyboard_move", None) is None
