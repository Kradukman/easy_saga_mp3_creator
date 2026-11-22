"""The script's dialogs as the rushes' clips are linked to them."""

from dialog_matching_fixtures import _dialog_lines


def test_a_speech_is_one_dialog_with_its_speaker_and_scene():
    dialog_lines = _dialog_lines()
    assert [dialog_line.speaker for dialog_line in dialog_lines] == ["JOE", "NELI", "JOE", "NELI", "JOE"]
    assert dialog_lines[-1].text == "Hello all. On y va maintenant."
    assert dialog_lines[1].scene_title == "SCÈNE 1"
