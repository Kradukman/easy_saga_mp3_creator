"""The script's dialogs as the rushes' clips are linked to them."""

from pathlib import Path

from dialog_matching_fixtures import _dialog_lines
from easy_saga.core.episode.rushes.script_dialogs import (
    DialogLine,
    find_dialog_in_speech,
    find_dialogs_of_speeches,
    list_dialog_lines,
)
from easy_saga.core.episode.script.script_structure import Speech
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
    dialogs = (first, second)
    # JOE (0), indication (1), dialog, indication (3), dialog on two lines, indication (6)
    assert [find_dialog_in_speech(dialogs, line, 0, 6) for line in (0, 1, 3, 6)] == [first, first, second, second]
    assert find_dialog_in_speech(dialogs, 12, 11, 13) is None  # a speech with no dialog yet


def test_a_characters_line_or_an_indication_finds_the_dialog_of_its_speech():
    # Lines: 2 "MPVO" (the character), 3 his dialog; 5 "VO", 6 "(whispering)", 7 her dialog; 9 a scene.
    dialogs = (DialogLine(3, "MPVO", "S1", "J'ai tout dit."), DialogLine(7, "VO", "S1", "Règle numéro 8."))
    speeches = {line: Speech(0, 2, 3, ("MPVO",)) for line in (2, 3)} | {
        line: Speech(1, 5, 7, ("VO",)) for line in (5, 6, 7)
    }

    def find(line_indexes):
        return find_dialogs_of_speeches(dialogs, line_indexes, speeches.get)

    assert find([2]) == (dialogs[0],)  # right-click on the character's name
    assert find([6]) == (dialogs[1],)  # on an indication of the speech
    assert find([2, 3, 9]) == (dialogs[0],)  # each dialog once; a scene line gives none
