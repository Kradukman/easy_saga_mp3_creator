"""What is chosen in an episode: one character, one of their dialogs, followed through the script's changes."""

from dataclasses import replace

from easy_saga.core.episode.rushes.script_dialogs import DialogLine, find_dialogs_at
from easy_saga.core.episode.sound_design.sound_cues import SoundCue
from easy_saga.ui.common.episode_selection import EpisodeSelection, SelectionFocus

JOES = DialogLine(2, "JOE", "SCÈNE 1", "Hello all. On y va.", last_line_index=3)
NELIS = DialogLine(5, "NELI", "SCÈNE 1", "Par ici !")
SHARED = DialogLine(7, "JOE, NELI", "SCÈNE 1", "Oh non !", ("JOE", "NELI"))
CHARACTER, DIALOG = SelectionFocus.CHARACTER, SelectionFocus.DIALOG
DIALOGS = (JOES, NELIS, SHARED)


def _selection():
    selection, changes = EpisodeSelection(), []
    selection.follow_dialogs(DIALOGS)
    selection.character_changed.connect(changes.append)
    selection.dialogs_changed.connect(changes.append)
    return selection, changes


def test_any_line_of_a_speech_finds_it():
    assert [find_dialogs_at(DIALOGS, [line]) for line in (1, 2, 3, 4, 5)] == [(), (JOES,), (JOES,), (), (NELIS,)]
    assert find_dialogs_at(DIALOGS, [7, 2, 3]) == (JOES, SHARED)


def test_a_dialog_brings_its_character_and_another_character_leaves_it():
    selection, changes = _selection()
    selection.choose_dialogs((JOES,), CHARACTER)
    assert changes == ["JOE", (JOES,)]
    selection.choose_dialogs((JOES,), CHARACTER)
    selection.choose_character("JOE")
    assert changes == ["JOE", (JOES,)]  # nothing new: nothing said

    selection.choose_character("NELI")
    assert changes[2:] == ["NELI", ()]


def test_a_dialog_said_by_both_stays_chosen_from_one_to_the_other():
    selection, changes = _selection()
    selection.choose_character("NELI")
    selection.choose_dialogs((SHARED,), CHARACTER)
    selection.choose_character("JOE")
    assert changes == ["NELI", (SHARED,), "JOE"]


def test_in_the_script_the_dialogs_lead_in_the_characters_tabs_the_character():
    selection, changes = _selection()
    selection.choose_character("NELI")
    assert not selection.do_dialogs_lead
    selection.choose_dialogs((JOES, NELIS), DIALOG)
    assert selection.do_dialogs_lead and selection.character_name == "NELI"  # she says one of them
    selection.choose_dialogs((JOES,), DIALOG)
    assert selection.do_dialogs_lead and selection.character_name == "JOE"
    del changes[:]
    selection.choose_dialogs((JOES,), CHARACTER)
    assert changes == [(JOES,)] and not selection.do_dialogs_lead  # what leads is told

    selection.choose_dialogs((JOES, SHARED), CHARACTER)
    assert selection.do_dialogs_lead  # several of a character
    selection.choose_character("JOE")
    assert selection.dialogs == () and not selection.do_dialogs_lead


def test_the_dialogs_are_followed_when_lines_move_and_left_when_they_are_gone():
    selection, _changes = _selection()
    selection.choose_dialogs((JOES, NELIS), DIALOG)
    moved = replace(JOES, line_index=12, last_line_index=13)
    selection.follow_dialogs((NELIS, moved))
    assert selection.dialogs == (NELIS, moved)
    selection.follow_dialogs((moved,))
    assert selection.dialogs == (moved,) and selection.focus is DIALOG


def test_a_dialog_given_to_another_character_is_left_when_the_character_leads_followed_when_it_does():
    given = replace(JOES, speaker="NELI", speakers=("NELI",))
    for focus, dialogs, character_name in ((CHARACTER, (), "JOE"), (DIALOG, (given,), "NELI")):
        selection, _changes = _selection()
        selection.choose_dialogs((JOES,), focus)
        selection.follow_dialogs((given, NELIS))
        assert (selection.dialogs, selection.character_name) == (dialogs, character_name)


def test_a_renamed_or_merged_character_stays_chosen_a_split_one_is_not_replaced():
    selection, changes = _selection()
    selection.choose_character("JOE")
    selection.rename_character("JOE", "JOSEPH")
    selection.follow_characters(("JOSEPH", "NELI"))
    assert selection.character_name == "JOSEPH"

    selection.choose_character("JOE + LALA")
    selection.follow_characters(("JOE", "LALA"))  # split by the user
    assert selection.character_name == "" and changes[-1] == ""


DOOR, STEPS = SoundCue(4, "porte", ("door",)), SoundCue(7, "pas", ("footsteps",))


def test_dialogs_and_sounds_are_listed_in_script_order_a_dialog_before_the_sound_inside_it():
    selection, _changes = _selection()
    selection.follow_cues((DOOR, STEPS))
    selection.choose_lines(selection.find_dialogs_at(range(8)), selection.find_cues_at(range(8)))
    assert selection.lines == (JOES, DOOR, NELIS, SHARED, STEPS)


def test_sounds_alone_leave_the_dialogs_and_the_character_dialogs_alone_leave_the_sounds():
    selection, changes = _selection()
    selection.choose_lines((JOES,), ())
    del changes[:]
    selection.choose_lines((), (DOOR,))
    assert selection.lines == (DOOR,) and selection.dialogs == (JOES,) and changes == []
    selection.choose_lines((NELIS,), ())
    assert selection.lines == (NELIS,) and selection.cues == (DOOR,)
    selection.choose_lines((), ())  # a scene, music…: nothing changes
    assert selection.lines == (NELIS,)
    selection.choose_character("JOE")  # nothing until a line
    assert selection.lines == () and selection.cues == (DOOR,)


def test_the_chosen_sounds_are_followed_when_they_move_or_are_rewritten():
    selection, _changes = _selection()
    selection.choose_lines((), (DOOR, STEPS))
    moved, rewritten = replace(DOOR, line_index=9), replace(STEPS, text="pas lourds")
    selection.follow_cues((rewritten, moved))
    assert selection.lines == (rewritten, moved)
    selection.follow_dialogs(())
    assert selection.lines == (rewritten, moved)
    selection.follow_cues(())
    assert selection.lines == ()
