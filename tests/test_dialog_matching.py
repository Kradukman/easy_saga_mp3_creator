"""Clips of the rushes linked to the script's dialogs, in recording order, and told good from bad takes."""

import time
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.dialog_matching import (
    DialogLine,
    count_takes_by_speaker,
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


# ----- A dialog said with pauses: its clips joined --------------------------------------------

C3PO_SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 4"),
    ScriptElement(ScriptElementType.CHARACTER, "R2D2"),
    ScriptElement(ScriptElementType.DIALOG, "Bip bip bidou."),
    ScriptElement(ScriptElementType.CHARACTER, "C3PO"),
    ScriptElement(ScriptElementType.DIALOG, "Non R2, il n'y a pas de télé ici, et cesse de draguer la carte mère."),
    ScriptElement(ScriptElementType.CHARACTER, "R2D2"),
    ScriptElement(ScriptElementType.DIALOG, "Bidou bip."),
]


def _c3po_dialog_lines():
    return list_dialog_lines(analyze_script_elements(C3PO_SCRIPT, Path("tasheman_8.fountain")))


def _timed_transcript(*timed_texts, clip_marks=()):
    segments = tuple(SubtitleSegment(start, end, text) for start, end, text in timed_texts)
    return RushTranscript("/rushes/tasheman_8.wav", "fr", 1, 1, segments, clip_marks)


def test_a_dialog_said_with_a_short_pause_becomes_one_clip():
    (linked,) = link_clips_to_dialogs(
        (
            _timed_transcript(
                (67.440, 68.560, "Non R2, il n'y a pas de télé ici"),
                (68.660, 69.540, "cesse de draguer la carte mère"),
            ),
        ),
        _c3po_dialog_lines(),
    )

    (joined_clip,) = linked.segments
    assert (joined_clip.start_seconds, joined_clip.end_seconds) == (67.440, 69.540)
    assert joined_clip.text == "Non R2, il n'y a pas de télé ici cesse de draguer la carte mère"
    assert linked.clip_marks[0].kind == TakeKind.GOOD
    assert linked.clip_marks[0].link.line_text.startswith("Non R2")


def test_three_parts_are_joined():
    (linked,) = link_clips_to_dialogs(
        (
            _timed_transcript(
                (10.0, 11.0, "Non R2,"),
                (11.3, 12.5, "il n'y a pas de télé ici,"),
                (12.9, 14.0, "et cesse de draguer la carte mère."),
            ),
        ),
        _c3po_dialog_lines(),
    )
    assert [(segment.start_seconds, segment.end_seconds) for segment in linked.segments] == [(10.0, 14.0)]


def test_a_retake_is_not_joined_to_the_take_before_it():
    (linked,) = link_clips_to_dialogs(
        (
            _timed_transcript(
                (10.0, 11.5, "Non R2, il n'y a pas"),
                (11.8, 15.0, "Non R2, il n'y a pas de télé ici, et cesse de draguer la carte mère."),
            ),
        ),
        _c3po_dialog_lines(),
    )
    assert len(linked.segments) == 2
    assert [marks.kind for marks in linked.clip_marks] == [TakeKind.BAD, TakeKind.GOOD]


def test_a_long_pause_or_a_users_mark_keeps_the_clips_apart():
    long_pause = _timed_transcript(
        (10.0, 11.0, "Non R2, il n'y a pas de télé ici"), (13.0, 14.0, "cesse de draguer la carte mère")
    )
    users_kind = _timed_transcript(
        (10.0, 11.0, "Non R2, il n'y a pas de télé ici"),
        (11.1, 12.0, "cesse de draguer la carte mère"),
        clip_marks=(ClipMarks(), ClipMarks(kind=TakeKind.IMPROVISATION, is_kind_set_by_user=True)),
    )

    linked_long_pause, linked_users_kind = link_clips_to_dialogs((long_pause, users_kind), _c3po_dialog_lines())

    assert len(linked_long_pause.segments) == 2
    assert len(linked_users_kind.segments) == 2
    assert linked_users_kind.clip_marks[1].kind == TakeKind.IMPROVISATION


def test_the_characters_of_a_rush_are_the_speakers_of_its_linked_clips():
    dialog_lines = _dialog_lines()  # JOE, NELI, JOE, NELI, JOE
    links = [ClipLink(dialog_lines[index].line_index, dialog_lines[index].text) for index in (1, 0, 3, 3)]
    transcript = _transcript(
        "a", "b", "c", "d", "e", clip_marks=tuple(ClipMarks(link) for link in links) + (ClipMarks(),)
    )

    assert count_takes_by_speaker(transcript, dialog_lines) == [("NELI", 3), ("JOE", 1)]
    assert count_takes_by_speaker(_transcript("a"), dialog_lines) == []
