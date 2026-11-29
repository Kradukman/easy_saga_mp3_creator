"""The linking is not run again at an opening when nothing it reads changed since it last ran."""

from PySide6.QtCore import QObject

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.dialog_matching import DEFAULT_MATCHING_SETTINGS
from easy_saga.core.episode.rushes.linking_signature import compute_linking_signature
from easy_saga.core.episode.rushes.rush_transcript import ClipMarks, RushTranscript
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.episode.rushes import dialog_linking
from easy_saga.ui.episode.rushes.dialog_linking import DialogLinking

DIALOGS = (DialogLine(2, "LUC", "SCÈNE 1", "Par ici !"),)


def _transcript(text):
    return RushTranscript("/rushes/take.wav", "fr", 1, 1, (SubtitleSegment(0.5, 1.5, text),), (ClipMarks(),))


def test_the_signature_follows_every_input():
    transcript = _transcript("Par ici !")
    signature = compute_linking_signature((transcript,), DIALOGS, {}, DEFAULT_MATCHING_SETTINGS, False)
    assert signature == compute_linking_signature((transcript,), DIALOGS, {}, DEFAULT_MATCHING_SETTINGS, False)
    changed_inputs = [
        ((_transcript("Par là !"),), DIALOGS, {}, False),
        ((transcript,), (DialogLine(2, "LUC", "SCÈNE 1", "Par là !"),), {}, False),
        ((transcript,), DIALOGS, {"LUC": "actor_1"}, False),
        ((transcript,), DIALOGS, {}, True),  # the text model is there now: the improvisations may change
    ]
    for transcripts, dialog_lines, casting, is_text_model_used in changed_inputs:
        other = compute_linking_signature(
            transcripts, dialog_lines, casting, DEFAULT_MATCHING_SETTINGS, is_text_model_used
        )
        assert other != signature


def test_a_linking_with_the_saved_signature_is_not_run_and_a_new_one_is_saved(qtbot, monkeypatch):
    transcripts: list[RushTranscript] = [_transcript("Par ici !")]
    runs = []
    monkeypatch.setattr(dialog_linking, "get_shared_text_embedder", lambda: None)
    monkeypatch.setattr(dialog_linking, "link_and_mark_clips", lambda *arguments: runs.append(1) or arguments[0])
    parent = QObject()
    linking = DialogLinking(
        parent, lambda: tuple(transcripts), lambda linked: transcripts.__setitem__(0, linked), lambda _lines: None
    )
    linking.dialog_lines = DIALOGS

    with qtbot.waitSignal(linking.signature_changed):
        linking.link_now()  # never linked: it runs, and signs
    qtbot.waitUntil(lambda: not linking.is_running())
    assert runs == [1] and linking.saved_signature

    with qtbot.waitSignal(linking.linking_finished):
        linking.link_now()  # nothing changed (e.g. the project opened again)
    assert runs == [1]

    transcripts[0] = _transcript("Par là !")  # a transcript edited
    with qtbot.waitSignal(linking.signature_changed):
        linking.link_now()
    assert runs == [1, 1]
