"""The script's dialogs as the rushes' clips are linked to them."""

from pathlib import Path

from dialog_matching_fixtures import _dialog_lines
from easy_saga.core.episode.rushes.script_dialogs import DialogLine, find_dialog_in_speech, list_dialog_lines
from easy_saga.core.episode.script.character_identity import CharacterDecisions, apply_character_decisions
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType


def _shared_line_dialogs(decisions):
    script = [
        ScriptElement(ScriptElementType.CHARACTER, "JOE + LALA"),
        ScriptElement(ScriptElementType.DIALOG, "Oh non !"),
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, "On y va."),
    ]
    analyzed_script = analyze_script_elements(script, Path("episode.fountain"))
    return list_dialog_lines(apply_character_decisions(analyzed_script, decisions))


def test_a_speech_is_one_dialog_with_its_speaker_and_scene():
    dialog_lines = _dialog_lines()
    assert [dialog_line.speaker for dialog_line in dialog_lines] == ["JOE", "NELI", "JOE", "NELI", "JOE"]
    assert dialog_lines[-1].text == "Hello all. On y va maintenant."
    assert dialog_lines[1].scene_title == "SCÈNE 1"


def test_a_shared_line_is_one_character_until_the_user_splits_it_and_again_once_undone():
    undecided = CharacterDecisions()
    split = undecided.with_split("JOE + LALA", ("JOE", "LALA"))

    assert [dialog_line.speakers for dialog_line in _shared_line_dialogs(undecided)] == [("JOE + LALA",), ("JOE",)]
    assert [dialog_line.speakers for dialog_line in _shared_line_dialogs(split)] == [("JOE", "LALA"), ("JOE",)]
    undone = split.without_split("JOE + LALA")
    assert _shared_line_dialogs(undone) == _shared_line_dialogs(undecided)


def test_the_repr_signed_by_the_linking_never_changes():
    """Otherwise every saved project would be linked again at its next opening."""
    dialog_line = DialogLine(2, "JOE, LALA", "SCÈNE 1", "Oh non !", ("JOE", "LALA"))
    assert repr(dialog_line) == (
        "DialogLine(line_index=2, speaker='JOE, LALA', scene_title='SCÈNE 1', text='Oh non !')"
    )


def test_the_name_and_the_indications_of_a_speech_find_its_dialogs():
    first, second = DialogLine(2, "JOE", "", "Hello."), DialogLine(4, "JOE", "", "On y va.", last_line_index=5)
    joined = DialogLine(8, "NELI", "", "Encore ? Vite !", last_line_index=9)
    dialogs = (first, second, joined)
    # JOE (0), indication (1), dialog, indication (3), dialog on two lines, indication (6)
    found = [find_dialog_in_speech(dialogs, line, 0, 6) for line in range(7)]
    assert found == [first, first, first, second, second, second, second]
    assert find_dialog_in_speech(dialogs, 9, 9, 9) == joined  # two cues in a row, one dialog
    assert find_dialog_in_speech(dialogs, 12, 11, 13) is None  # a speech with no dialog yet
