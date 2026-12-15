"""Clips of the rushes linked to the script's dialogs, in recording order, and told good from bad takes."""

import time
from dataclasses import replace
from pathlib import Path

from dialog_matching_fixtures import EXCLUSION_DIALOGS, LUCS_TAKES, _dialog_lines, _transcript
from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.rushes.dialog_coverage import measure_dialog_coverage
from easy_saga.core.episode.rushes.dialog_matching import (
    MatchingSettings,
    find_similar_clips,
    link_clips_to_dialogs,
    measure_similarity,
)
from easy_saga.core.episode.rushes.dialog_takes import (
    count_takes_by_character,
    count_takes_by_speaker,
    list_take_rows,
    list_takes_by_dialog,
)
from easy_saga.core.episode.rushes.improvisation_detection import detect_improvisations
from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    with_clip_kind,
    with_clip_voices,
    with_voice_as_outtakes,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine, list_dialog_lines
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType


def _linked_texts(transcript, dialog_lines):
    texts_by_line = {dialog_line.line_index: dialog_line.text for dialog_line in dialog_lines}
    return [texts_by_line[marks.link.line_index] if marks.link else None for marks in transcript.clip_marks]


def test_a_clip_like_its_dialog_is_a_good_take_and_a_take_stopped_in_a_sentence_a_bad_take():
    dialog_lines = _dialog_lines()

    (linked,) = link_clips_to_dialogs(
        (_transcript("Hello all !", "Par ici, vite ! La porte est fermée !", "Par ici, vite ! La porte"),), dialog_lines
    )

    assert [marks.kind for marks in linked.clip_marks] == [TakeKind.GOOD, TakeKind.GOOD, TakeKind.BAD]
    assert linked.clip_marks[1].link.part is None  # the whole dialog
    assert linked.clip_marks[2].link.line_index == linked.clip_marks[1].link.line_index  # the retake of the same dialog
    assert linked.clip_marks[2].link.part == (0, 4)  # stopped: the part it says, for the montage


def test_a_sentence_of_a_dialog_said_alone_is_a_good_take_of_that_part():
    (linked,) = link_clips_to_dialogs((_transcript("Hello all !", "Par ici, vite !"),), _dialog_lines())

    assert linked.clip_marks[1].kind == TakeKind.GOOD
    assert linked.clip_marks[1].link.part == (0, 2)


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
    assert split_words("Aïe, l'épée ! Déjà ?") == ["aie", "l", "epee", "deja"]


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

    assert time.perf_counter() - started < 20.0  # 1.5 s on a recent Mac, up to 11 s on GitHub's: 10× slower would fail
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
        (10.0, 11.0, "Non R2, il n'y a pas de télé ici"), (31.0, 32.0, "cesse de draguer la carte mère")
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


def test_two_partial_takes_a_long_pause_apart_are_joined_up_to_the_settings_pause():
    def two_halves(pause_seconds):
        return _timed_transcript(
            (10.0, 11.0, "Non R2, il n'y a pas de télé ici"),
            (11.0 + pause_seconds, 12.0 + pause_seconds, "et cesse de draguer la carte mère"),
        )

    within_pause, beyond_pause = link_clips_to_dialogs((two_halves(9.7), two_halves(20.0)), _c3po_dialog_lines())
    (with_longer_setting,) = link_clips_to_dialogs(
        (two_halves(20.0),), _c3po_dialog_lines(), settings=MatchingSettings(partial_take_largest_pause_seconds=30.0)
    )

    assert [marks.kind for marks in within_pause.clip_marks] == [TakeKind.GOOD]
    assert len(beyond_pause.segments) == 2
    assert len(with_longer_setting.segments) == 1


def test_parts_said_around_a_director_cue_are_each_a_good_take_of_their_part():
    recording = _timed_transcript(
        (10.0, 11.0, "Non R2, il n'y a pas de télé ici"),
        (12.0, 13.0, "Continue."),
        (14.0, 15.0, "et cesse de draguer la carte mère"),
    )
    director_apart = with_voice_as_outtakes(with_clip_voices(recording, (1, 2, 1)), 2, True)

    (linked,) = link_clips_to_dialogs((director_apart,), _c3po_dialog_lines())

    # Never one clip over the director's cue: each half is a good take of its part of the dialog.
    assert [segment.text for segment in linked.segments] == [segment.text for segment in recording.segments]
    assert [marks.kind for marks in (linked.clip_marks[0], linked.clip_marks[2])] == [TakeKind.GOOD, TakeKind.GOOD]
    assert [linked.clip_marks[0].link.part, linked.clip_marks[2].link.part] == [(0, 9), (10, 16)]


def test_a_good_take_is_never_joined_to_a_part_a_long_pause_after_it():
    (linked,) = link_clips_to_dialogs(
        (
            _timed_transcript(
                (10.0, 13.0, "Non R2, il n'y a pas de télé ici, et cesse de draguer la carte"),
                (16.0, 17.0, "mère"),
            ),
        ),
        _c3po_dialog_lines(),
    )
    assert len(linked.segments) == 2
    assert linked.clip_marks[0].kind == TakeKind.GOOD


def test_the_characters_of_a_rush_are_the_speakers_of_its_linked_clips():
    dialog_lines = _dialog_lines()  # JOE, NELI, JOE, NELI, JOE
    links = [ClipLink(dialog_lines[index].line_index, dialog_lines[index].text) for index in (1, 0, 3, 3)]
    transcript = _transcript(
        "a", "b", "c", "d", "e", clip_marks=tuple(ClipMarks(link) for link in links) + (ClipMarks(),)
    )

    assert count_takes_by_speaker(transcript, dialog_lines) == [("NELI", 3), ("JOE", 1)]
    assert count_takes_by_speaker(_transcript("a"), dialog_lines) == []
    nelis = [replace(line, speakers=("NELI", "JOE")) if line.speaker == "NELI" else line for line in dialog_lines]
    assert count_takes_by_character(transcript, tuple(nelis)) == [("JOE", 4), ("NELI", 3)]  # split by the user
    voiced = with_clip_voices(transcript, (1, 2, 1, 1, 2))
    assert count_takes_by_speaker(voiced, dialog_lines, voice=1) == [("NELI", 3)]
    assert count_takes_by_speaker(voiced, dialog_lines, voice=2) == [("JOE", 1)]
    assert list_take_rows(voiced, dialog_lines, "NELI") == [0, 2, 3]
    assert list_take_rows(voiced, dialog_lines, "JOE", voice=1) == []
    assert list_take_rows(with_voice_as_outtakes(voiced, 1, True), dialog_lines, "NELI") == []


def test_the_outtakes_of_a_director_giving_the_cues_are_never_takes():
    """The director (voice 2) reads NELI's lines to the actor playing JOE (voice 1)."""
    dialog_lines = _dialog_lines()  # JOE, NELI, JOE, NELI, JOE
    recording = _transcript(
        "Hello all.",
        "Par ici, vite ! La porte est fermée.",  # the director's cue
        "Hello all.",
        "Attends-moi, je ne vois rien du tout.",  # the director's cue
        "Hello all. On y va maintenant.",
    )
    voiced = with_clip_voices(recording, (1, 2, 1, 2, 1))
    (linked_with_director,) = link_clips_to_dialogs((voiced,), dialog_lines)
    assert count_takes_by_speaker(linked_with_director, dialog_lines) == [("JOE", 3), ("NELI", 2)]

    (linked,) = link_clips_to_dialogs((with_voice_as_outtakes(linked_with_director, 2, True),), dialog_lines)

    assert _linked_texts(linked, dialog_lines) == [
        "Hello all.",
        None,
        "Hello all.",
        None,
        "Hello all. On y va maintenant.",
    ]
    assert [marks.line_index for marks in (linked.clip_marks[0].link, linked.clip_marks[2].link)] == [
        dialog_lines[0].line_index,
        dialog_lines[2].line_index,  # each in its place: the cue between them moved the recording on
    ]
    assert linked.clip_marks[1].kind is None
    assert count_takes_by_speaker(linked, dialog_lines) == [("JOE", 3)]
    assert all(
        rush_row not in (1, 3)
        for takes in list_takes_by_dialog((linked,), dialog_lines).values()
        for _rush, rush_row in takes
    )
    assert find_similar_clips(dialog_lines[1], (linked,)) == []


def test_an_outtake_keeps_the_users_marks_for_when_its_voice_plays_again():
    dialog_lines = _dialog_lines()
    users_link = ClipLink(dialog_lines[1].line_index, dialog_lines[1].text)
    marked = _transcript("Par ici, vite !", clip_marks=(ClipMarks(users_link, is_link_set_by_user=True, voice=2),))

    (linked,) = link_clips_to_dialogs((with_voice_as_outtakes(marked, 2, True),), dialog_lines)

    assert linked.clip_marks[0].link == users_link
    assert count_takes_by_speaker(linked, dialog_lines) == []


def test_clips_of_two_voices_are_never_joined():
    dialog_lines = _dialog_lines()
    segments = (SubtitleSegment(1.0, 2.0, "Par ici, vite !"), SubtitleSegment(2.3, 3.5, "La porte est fermée."))
    one_voice = RushTranscript("/rushes/take.wav", "fr", 1, 1, segments)

    (joined,) = link_clips_to_dialogs((with_clip_voices(one_voice, (1, 1)),), dialog_lines)
    (apart,) = link_clips_to_dialogs((with_clip_voices(one_voice, (1, 2)),), dialog_lines)

    assert len(joined.segments) == 1
    assert len(apart.segments) == 2


def test_a_blooper_is_never_a_take_and_a_director_line_kinded_good_is_one():
    dialog_lines = _dialog_lines()  # JOE, NELI, JOE, NELI, JOE
    recording = with_clip_voices(_transcript("Hello all.", "Par ici, vite ! La porte est fermée."), (1, 2))
    director_apart = with_voice_as_outtakes(recording, 2, True)

    (with_blooper,) = link_clips_to_dialogs((with_clip_kind(director_apart, 0, TakeKind.BLOOPER),), dialog_lines)
    assert with_blooper.clip_marks[0].link is None
    assert count_takes_by_speaker(with_blooper, dialog_lines) == []

    (director_plays,) = link_clips_to_dialogs((with_clip_kind(director_apart, 1, TakeKind.GOOD),), dialog_lines)
    assert director_plays.clip_marks[1].link.line_index == dialog_lines[1].line_index
    assert count_takes_by_speaker(director_plays, dialog_lines) == [("JOE", 1), ("NELI", 1)]


# A script where LEIA has 8 dialogs: a rush of JOE with one of them has her by mistake.
COHERENCE_SCRIPT = [ScriptElement(ScriptElementType.SCENE, "SCÈNE 1")]
for leia_line in range(8):
    COHERENCE_SCRIPT += [
        ScriptElement(ScriptElementType.CHARACTER, "JOE"),
        ScriptElement(ScriptElementType.DIALOG, f"Joe parle de la porte numéro {leia_line} maintenant."),
        ScriptElement(ScriptElementType.CHARACTER, "LEIA"),
        ScriptElement(ScriptElementType.DIALOG, f"Leia répond au sujet du vaisseau {leia_line} ce soir."),
    ]


def _coherence_dialog_lines():
    return list_dialog_lines(analyze_script_elements(COHERENCE_SCRIPT, Path("episode.fountain")))


def _joes_rush(*extra_texts):
    joe_texts = [f"Joe parle de la porte numéro {joe_line} maintenant." for joe_line in range(8)]
    return _transcript(*joe_texts, *extra_texts)


def test_a_character_barely_covered_in_a_rush_is_an_outtake_not_a_take():
    dialog_lines = _coherence_dialog_lines()

    (linked,) = link_clips_to_dialogs((_joes_rush("Leia répond au sujet du vaisseau 3 ce soir."),), dialog_lines)

    leia_marks = linked.clip_marks[8]
    assert leia_marks.kind == TakeKind.OUTTAKE and not leia_marks.is_kind_set_by_user  # automatic
    assert leia_marks.link is not None  # kept, hidden: why it is an outtake
    assert count_takes_by_speaker(linked, dialog_lines) == [("JOE", 8)]
    coverage = measure_dialog_coverage(linked, dialog_lines)[(None, "LEIA")]  # no voices yet: the whole rush
    assert (coverage.covered, coverage.total, coverage.is_stray()) == (1, 8, True)
    assert link_clips_to_dialogs((linked,), dialog_lines) == (linked,)  # decided again: the same


def test_a_character_covered_by_a_quarter_of_its_dialogs_or_the_voices_main_one_stays():
    dialog_lines = _coherence_dialog_lines()
    leia_texts = [f"Leia répond au sujet du vaisseau {leia_line} ce soir." for leia_line in (1, 4)]
    (two_of_eight,) = link_clips_to_dialogs((_joes_rush(*leia_texts),), dialog_lines)
    assert count_takes_by_speaker(two_of_eight, dialog_lines) == [("JOE", 8), ("LEIA", 2)]  # 25 %: recorded

    (one_of_three,) = link_clips_to_dialogs(
        (_transcript("Hello all.", "Hello all. On y va maintenant."),), _dialog_lines()
    )
    # JOE, 2 of his 3 dialogs, is the voice's main character: never excluded by the counts
    assert [marks.kind for marks in one_of_three.clip_marks] == [TakeKind.GOOD, TakeKind.GOOD]


def test_the_coverage_is_counted_per_voice_and_the_users_marks_win():
    dialog_lines = _coherence_dialog_lines()
    leia_line = "Leia répond au sujet du vaisseau 3 ce soir."
    two_voices = with_clip_voices(_joes_rush(leia_line), (1,) * 8 + (2,))  # voice 2: one LEIA line…
    (linked,) = link_clips_to_dialogs((two_voices,), dialog_lines)
    assert linked.clip_marks[8].kind == TakeKind.OUTTAKE  # …of her 8: still not recorded here

    (kept,) = link_clips_to_dialogs((with_clip_kind(linked, 8, TakeKind.GOOD),), dialog_lines)
    assert kept.clip_marks[8].kind == TakeKind.GOOD
    assert count_takes_by_speaker(kept, dialog_lines) == [("JOE", 8), ("LEIA", 1)]


SOUND_ALIKE_DIALOGS = (
    DialogLine(2, "LUC", "SCÈNE 1", "C'est loin ça, faudra passer en Hyper espace."),
    DialogLine(4, "LUC", "SCÈNE 1", "Trois jedis."),
    DialogLine(6, "LUC", "SCÈNE 1", "Oui."),
)


def test_a_take_said_with_another_diction_is_a_good_take_not_an_improvisation():
    rush = _transcript("C'est loin ça, faudrait passer en hyperspace.", "Trois jedi.")

    (linked,) = detect_improvisations(link_clips_to_dialogs((rush,), SOUND_ALIKE_DIALOGS), SOUND_ALIKE_DIALOGS)

    assert [marks.kind for marks in linked.clip_marks] == [TakeKind.GOOD, TakeKind.GOOD]
    assert _linked_texts(linked, SOUND_ALIKE_DIALOGS) == [SOUND_ALIKE_DIALOGS[0].text, SOUND_ALIKE_DIALOGS[1].text]


def test_words_said_the_same_but_written_otherwise_are_a_good_take():
    dialog_lines = (DialogLine(2, "OBIWAN", "SCÈNE 1", "Et bien… R2 ! Vient ici !"),)
    (linked,) = link_clips_to_dialogs((_transcript("Eh bien, R2, viens ici."),), dialog_lines)
    assert linked.clip_marks[0].kind == TakeKind.GOOD


def test_the_said_alike_threshold_is_a_setting():
    rush = _transcript("C'est loin ça, faudrait passer en hyperspace.")  # letters 0.97 alike
    strict = MatchingSettings(said_alike_letter_similarity=0.99)

    (default_linked,) = link_clips_to_dialogs((rush,), SOUND_ALIKE_DIALOGS)
    (strict_linked,) = link_clips_to_dialogs((rush,), SOUND_ALIKE_DIALOGS, settings=strict)

    assert default_linked.clip_marks[0].kind == TakeKind.GOOD
    assert strict_linked.clip_marks[0].kind != TakeKind.GOOD


def test_short_different_words_are_not_said_alike():
    (linked,) = link_clips_to_dialogs((_transcript("Ouais."),), SOUND_ALIKE_DIALOGS[2:])
    assert linked.clip_marks[0].link is None


def test_the_similarity_counts_the_letters_only_for_a_clip_said_alike():
    assert measure_similarity("Trois jedi.", "Trois jedis.") > 0.9  # 0.5 in words
    assert measure_similarity("Trois jedis !", "Trois jedis.") == 1.0
    assert measure_similarity("Ouais.", "Oui.") == 0.0  # no common word, letters not alike enough


def _speakers_of(transcript, dialog_lines):
    speakers = {dialog_line.line_index: dialog_line.speaker for dialog_line in dialog_lines}
    return [speakers[marks.link.line_index] if marks.link else None for marks in transcript.clip_marks]


def test_a_single_dialog_of_another_character_in_a_voice_is_relinked_to_the_voices_character():
    rush = _transcript(LUCS_TAKES[0], "Et maintenant", LUCS_TAKES[1])

    (linked,) = link_clips_to_dialogs((rush,), EXCLUSION_DIALOGS)

    assert _speakers_of(linked, EXCLUSION_DIALOGS) == ["LUC", "LUC", "LUC"]
    assert _linked_texts(linked, EXCLUSION_DIALOGS)[1] == "Et maintenant ? Où va-t'on ce soir ?"
    (kind_by_user,) = link_clips_to_dialogs((with_clip_kind(rush, 1, TakeKind.GOOD),), EXCLUSION_DIALOGS)
    assert _speakers_of(kind_by_user, EXCLUSION_DIALOGS)[1] == "LUC"  # the user's kind, the right dialog
    assert kind_by_user.clip_marks[1].kind == TakeKind.GOOD


def test_the_casting_keeps_a_character_of_the_same_actor_and_excludes_another_actors():
    leias_line = "Je pilote, tu tires sur les chasseurs."
    rush = _transcript(LUCS_TAKES[0], leias_line, LUCS_TAKES[1])

    (by_counts,) = link_clips_to_dialogs((rush,), EXCLUSION_DIALOGS)
    (same_actor,) = link_clips_to_dialogs((rush,), EXCLUSION_DIALOGS, {"LUC": "francois", "LEIA": "francois"})

    assert by_counts.clip_marks[1].kind == TakeKind.OUTTAKE  # 1 of Leia's 2 dialogs: not hers, its link kept
    assert _speakers_of(by_counts, EXCLUSION_DIALOGS)[1] == "LEIA"
    assert same_actor.clip_marks[1].kind == TakeKind.GOOD  # one actor plays both

    both_leias = _transcript(LUCS_TAKES[0], "Et maintenant ?", leias_line, LUCS_TAKES[1])
    (all_of_leia,) = link_clips_to_dialogs((both_leias,), EXCLUSION_DIALOGS)
    (other_actor,) = link_clips_to_dialogs((both_leias,), EXCLUSION_DIALOGS, {"LUC": "francois", "LEIA": "pomme"})
    assert [marks.kind for marks in all_of_leia.clip_marks][1:3] == [TakeKind.GOOD, TakeKind.GOOD]  # 2 of 2: hers
    assert other_actor.clip_marks[2].kind == TakeKind.OUTTAKE  # Pomme plays Leia, not this voice
    assert _linked_texts(other_actor, EXCLUSION_DIALOGS)[1] == "Et maintenant ? Où va-t'on ce soir ?"


def test_a_word_with_a_ligature_is_one_word_and_matches_its_spelled_out_form():
    from easy_saga.core.episode.rushes.dialog_matching import measure_similarity

    assert split_words("Mon cœur, ma sœur !") == ["mon", "coeur", "ma", "soeur"]
    assert measure_similarity("mon coeur", "Mon cœur") == 1.0


_EXCHANGE_DIALOGS = (
    DialogLine(
        2, "Joe", "", "Hello Frank. I'm so happy to be here. Are you ready to give me one of your famous whisky?"
    ),
    DialogLine(4, "Frank", "", "Hi. Good to see you Joe."),
    DialogLine(6, "Joe", "", "Then pour me a glass, old friend."),
)


def _exchange_recording(*voiced_texts: tuple[int, str]) -> RushTranscript:
    """Clips 2 s long, 0.5 s apart, with their voices."""
    segments = tuple(
        SubtitleSegment(row * 2.5, row * 2.5 + 2.0, text) for row, (_voice, text) in enumerate(voiced_texts)
    )
    recording = RushTranscript("/rushes/joe_and_frank.wav", "en", 1, 1, segments)
    return with_clip_voices(recording, tuple(voice for voice, _text in voiced_texts))


def _links(linked: RushTranscript) -> list[tuple[TakeKind | None, int | None, tuple[int, int] | None]]:
    return [
        (marks.kind, marks.link.line_index if marks.link else None, marks.link.part if marks.link else None)
        for marks in linked.clip_marks
    ]


def test_an_exchange_said_in_parts_links_each_part_to_its_dialog():
    recording = _exchange_recording(
        (1, "Hello Frank."),
        (2, "Hi."),
        (1, "I'm so happy to be here."),
        (2, "Good to see you Joe."),
        (1, "Are you ready to give me one of your famous whisky?"),
        (1, "Then pour me a glass, old friend."),
    )

    (linked,) = link_clips_to_dialogs((recording,), _EXCHANGE_DIALOGS)

    assert _links(linked) == [
        (TakeKind.GOOD, 2, (0, 1)),
        (TakeKind.GOOD, 4, (0, 0)),  # one word: its voice plays Frank, and it is where Frank speaks next
        (TakeKind.GOOD, 2, (2, 8)),
        (TakeKind.GOOD, 4, (1, 5)),
        (TakeKind.GOOD, 2, (9, 19)),
        (TakeKind.GOOD, 6, None),
    ]
    assert [segment.text for segment in linked.segments] == [segment.text for segment in recording.segments]


def test_a_one_word_part_without_a_known_voice_is_not_a_take():
    recording = _exchange_recording((1, "Hello Frank."), (1, "Hi."))

    (linked,) = link_clips_to_dialogs((recording,), _EXCHANGE_DIALOGS)

    assert _links(linked)[1] == (None, None, None)


def test_a_retake_of_a_part_is_another_take_of_that_part():
    recording = _exchange_recording(
        (1, "Hello Frank."), (1, "I'm so happy to be"), (1, "I'm so happy to be here."), (1, "Are you ready?")
    )

    (linked,) = link_clips_to_dialogs((recording,), _EXCHANGE_DIALOGS)

    assert _links(linked)[:3] == [
        (TakeKind.GOOD, 2, (0, 1)),
        (TakeKind.BAD, 2, (2, 7)),  # stopped in the sentence
        (TakeKind.GOOD, 2, (2, 8)),
    ]
