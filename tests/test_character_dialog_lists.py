"""Rushes ▸ Characters' lists: the characters with their completeness marks, Next missing dialog."""

from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.episode.rushes.characters.character_dialog_lists import (
    CharacterDialogLists,
    get_completeness_token,
)

COMPLETENESS_DIALOGS = (
    DialogLine(2, "JOE", "SCÈNE 1", "Hello all."),
    DialogLine(4, "NELI", "SCÈNE 1", "Par ici !"),
    DialogLine(6, "JOE", "SCÈNE 1", "On y va."),
    DialogLine(8, "LUC", "SCÈNE 1", "Trois jedis."),
    DialogLine(10, "JOE", "SCÈNE 1", "Attends-moi."),
)


COMPLETENESS_TAKES = {4: [("/take.wav", 1)], 2: [("/take.wav", 0), ("/take.wav", 2)]}  # JOE: 1 of 3, NELI: all


def _completeness_lists(qtbot):
    dialog_lists = CharacterDialogLists(EpisodeSelection())
    qtbot.addWidget(dialog_lists)
    dialog_lists.set_dialogs(COMPLETENESS_DIALOGS, COMPLETENESS_TAKES)
    return dialog_lists


def test_a_character_is_red_without_takes_orange_when_some_dialogs_miss_green_when_all_are_recorded(qtbot):
    assert [get_completeness_token(*counts) for counts in ((0, 2), (1, 3), (2, 2))] == ["danger", "warning", "success"]
    dialog_lists = _completeness_lists(qtbot)

    name_items = [dialog_lists.characters_table.model.item(row, 0) for row in range(3)]
    marks = [name_item.icon().pixmap(16, 16).toImage().pixelColor(8, 8).name() for name_item in name_items]
    assert marks == [current_tokens().warning, current_tokens().success, current_tokens().danger]  # JOE, NELI, LUC
    assert name_items[0].toolTip() == "1 of 3 dialogs recorded"


def test_next_missing_dialog_goes_through_the_characters_dialogs_without_a_take(qtbot):
    selection = EpisodeSelection()
    dialog_lists = CharacterDialogLists(selection)
    qtbot.addWidget(dialog_lists)
    dialog_lists.set_dialogs(COMPLETENESS_DIALOGS, COMPLETENESS_TAKES)
    chosen_texts = []
    selection.dialog_changed.connect(lambda dialog_line: dialog_line and chosen_texts.append(dialog_line.text))
    dialog_lists.select_character("JOE")
    assert dialog_lists.next_missing_button.text() == "Next missing dialog (2)"

    for _click in range(3):
        dialog_lists.next_missing_button.click()

    assert chosen_texts == ["On y va.", "Attends-moi.", "On y va."]  # back to the first after the last
    dialog_lists.select_character("NELI")
    assert not dialog_lists.next_missing_button.isEnabled()


def test_a_dialog_split_between_characters_is_listed_and_counted_for_each(qtbot):
    shared_dialog = DialogLine(12, "JOE, NELI", "SCÈNE 1", "Oh non !", ("JOE", "NELI"))
    undecided_dialog = DialogLine(14, "JOE + LUC", "SCÈNE 1", "Ah !")
    selection = EpisodeSelection()
    dialog_lists = CharacterDialogLists(selection)
    qtbot.addWidget(dialog_lists)
    dialog_lists.set_dialogs((*COMPLETENESS_DIALOGS, shared_dialog, undecided_dialog), {12: [("/take.wav", 3)]})

    assert dialog_lists.characters_table.list_shown_rows() == [
        ["JOE", "4", "1"],
        ["NELI", "2", "1"],
        ["LUC", "1", "0"],
        ["JOE + LUC", "1", "0"],  # not split by the user: one character
    ]
    dialog_lists.select_character("JOE")
    dialog_lists.choose_dialog_at(3)
    dialog_lists.select_character("NELI")
    assert [row[1] for row in dialog_lists.dialogs_table.list_shown_rows()] == ["Par ici !", "Oh non !"]
    assert selection.dialog_line == shared_dialog  # said by both: still chosen
