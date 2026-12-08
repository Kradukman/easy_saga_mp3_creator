"""Rushes ▸ Takes: every take in one table, filtered on rush, character and kind, re-assigned, played below."""

from dataclasses import replace

from PySide6.QtCore import Qt
from PySide6.QtTest import QTest

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.take_colors import save_take_color
from easy_saga.ui.common.episode_selection import SelectionFocus
from easy_saga.ui.episode.rushes.rushes_section import TAKES_TAB_INDEX
from easy_saga.ui.episode.rushes.takes.rush_takes_tab import FILTER_KINDS
from easy_saga.ui.episode.rushes.takes.takes_table import DIALOG_COLUMN, KIND_COLUMN, NOT_LINKED
from rushes_section_fixtures import _build_section


def _build_takes_tab(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch, tab_index=TAKES_TAB_INDEX)
    return section, section.takes_tab


def test_every_take_with_its_character_and_the_rush_and_character_filters(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    assert _combo_texts(takes_tab.rush_combo) == ["All rushes (4)", "take.wav (4)"]
    assert _combo_texts(takes_tab.character_combo) == ["All characters (4)", "JOE (2)", "NELI (2)"]
    assert section.view_selector.view_buttons["takes"].text() == "Takes (4)"
    table = takes_tab.takes_table
    assert [row[:3] for row in table.list_shown_rows()] == [
        ["Hello all.", "JOE", "Good take"],
        ["Par ici, vite ! La porte est fermée.", "NELI", "Good take"],
        ["Par ici, vite ! La porte est fermée.", "NELI", "Bad take"],
        ["Attends-moi, je ne vois rien.", "JOE", "Good take"],
    ]
    assert takes_tab.count_label.text() == "4 of 4 takes"

    takes_tab.select_character("NELI")
    assert [row[1:3] for row in table.list_shown_rows()] == [["NELI", "Good take"], ["NELI", "Bad take"]]
    assert table.list_shown_rows()[0][3:] == ["100 %", "take.wav", "00:00:02.000"]

    takes_tab.select_rush(section.rushes_tab.get_rush_paths()[0])
    assert len(table.list_shown_rows()) == 2  # the rush's NELI takes
    table.set_shown_rush("/elsewhere/other.wav")
    assert table.list_shown_rows() == []

    takes_tab.select_rush(None)
    takes_tab.select_character(None)
    assert len(table.list_shown_rows()) == 4


def test_the_takes_of_a_dialog_split_between_characters_are_listed_for_each(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    dialog_lines = section.rushes_tab.dialog_linking.dialog_lines
    shared_dialog = replace(dialog_lines[0], speaker="JOE, NELI", speakers=("JOE", "NELI"))
    section.rushes_tab.dialog_linking.dialog_lines = (shared_dialog, *dialog_lines[1:])
    takes_tab.refresh()

    assert _combo_texts(takes_tab.character_combo) == ["All characters (4)", "JOE (2)", "NELI (3)"]
    takes_tab.select_character("NELI")
    assert [row[1] for row in takes_tab.takes_table.list_shown_rows()] == ["JOE, NELI", "NELI", "NELI"]
    assert takes_tab.count_label.text() == "3 of 3 takes"


def test_the_dialog_chosen_in_the_episode_selects_its_first_take_shown(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    dialog_lines = section.rushes_tab.dialog_linking.dialog_lines
    table = takes_tab.takes_table

    section.selection.choose_dialogs((dialog_lines[1],), SelectionFocus.CHARACTER)
    assert takes_tab.get_chosen_speaker() == "NELI" and table.chosen_take.row == 1
    assert takes_tab.clip_block is not None and takes_tab.clip_block.row == 1

    table.choose_clip((table.chosen_take.rush_path, 2))  # another take of it, picked by the user: stays
    takes_tab.refresh()
    assert table.chosen_take.row == 2

    takes_tab.select_character(None)
    takes_tab.character_combo.activated.emit(0)
    section.selection.choose_dialogs((dialog_lines[2],), SelectionFocus.CHARACTER)
    assert takes_tab.get_chosen_speaker() is None and table.chosen_take.row == 3  # "All characters" stays

    takes_tab.set_shown_kinds({TakeKind.BAD})
    section.selection.choose_dialogs((dialog_lines[0],), SelectionFocus.CHARACTER)
    assert table.chosen_take is None  # none shown


def test_dialogs_chosen_in_the_script_are_shown_alone_whoever_says_them(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    selection, table = section.selection, takes_tab.takes_table
    dialog_lines = section.rushes_tab.dialog_linking.dialog_lines

    def shown_rows():
        return [table.data_table.get_row_at(table.proxy_model.index(row, 0)).row for row in range(table.count_shown())]

    selection.choose_character("NELI")
    selection.choose_dialogs(dialog_lines[:2], SelectionFocus.DIALOG)
    assert shown_rows() == [0, 1, 2] and takes_tab.get_chosen_speaker() is None
    assert _combo_texts(takes_tab.dialogs_combo) == ["All dialogs", "Chosen dialogs (2)"]
    assert takes_tab.dialogs_combo.currentIndex() == 1 and takes_tab.count_label.text() == "3 of 3 takes"
    assert table.chosen_take.row == 0

    takes_tab.select_character("NELI")  # narrows them
    takes_tab.character_combo.activated.emit(takes_tab.character_combo.currentIndex())
    assert shown_rows() == [1, 2] and len(selection.dialogs) == 2
    takes_tab.refresh()
    assert shown_rows() == [1, 2]

    selection.choose_dialogs(dialog_lines[2:], SelectionFocus.DIALOG)  # one dialog leads too
    assert shown_rows() == [3]
    selection.choose_character("NELI")  # in a characters tab
    assert shown_rows() == [1, 2] and takes_tab.dialogs_combo.currentIndex() == 0


def test_all_dialogs_picked_in_the_takes_tab_stays_until_the_chosen_ones_are_picked_back(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    dialog_lines = section.rushes_tab.dialog_linking.dialog_lines
    section.selection.choose_dialogs(dialog_lines[:2], SelectionFocus.DIALOG)
    takes_tab.dialogs_combo.setCurrentIndex(0)
    takes_tab.dialogs_combo.activated.emit(0)
    section.selection.choose_dialogs(dialog_lines[2:], SelectionFocus.DIALOG)
    assert takes_tab.dialogs_combo.currentIndex() == 0 and takes_tab.get_chosen_speaker() == "JOE"
    assert takes_tab.takes_table.count_shown() == 2

    takes_tab.dialogs_combo.setCurrentIndex(1)
    takes_tab.dialogs_combo.activated.emit(1)
    assert takes_tab.takes_table.count_shown() == 1


def _combo_texts(combo):
    return [combo.itemText(row) for row in range(combo.count())]


def test_the_kind_filter_keeps_the_checked_kinds_several_at_once(qtbot, tmp_path, monkeypatch):
    _section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")

    takes_tab.set_shown_kinds({TakeKind.BAD})
    assert [row[2] for row in takes_tab.takes_table.list_shown_rows()] == ["Bad take"]
    assert takes_tab.count_label.text() == "1 of 2 takes"

    takes_tab.set_shown_kinds({TakeKind.GOOD, TakeKind.BAD})
    assert [row[2] for row in takes_tab.takes_table.list_shown_rows()] == ["Good take", "Bad take"]


def test_a_click_on_a_take_shows_it_below_and_its_kind_is_changed_in_the_table(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    table = takes_tab.takes_table
    table.takes_view.setCurrentIndex(table.proxy_model.index(1, DIALOG_COLUMN))
    assert takes_tab.clip_block is not None and takes_tab.clip_block.segment.text == "Par ici, vite ! La"

    chosen = table.chosen_take
    table.kinds_chosen.emit([chosen], TakeKind.BLOOPER)  # what the Kind cell's list sends

    assert section.rushes_tab.get_rush_transcripts()[0].clip_marks[2].kind == TakeKind.BLOOPER  # saved
    kind_index = table.proxy_model.index(1, KIND_COLUMN)
    assert kind_index.data() == "Blooper" and not _is_italic(kind_index)  # the user's
    assert takes_tab.clip_block.get_chosen_kind() == TakeKind.BLOOPER  # the block too


def test_a_kind_chosen_in_the_block_updates_the_row(qtbot, tmp_path, monkeypatch):
    _section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    table = takes_tab.takes_table
    table.takes_view.setCurrentIndex(table.proxy_model.index(0, DIALOG_COLUMN))

    takes_tab.clip_block.kind_chosen.emit(TakeKind.IMPROVISATION)

    assert table.list_shown_rows()[0][2] == "Improvisation"


def test_an_edit_in_the_characters_tab_shows_in_takes(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    section.rushes_tab.blocks[0].transcript_panel.unlink(2)  # the bad take is not NELI's any more

    assert len(takes_tab.takes_table.list_shown_rows()) == 1
    assert takes_tab.character_combo.currentText() == "NELI (1)"
    assert _combo_texts(takes_tab.character_combo)[-1] == "Not linked to a character (1)"

    takes_tab.select_character(NOT_LINKED)
    takes_tab.set_shown_kinds(set(FILTER_KINDS))  # its kind went with its link
    assert [row[:4] for row in takes_tab.takes_table.list_shown_rows()] == [["Par ici, vite ! La", "", "No kind", ""]]
    assert takes_tab.count_label.text() == "1 of 1 takes"


def test_not_a_take_is_hidden_at_first_and_shown_when_checked(qtbot, tmp_path, monkeypatch):
    _section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    takes_tab.takes_table.kinds_chosen.emit([_first_take(takes_tab)], TakeKind.NOT_A_TAKE)  # the good take
    not_a_take_action = takes_tab.kind_filter_button.kind_check_boxes[TakeKind.NOT_A_TAKE]

    assert not not_a_take_action.isChecked()
    assert [row[2] for row in takes_tab.takes_table.list_shown_rows()] == ["Bad take"]

    not_a_take_action.setChecked(True)
    assert [row[2] for row in takes_tab.takes_table.list_shown_rows()] == ["Not a take", "Bad take"]


def test_the_kinds_menu_selects_or_deselects_all_and_stays_open(qtbot, tmp_path, monkeypatch):
    _section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    button = takes_tab.kind_filter_button
    menu = button.kind_menu
    entries = [action.defaultWidget() if hasattr(action, "defaultWidget") else action for action in menu.actions()]
    assert [entry.text() for entry in entries if not (hasattr(entry, "isSeparator") and entry.isSeparator())] == [
        "Select all",
        "Deselect all",
        "Good take",
        "Bad take",
        "Not a take",
        "Improvisation",
        "Outtake",
        "Blooper",
        "No kind",
    ]
    assert button.text() == "Kinds: 6 of 7"  # Not a take unticked at first

    button.deselect_all_action.trigger()
    assert takes_tab.takes_table.list_shown_rows() == [] and button.text() == "Kinds: None"

    menu.popup(button.mapToGlobal(button.rect().bottomLeft()))
    qtbot.waitUntil(menu.isVisible)
    QTest.mouseClick(button.kind_check_boxes[TakeKind.BAD], Qt.MouseButton.LeftButton)
    assert menu.isVisible()  # still open: tick another one
    assert [row[2] for row in takes_tab.takes_table.list_shown_rows()] == ["Bad take"]
    assert button.text() == "Kinds: Bad take"
    menu.hide()

    button.select_all_action.trigger()
    assert len(takes_tab.takes_table.list_shown_rows()) == 4 and button.text() == "Kinds: All"


def test_a_click_on_the_kind_cell_or_a_right_click_lists_the_kinds_and_saves_the_pick(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    table = takes_tab.takes_table
    table.takes_view.setCurrentIndex(table.proxy_model.index(1, DIALOG_COLUMN))
    bad_take = table.chosen_take

    table.takes_view.clicked.emit(table.proxy_model.index(1, KIND_COLUMN))  # a click on the Kind cell
    kind_menu = table.data_table.choice_menu
    kind_texts = [action.text() for action in kind_menu.actions()]
    assert kind_texts == [
        "Good take",
        "Bad take",
        "Not a take",
        "Improvisation",
        "",
        "Outtake",
        "Blooper",
        "",
        "No kind",
    ]
    assert kind_menu.actions()[1].font().bold() and not kind_menu.actions()[1].icon().isNull()  # current, its dot

    row_menu = table.data_table.build_row_menu(bad_take)
    assert [action.text() for action in row_menu.actions()] == [
        "Kind",
        "",
        "Move to another line…",
        "Unlink",
        "",
        "Wrap long texts",
    ]

    next(action for action in kind_menu.actions() if action.text() == "Blooper").trigger()

    assert section.rushes_tab.get_rush_transcripts()[0].clip_marks[2].kind == TakeKind.BLOOPER  # saved
    assert table.list_shown_rows()[1][2] == "Blooper"
    assert not _is_italic(table.proxy_model.index(1, KIND_COLUMN))  # the user's
    assert table.chosen_take.row == 2 and takes_tab.clip_block.get_chosen_kind() == TakeKind.BLOOPER


def test_a_right_click_unlinks_a_take(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    table = takes_tab.takes_table
    row_menu = table.data_table.build_row_menu(table.data_table.get_row_at(table.proxy_model.index(1, 0)))
    next(action for action in row_menu.actions() if action.text() == "Unlink").trigger()
    assert section.rushes_tab.get_rush_transcripts()[0].clip_marks[2].link is None


def _is_italic(cell_index):
    cell_font = cell_index.data(Qt.ItemDataRole.FontRole)
    return cell_font is not None and cell_font.italic()


def _first_take(takes_tab):
    return takes_tab.takes_table.data_table.get_row_at(takes_tab.takes_table.proxy_model.index(0, DIALOG_COLUMN))


def _select_both_takes(takes_tab):
    table = takes_tab.takes_table
    selection_model = table.takes_view.selectionModel()
    for row_number in (0, 1):
        selection_model.select(
            table.proxy_model.index(row_number, DIALOG_COLUMN),
            selection_model.SelectionFlag.Select | selection_model.SelectionFlag.Rows,
        )
    return [table.data_table.get_row_at(table.proxy_model.index(row_number, 0)) for row_number in (0, 1)]


def test_several_selected_takes_get_one_kind_and_are_unlinked_together(qtbot, tmp_path, monkeypatch):
    section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    good_take, bad_take = _select_both_takes(takes_tab)
    data_table = takes_tab.takes_table.data_table

    kind_menu = data_table.build_choice_menu(data_table.columns[KIND_COLUMN].choices, bad_take)
    next(action for action in kind_menu.actions() if action.text() == "Improvisation").trigger()

    clip_marks = section.rushes_tab.get_rush_transcripts()[0].clip_marks
    assert {clip_marks[good_take.row].kind, clip_marks[bad_take.row].kind} == {TakeKind.IMPROVISATION}
    assert [row[2] for row in takes_tab.takes_table.list_shown_rows()] == ["Improvisation", "Improvisation"]

    both_takes = _select_both_takes(takes_tab)
    row_menu = data_table.build_row_menu(both_takes[0])
    actions_by_text = {action.text(): action for action in row_menu.actions()}
    assert not actions_by_text["Move to another line…"].isEnabled()  # each take needs its own line
    actions_by_text["Unlink"].trigger()
    clip_marks = section.rushes_tab.get_rush_transcripts()[0].clip_marks
    assert clip_marks[good_take.row].link is None and clip_marks[bad_take.row].link is None


def test_a_take_color_changed_is_shown_at_once_in_the_block_and_the_kind_filter(qtbot, tmp_path, monkeypatch):
    _section, takes_tab = _build_takes_tab(qtbot, tmp_path, monkeypatch)
    takes_tab.select_character("NELI")
    table = takes_tab.takes_table
    table.takes_view.setCurrentIndex(table.proxy_model.index(1, DIALOG_COLUMN))

    save_take_color(TakeKind.BAD, "#123456")

    bad_check_box = takes_tab.kind_filter_button.kind_check_boxes[TakeKind.BAD]
    bad_button = takes_tab.clip_block.kind_buttons.buttons()[1]  # Good, Bad, …
    for icon in (bad_check_box.icon(), bad_button.icon()):
        dot_image = icon.pixmap(12, 12).toImage()
        assert dot_image.pixelColor(dot_image.width() // 2, dot_image.height() // 2).name() == "#123456"
