"""Every search of the app: Esc empties it, case and accents never hide a match."""

from PySide6.QtCore import Qt
from PySide6.QtGui import QStandardItem, QStandardItemModel
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QListWidget

from easy_saga.ui.common.search_field import SearchField, SearchProxyModel, filter_list_items, is_found


def test_a_search_ignores_case_and_accents():
    assert is_found("elise", "Élise Martin") and is_found("COEUR", "mon cœur") and is_found("", "anything")
    assert not is_found("luc", "Leia")


def test_escape_empties_the_search(qtbot):
    search_field = SearchField()
    qtbot.addWidget(search_field)
    search_field.setText("leia")
    QTest.keyClick(search_field, Qt.Key.Key_Escape)
    assert search_field.text() == ""


def test_a_list_and_a_model_are_filtered_the_same_way(qtbot):
    names = ["Élise", "Luc", "Leia"]
    name_list = QListWidget()
    qtbot.addWidget(name_list)
    name_list.addItems(names)
    filter_list_items(name_list, "eli")
    assert [name_list.item(row).isHidden() for row in range(3)] == [False, True, True]

    source_model = QStandardItemModel()
    for name in names:
        source_model.appendRow(QStandardItem(name))
    proxy_model = SearchProxyModel(name_list)
    proxy_model.setSourceModel(source_model)
    proxy_model.set_search_text("eli")
    assert proxy_model.rowCount() == 1
