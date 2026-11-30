"""How every table behaves, whatever builds its rows: copy of the current cell, columns fitted and capped."""

from PySide6.QtGui import QKeySequence, QStandardItem, QStandardItemModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QTableView

from easy_saga.ui.common.tables.table_behavior import attach_table_behavior


def _build_table(qtbot, rows, **options):
    model = QStandardItemModel()
    for row in rows:
        model.appendRow([QStandardItem(text) for text in row])
    view = QTableView()
    view.setModel(model)
    qtbot.addWidget(view)
    view.show()
    return view, attach_table_behavior(view, **options)


def test_ctrl_c_copies_the_current_cell(qtbot):
    view, _behavior = _build_table(qtbot, [("NELI", "Par ici !"), ("JOE", "Attends-moi.")])
    view.setCurrentIndex(view.model().index(1, 1))
    QTest.keySequence(view, QKeySequence(QKeySequence.StandardKey.Copy))
    assert QApplication.clipboard().text() == "Attends-moi."


def test_columns_fit_their_content_within_their_cap_and_a_dragged_width_is_kept(qtbot):
    long_text = "a very long line of dialog " * 10
    view, behavior = _build_table(qtbot, [("NELI", long_text, "end")], width_caps={1: 120})
    assert view.alternatingRowColors() and view.isSortingEnabled()
    behavior.fit_columns()
    header = view.horizontalHeader()
    assert header.sectionSize(1) == 120

    header.resizeSection(0, 300)  # the user drags it
    behavior.fit_columns()
    assert header.sectionSize(0) == 300
