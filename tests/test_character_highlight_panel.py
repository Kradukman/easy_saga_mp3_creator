"""Tests for the character part of the Script navigator: multi-selection, colors, color squares."""

from PySide6.QtCore import QItemSelectionModel, QPoint, Qt
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog

from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.ui.episode.script.character_highlight_panel import CharacterHighlightPanel

YELLOW, GREEN, BLUE = DEFAULT_SLOT_COLORS[:3]


def _build_panel(qtbot) -> CharacterHighlightPanel:
    panel = CharacterHighlightPanel()
    qtbot.addWidget(panel)
    panel.resize(200, 300)
    panel.set_characters(("Joe", "Lala", "Mike"))
    return panel


def _add_to_selection(panel: CharacterHighlightPanel, row: int) -> None:
    """What a Cmd-click (Ctrl-click) does on the row."""
    panel.character_list.selectionModel().select(
        panel.character_list.model().index(row, 0), QItemSelectionModel.SelectionFlag.Select
    )


def test_a_click_highlights_one_character_with_the_first_color(qtbot):
    panel = _build_panel(qtbot)

    with qtbot.waitSignal(panel.highlight_changed) as highlight_signal:
        qtbot.mouseClick(
            panel.character_list.viewport(),
            Qt.MouseButton.LeftButton,
            pos=panel.character_list.visualItemRect(panel.character_list.item(1)).center(),
        )

    assert highlight_signal.args == [{"Lala": YELLOW}]


def test_characters_added_to_the_selection_take_the_next_colors_in_selection_order(qtbot):
    panel = _build_panel(qtbot)

    _add_to_selection(panel, 2)
    _add_to_selection(panel, 0)

    assert panel.get_highlight_colors() == {"Mike": YELLOW, "Joe": GREEN}
    panel.character_list.selectionModel().select(
        panel.character_list.model().index(2, 0), QItemSelectionModel.SelectionFlag.Deselect
    )
    assert panel.get_highlight_colors() == {"Joe": GREEN}  # a selected character keeps its color
    _add_to_selection(panel, 1)
    assert panel.get_highlight_colors() == {"Joe": GREEN, "Lala": YELLOW}  # the first free color


def test_an_own_color_is_used_and_its_slot_goes_to_the_next_character(qtbot):
    panel = _build_panel(qtbot)
    panel.set_own_colors({"Joe": YELLOW, "Mike": "#ff0000"})

    for row in (2, 1, 0):
        _add_to_selection(panel, row)

    assert panel.get_highlight_colors() == {"Mike": "#ff0000", "Lala": GREEN, "Joe": YELLOW}


def test_clicking_a_color_square_opens_the_palette_and_a_click_chooses_the_color(qtbot):
    panel = _build_panel(qtbot)
    _add_to_selection(panel, 0)
    joe_rect = panel.character_list.visualItemRect(panel.character_list.item(0))
    qtbot.mouseClick(
        panel.character_list.viewport(),
        Qt.MouseButton.LeftButton,
        pos=QPoint(joe_rect.left() + 6, joe_rect.center().y()),
    )
    assert panel.color_menu.isVisible()  # the palette, at the click

    with qtbot.waitSignal(panel.character_color_chosen) as color_signal:
        panel.color_menu.swatch_buttons["#0070c0"].click()  # one click on a square

    assert color_signal.args == ["Joe", "#0070c0"]
    assert panel.get_highlight_colors() == {"Joe": "#0070c0"}
    assert not panel.color_menu.isVisible()
    assert panel.character_list.item(0).isSelected()  # the click on the square did not change the selection


def test_the_selection_survives_a_new_character_list_and_new_slot_colors(qtbot):
    panel = _build_panel(qtbot)
    _add_to_selection(panel, 1)

    panel.set_characters(("Joe", "Lala", "Mike", "Neli"))
    panel.set_slot_colors(["#aaaaaa"])

    assert panel.get_highlight_colors() == {"Lala": "#aaaaaa"}
    panel.set_characters(("Joe",))
    assert panel.get_highlight_colors() == {}


def test_clear_highlight_unselects_everything(qtbot):
    panel = _build_panel(qtbot)
    _add_to_selection(panel, 0)

    panel.clear_highlight_action.trigger()

    assert panel.get_highlight_colors() == {}


def _get_square_color(panel: CharacterHighlightPanel, row: int) -> str:
    square_image = panel.character_list.item(row).icon().pixmap(12, 12).toImage()
    return square_image.pixelColor(6, 6).name(QColor.NameFormat.HexArgb)


def test_an_own_color_square_stays_visible_when_the_character_is_not_selected(qtbot):
    panel = _build_panel(qtbot)

    panel.set_own_colors({"Mike": "#ff0000"})

    assert _get_square_color(panel, 2) == "#ffff0000"
    assert _get_square_color(panel, 0) == "#00000000"  # no own color, not selected: no square


def test_clicking_the_own_color_square_of_an_unselected_character_changes_it_without_selecting(qtbot, monkeypatch):
    panel = _build_panel(qtbot)
    panel.set_own_colors({"Mike": "#ff0000"})
    monkeypatch.setattr(QColorDialog, "getColor", lambda *args: QColor("#00ff00"))
    mike_rect = panel.character_list.visualItemRect(panel.character_list.item(2))

    qtbot.mouseClick(
        panel.character_list.viewport(),
        Qt.MouseButton.LeftButton,
        pos=QPoint(mike_rect.left() + 6, mike_rect.center().y()),
    )
    with qtbot.waitSignal(panel.character_color_chosen) as color_signal:
        panel.color_menu.other_color_action.trigger()  # Other color…: the system dialog

    assert color_signal.args == ["Mike", "#00ff00"]
    assert panel.character_list.selectedItems() == []
    assert _get_square_color(panel, 2) == "#ff00ff00"


def _click_name(qtbot, panel: CharacterHighlightPanel, row: int, modifier=Qt.KeyboardModifier.NoModifier) -> None:
    item_rect = panel.character_list.visualItemRect(panel.character_list.item(row))
    qtbot.mouseClick(panel.character_list.viewport(), Qt.MouseButton.LeftButton, modifier, item_rect.center())


def test_a_click_on_a_name_asks_to_jump_unless_turned_off(qtbot):
    panel = _build_panel(qtbot)

    with qtbot.waitSignal(panel.character_clicked) as click_signal:
        _click_name(qtbot, panel, 1)
    assert click_signal.args == ["Lala"]

    panel.jump_on_click_action.setChecked(False)
    with qtbot.assertNotEmitted(panel.character_clicked):
        _click_name(qtbot, panel, 2)
    assert not _build_panel(qtbot).jump_on_click_action.isChecked()  # remembered for the next panels
    panel.jump_on_click_action.setChecked(True)


def test_unselecting_a_name_with_ctrl_click_does_not_jump(qtbot):
    panel = _build_panel(qtbot)
    _add_to_selection(panel, 0)

    with qtbot.assertNotEmitted(panel.character_clicked):
        _click_name(qtbot, panel, 0, Qt.KeyboardModifier.ControlModifier)


def test_a_selection_color_owned_by_an_unselected_character_is_skipped(qtbot):
    panel = _build_panel(qtbot)
    panel.set_own_colors({"Mike": YELLOW})

    _add_to_selection(panel, 0)

    assert panel.get_highlight_colors() == {"Joe": GREEN}
