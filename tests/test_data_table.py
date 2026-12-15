"""The table of the app: resizable columns, kept choice, re-assign by a click or a right-click, text in place."""

from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QAbstractItemView, QHeaderView, QPlainTextEdit

from easy_saga.ui.common.tables.data_table import DataTable, DataTree
from easy_saga.ui.common.tables.table_column import SEPARATOR, Choice, ColumnChoices, TableColumn


@dataclass(frozen=True)
class Fruit:
    name: str
    color: str
    weight: float


FRUITS = [Fruit("pear", "green", 180.0), Fruit("apple", "red", 95.5), Fruit("banana", "yellow", 120.0)]


def _build(qtbot, chosen=None, renamed=None):
    def choose_color(fruit, color):
        chosen.append((fruit.name, color))

    color_choices = ColumnChoices(
        title=lambda: "Color",
        list_choices=lambda fruit: (
            [Choice(color, color, is_current=color == fruit.color) for color in ("green", "red")]
            + [SEPARATOR, Choice("yellow", "yellow", is_current=fruit.color == "yellow", is_enabled=False)]
        ),
        choose=choose_color,
    )
    columns = [
        TableColumn(
            lambda: "Name",
            lambda fruit: fruit.name,
            edit_text=(lambda fruit, text: renamed.append((fruit.name, text))) if renamed is not None else None,
        ),
        TableColumn(lambda: "Color", lambda fruit: fruit.color, choices=color_choices if chosen is not None else None),
        TableColumn(lambda: "Weight", lambda fruit: f"{fruit.weight:g} g", sort_value=lambda fruit: fruit.weight),
    ]
    table = DataTable(columns, lambda fruit: fruit.name)
    qtbot.addWidget(table)
    table.resize(500, 300)
    table.show()
    table.set_rows(FRUITS)
    return table


def test_rows_in_their_order_then_sorted_by_a_header_click_with_numbers_as_numbers(qtbot):
    table = _build(qtbot)
    assert [row[0] for row in table.list_shown_rows()] == ["pear", "apple", "banana"]
    table.view.sortByColumn(2, Qt.SortOrder.AscendingOrder)
    assert [row[2] for row in table.list_shown_rows()] == ["95.5 g", "120 g", "180 g"]


def test_every_column_can_be_resized_and_keeps_the_width_the_user_gave(qtbot):
    table = _build(qtbot)
    header = table.view.horizontalHeader()
    assert all(header.sectionResizeMode(column) == QHeaderView.ResizeMode.Interactive for column in range(3))
    header.resizeSection(0, 222)  # as the user drags it
    table.set_rows(FRUITS[:2])
    qtbot.wait(10)  # the columns are fitted on the next pass
    assert header.sectionSize(0) == 222


def test_the_chosen_row_stays_chosen_and_filters_keep_it_when_shown(qtbot):
    table = _build(qtbot)
    chosen_rows = []
    table.row_chosen.connect(chosen_rows.append)
    table.choose_row_by_key("apple")
    table.set_rows(list(FRUITS))
    assert table.chosen_row.name == "apple" and len(chosen_rows) == 1  # not chosen again
    table.set_search_text("ELL")  # yellow
    assert [row[0] for row in table.list_shown_rows()] == ["banana"] and table.chosen_row is None
    table.set_search_text("")
    table.set_row_filter(lambda fruit: fruit.weight > 100)
    assert table.count_shown() == 2


def test_a_click_on_a_choice_cell_and_the_right_click_menu_give_the_same_list(qtbot):
    chosen = []
    table = _build(qtbot, chosen=chosen)
    color_choices = table.columns[1].choices
    choice_menu = table.build_choice_menu(color_choices, FRUITS[0])
    assert [(action.text(), action.isChecked(), action.isEnabled()) for action in choice_menu.actions()] == [
        ("green", True, True),
        ("red", False, True),
        ("", False, True),
        ("yellow", False, False),
    ]
    row_menu = table.build_row_menu(FRUITS[0])
    color_submenu = row_menu.actions()[0].menu()
    assert row_menu.actions()[0].text() == "Color"
    assert [action.text() for action in color_submenu.actions()] == [action.text() for action in choice_menu.actions()]
    color_submenu.actions()[1].trigger()
    assert chosen == [("pear", "red")]

    table.view.clicked.emit(table.proxy_model.index(1, 1))  # a click on apple's Color cell
    assert table.choice_menu.title() == "Color"


def test_the_owners_actions_follow_the_lists_and_double_click_activates(qtbot):
    table = _build(qtbot, chosen=[])
    table.add_row_actions = lambda menu, fruit: menu.addAction(f"Eat the {fruit.name}")
    assert [action.text() for action in table.build_row_menu(FRUITS[1]).actions()][-1] == "Eat the apple"
    activated = []
    table.row_activated.connect(activated.append)
    cell_center = table.view.visualRect(table.proxy_model.index(1, 2)).center()

    QTest.mouseClick(table.view.viewport(), Qt.MouseButton.LeftButton, pos=cell_center)  # a double-click's first
    QTest.mouseDClick(table.view.viewport(), Qt.MouseButton.LeftButton, pos=cell_center)

    assert [fruit.name for fruit in activated] == ["apple"]  # once, not twice


def test_text_typed_in_place_goes_to_its_column(qtbot):
    renamed = []
    table = _build(qtbot, renamed=renamed)
    table.model.item(0, 0).setText("nashi")
    assert renamed == [("pear", "nashi")]


def test_a_tree_keeps_a_parent_whose_child_matches_the_search(qtbot):
    columns = [TableColumn(lambda: "Name", lambda node: node[0])]
    tree = DataTree(columns, lambda node: node[0], lambda node: [(child, []) for child in node[1]])
    qtbot.addWidget(tree)
    tree.set_rows([("fruits", ["pear", "apple"]), ("vegetables", ["leek"])])
    tree.set_search_text("lee")
    assert tree.list_shown_rows() == [["vegetables"], ["leek"]]


def _build_multi_select(qtbot, chosen):
    color_choices = ColumnChoices(
        title=lambda: "Color",
        list_choices=lambda fruit: [Choice(color, color) for color in ("green", "red")],
        choose_rows=lambda fruits, color: chosen.append(([fruit.name for fruit in fruits], color)),
    )
    columns = [
        TableColumn(lambda: "Name", lambda fruit: fruit.name),
        TableColumn(lambda: "Color", lambda fruit: fruit.color, choices=color_choices),
    ]
    table = DataTable(columns, lambda fruit: fruit.name, is_multi_select=True)
    qtbot.addWidget(table)
    table.show()
    table.set_rows(FRUITS)
    return table


def _select_rows(table, *row_numbers):
    selection_model = table.view.selectionModel()
    selection_model.clearSelection()
    for row_number in row_numbers:
        selection_model.select(
            table.proxy_model.index(row_number, 0),
            selection_model.SelectionFlag.Select | selection_model.SelectionFlag.Rows,
        )


def test_a_pick_on_a_selected_row_changes_every_selected_row_else_only_the_clicked_one(qtbot):
    chosen = []
    table = _build_multi_select(qtbot, chosen)
    _select_rows(table, 0, 2)  # pear, banana
    pear, apple, _banana = FRUITS

    _pick(table, pear, "red")
    _pick(table, apple, "green")  # outside the selection: it alone

    assert chosen == [(["pear", "banana"], "red"), (["apple"], "green")]


def test_a_right_click_outside_the_selection_selects_that_row(qtbot):
    table = _build_multi_select(qtbot, [])
    _select_rows(table, 0, 2)
    apple_rect = table.view.visualRect(table.proxy_model.index(1, 0))
    table.behavior._show_row_menu(apple_rect.center())
    assert [fruit.name for fruit in table.behavior.list_selected_rows()] == ["apple"]


def _pick(table, fruit, color):
    color_menu = table.build_choice_menu(table.columns[1].choices, fruit)
    next(action for action in color_menu.actions() if action.text() == color).trigger()


def _build_note_table(qtbot) -> DataTable:
    """A table with a long-text column."""
    columns = [
        TableColumn(lambda: "Name", lambda fruit: fruit.name),
        TableColumn(lambda: "Note", lambda fruit: f"The {fruit.name} is {fruit.color} " * 6, is_wrappable=True),
    ]
    table = DataTable(columns, lambda fruit: fruit.name)
    qtbot.addWidget(table)
    table.resize(400, 300)
    table.show()
    table.set_rows(FRUITS)
    return table


def _find_wrap_action(menu):
    return next((action for action in menu.actions() if action.text() == "Wrap long texts"), None)


def test_long_texts_are_wrapped_in_every_table_from_any_of_them(qtbot):
    first, second = _build_note_table(qtbot), _build_note_table(qtbot)
    one_line_height = first.view.rowHeight(0)
    assert not first.view.wordWrap()

    _find_wrap_action(first.build_row_menu(FRUITS[0])).trigger()

    assert first.view.wordWrap() and second.view.wordWrap()
    assert first.view.rowHeight(0) > one_line_height  # the whole note shows
    assert _find_wrap_action(second.behavior.build_header_menu()).isChecked()
    _find_wrap_action(second.behavior.build_header_menu()).trigger()
    assert not first.view.wordWrap()
    assert first.view.rowHeight(0) == one_line_height


def test_a_table_without_long_texts_offers_no_wrapping(qtbot):
    table = _build(qtbot, chosen=[])

    assert _find_wrap_action(table.build_row_menu(FRUITS[0])) is None


def _build_always_wrapped_table(qtbot, typed_notes) -> DataTable:
    """A table whose long notes are always wrapped and typed over several lines."""
    columns = [
        TableColumn(lambda: "Name", lambda fruit: fruit.name),
        TableColumn(
            lambda: "Note",
            lambda fruit: f"The {fruit.name} is {fruit.color} " * 6,
            edit_text=lambda fruit, text: typed_notes.append((fruit.name, text)),
            is_multiline=True,
        ),
    ]
    table = DataTable(columns, lambda fruit: fruit.name, is_always_wrapped=True)
    qtbot.addWidget(table)
    table.resize(400, 300)
    table.show()
    table.set_rows(FRUITS)
    table.fit_columns()
    return table


def test_an_always_wrapped_table_wraps_without_the_choice(qtbot):
    table = _build_always_wrapped_table(qtbot, [])

    assert table.view.wordWrap()
    table.resize(250, 300)  # the note needs 3 lines or more: taller than a table's usual row, whatever the font
    line_height = table.view.fontMetrics().height()
    qtbot.waitUntil(lambda: table.view.rowHeight(0) >= 3 * line_height)
    assert _find_wrap_action(table.build_row_menu(FRUITS[0])) is None


def test_a_multiline_cell_is_typed_with_its_line_breaks(qtbot):
    typed_notes = []
    table = _build_always_wrapped_table(qtbot, typed_notes)
    note_index = table.proxy_model.index(0, 1)
    table.view.setCurrentIndex(note_index)
    table.view.edit(note_index)
    editor = table.view.indexWidget(note_index) or table.view.focusWidget()

    assert isinstance(editor, QPlainTextEdit)
    assert editor.accessibleName() == "Note"
    editor.setPlainText("First line\nSecond line")
    QTest.keyClick(editor, Qt.Key.Key_Return, Qt.KeyboardModifier.ControlModifier)

    assert typed_notes == [("pear", "First line\nSecond line")]


def test_f2_on_a_cell_not_typed_in_edits_the_first_cell_of_its_row_that_is(qtbot):
    table = _build(qtbot, renamed=[])
    table.view.setCurrentIndex(table.proxy_model.index(1, 2))  # apple's weight: not typed in

    QTest.keyClick(table, Qt.Key.Key_F2)

    assert table.view.state() == QAbstractItemView.State.EditingState
    assert (table.view.currentIndex().row(), table.view.currentIndex().column()) == (1, 0)  # apple's name
