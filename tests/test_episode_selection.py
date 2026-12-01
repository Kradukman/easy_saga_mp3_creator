"""What is chosen in an episode: one character, one of their dialogs, followed through the script's changes."""

from dataclasses import replace

from easy_saga.core.episode.rushes.script_dialogs import DialogLine, find_dialog_at
from easy_saga.ui.common.episode_selection import EpisodeSelection

JOES = DialogLine(2, "JOE", "SCÈNE 1", "Hello all. On y va.", last_line_index=3)
NELIS = DialogLine(5, "NELI", "SCÈNE 1", "Par ici !")
SHARED = DialogLine(7, "JOE, NELI", "SCÈNE 1", "Oh non !", ("JOE", "NELI"))
DIALOGS = (JOES, NELIS, SHARED)


def _selection():
    selection, changes = EpisodeSelection(), []
    selection.follow_dialogs(DIALOGS)
    selection.character_changed.connect(changes.append)
    selection.dialog_changed.connect(changes.append)
    return selection, changes


def test_any_line_of_a_speech_finds_it():
    assert [find_dialog_at(DIALOGS, line) for line in (1, 2, 3, 4, 5)] == [None, JOES, JOES, None, NELIS]


def test_a_dialog_brings_its_character_and_another_character_leaves_it():
    selection, changes = _selection()
    selection.choose_dialog_at(3)
    assert changes == ["JOE", JOES]
    selection.choose_dialog_at(2)  # the same speech
    selection.choose_character("JOE")
    assert changes == ["JOE", JOES]  # nothing new: nothing said

    selection.choose_character("NELI")
    assert changes[2:] == ["NELI", None]


def test_a_dialog_said_by_both_stays_chosen_from_one_to_the_other():
    selection, changes = _selection()
    selection.choose_character("NELI")
    selection.choose_dialog(SHARED)
    selection.choose_character("JOE")
    assert changes == ["NELI", SHARED, "JOE"]


def test_a_line_of_no_dialog_chooses_none_or_changes_nothing():
    selection, _changes = _selection()
    selection.choose_dialog(JOES)
    selection.choose_dialog_if_any_at(4)
    assert selection.dialog_line == JOES
    selection.choose_dialog_at(4)
    assert selection.dialog_line is None and selection.character_name == "JOE"


def test_the_dialog_is_followed_when_lines_move_and_left_when_it_is_gone_or_given_to_another():
    selection, _changes = _selection()
    selection.choose_dialog(JOES)
    moved = replace(JOES, line_index=12, last_line_index=13)
    selection.follow_dialogs((NELIS, moved))
    assert selection.dialog_line == moved

    selection.follow_dialogs((NELIS, replace(moved, speaker="NELI", speakers=("NELI",))))
    assert selection.dialog_line is None and selection.character_name == "JOE"


def test_a_renamed_or_merged_character_stays_chosen_a_split_one_is_not_replaced():
    selection, changes = _selection()
    selection.choose_character("JOE")
    selection.rename_character("JOE", "JOSEPH")
    selection.follow_characters(("JOSEPH", "NELI"))
    assert selection.character_name == "JOSEPH"

    selection.choose_character("JOE + LALA")
    selection.follow_characters(("JOE", "LALA"))  # split by the user
    assert selection.character_name == "" and changes[-1] == ""


def test_the_name_of_a_speech_chooses_its_dialog_a_speech_without_one_changes_nothing():
    selection, _changes = _selection()
    selection.choose_dialog_of_speech(1, 1, 3)
    assert selection.dialog_line == JOES
    selection.choose_dialog_of_speech(9, 9, 9)
    assert selection.dialog_line == JOES
