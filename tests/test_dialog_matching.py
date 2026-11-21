"""Clips of the rushes linked to the script's dialogs, in recording order, and told good from bad takes."""

import time
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.dialog_matching import (
    DialogLine,
    find_similar_clips,
    link_clips_to_dialogs,
    list_dialog_lines,
    normalize_words,
)
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType

SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 1"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.CHARACTER, "NELI"),
    ScriptElement(ScriptElementType.DIALOG, "Par ici, vite ! La porte est fermée."),
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 2"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.CHARACTER, "NELI"),
    ScriptElement(ScriptElementType.DIALOG, "Attends-moi, je ne vois rien du tout."),
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 3"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.DIALOG, "On y va maintenant."),
]


def _dialog_lines():
    return list_dialog_lines(analyze_script_elements(SCRIPT, Path("episode.fountain")))


def _transcript(*clip_texts, clip_marks=()):
    segments = tuple(SubtitleSegment(index * 3.0, index * 3.0 + 2.0, text) for index, text in enumerate(clip_texts))
    return RushTranscript("/rushes/take.wav", "fr", 1, 1, segments, clip_marks)


def _linked_texts(transcript, dialog_lines):
    texts_by_line = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    return [texts_by_line[marks.link.line_index] if marks.link else None for marks in transcript.clip_marks]


def test_a_speech_is_one_dialog_with_its_speaker_and_scene():
    dialog_lines = _dialog_lines()
    assert [dialog_line.speaker for dialog_line in dialog_lines] == ["JOE", "NELI", "JOE", "NELI", "JOE"]
    assert dialog_lines[-1].text == "Hello all. On y va maintenant."
    assert dialog_lines[1].scene_title == "SCÈNE 1"


def test_a_clip_like_its_dialog_is_a_good_take_and_half_of_it_a_bad_take():
    dialog_lines = _dialog_lines()

    (linked,) = link_clips_to_dialogs(
        (_transcript("Hello all !", "Par ici, vite ! La porte est fermée !", "Par ici, vite"),), dialog_lines
    )

    assert [marks.kind for marks in linked.clip_marks] == [TakeKind.GOOD, TakeKind.GOOD, TakeKind.BAD]
    assert linked.clip_marks[2].link == linked.clip_marks[1].link  # the retake of the same dialog


def test_unrelated_words_are_not_linked():
    (linked,) = link_clips_to_dialogs((_transcript("Bon, on reprend depuis le début ?"),), _dialog_lines())
    assert linked.clip_marks[0] == ClipMarks()


def test_each_identical_line_gets_the_clip_recorded_in_its_place():
    dialog_lines = _dialog_lines()
    recording = _transcript(
        "Hello all.",
        "Par ici, vite ! La porte est fermée.",
        "Hello all.",
        "Hello all.",  # a retake of scene 2's line
        "Attends-moi, je ne vois rien du tout.",
        "Hello all. On y va maintenant.",
    )

    (linked,) = link_clips_to_dialogs((recording,), dialog_lines)

    linked_line_indexes = [marks.link.line_index for marks in linked.clip_marks]
    scene_1_hello, _neli, scene_2_hello, _neli_2, scene_3_hello = (line.line_index for line in dialog_lines)
    assert linked_line_indexes[0] == scene_1_hello
    assert linked_line_indexes[2] == linked_line_indexes[3] == scene_2_hello
    assert linked_line_indexes[5] == scene_3_hello


def test_the_users_link_and_kind_are_kept_and_the_recording_continues_from_there():
    dialog_lines = _dialog_lines()
    users_link = ClipLink(dialog_lines[2].line_index, dialog_lines[2].text)
    users_marks = ClipMarks(users_link, TakeKind.NOT_A_TAKE, is_link_set_by_user=True, is_kind_set_by_user=True)
    kind_only = ClipMarks(kind=TakeKind.IMPROVISATION, is_kind_set_by_user=True)

    (linked,) = link_clips_to_dialogs(
        (_transcript("Hello all.", "Attends-moi, je ne vois rien du tout.", clip_marks=(users_marks, kind_only)),),
        dialog_lines,
    )

    assert linked.clip_marks[0] == users_marks
    assert linked.clip_marks[1].kind == TakeKind.IMPROVISATION  # the user's kind
    assert linked.clip_marks[1].link.line_index == dialog_lines[3].line_index  # linked after the user's one


def test_a_clip_the_user_unlinked_stays_unlinked():
    unlinked_by_user = ClipMarks(is_link_set_by_user=True)

    (linked,) = link_clips_to_dialogs((_transcript("Hello all.", clip_marks=(unlinked_by_user,)),), _dialog_lines())

    assert linked.clip_marks[0] == unlinked_by_user


def test_accents_and_punctuation_are_ignored():
    assert normalize_words("Aïe, l'épée ! Déjà ?") == ["aie", "l", "epee", "deja"]


def test_similar_clips_not_linked_to_a_dialog_are_found():
    dialog_lines = _dialog_lines()
    (linked,) = link_clips_to_dialogs((_transcript("Hello all.", "Hello, all of you."),), dialog_lines)

    similar_clips = find_similar_clips(dialog_lines[0], (linked,))

    ((_rush_path, row, similarity),) = similar_clips  # the clip linked there is not listed
    assert row == 1
    assert 0.5 <= similarity < 0.85


def test_a_long_episode_links_quickly():
    words = "alpha bravo charlie delta echo foxtrot golf hotel india juliet kilo lima mike".split()
    dialog_lines = tuple(
        DialogLine(
            index * 2, "JOE", "", " ".join(words[(index + offset) % len(words)] for offset in range(6)) + f" {index}"
        )
        for index in range(500)
    )
    clip_texts = [dialog_lines[index // 2].text for index in range(1000)]

    started = time.perf_counter()
    (linked,) = link_clips_to_dialogs((_transcript(*clip_texts),), dialog_lines)

    assert time.perf_counter() - started < 2.0
    assert linked.clip_marks[999].link.line_index == dialog_lines[499].line_index
