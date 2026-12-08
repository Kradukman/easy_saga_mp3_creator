"""The finished episode's subtitle rows: built from the analysis, checked by the user, kept through a new analysis."""

from dataclasses import replace

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.finish.final_subtitles import (
    FinalSubtitles,
    SubtitleRow,
    SubtitleStatus,
    build_subtitle_rows,
    merge_user_edits,
)
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind
from easy_saga.core.episode.finish.non_spoken_placement import PlacedSound, PlacementStatus
from easy_saga.core.episode.finish.transcript_alignment import AlignedLine, AlignmentStatus

_ITEMS = [
    FinishScriptItem(0, 10, 10, SubtitleKind.DIALOG, "Rémi", "Je cours, je vole !", "(cours) Je cours, je vole !"),
    FinishScriptItem(1, 11, 11, SubtitleKind.CHARACTER_SOUND, "Ossatueur", "", "(Cri de victoire)", "Cri de victoire"),
    FinishScriptItem(2, 12, 12, SubtitleKind.SOUND_DESIGN, "", "", "(explosion sourde)", "explosion sourde"),
    FinishScriptItem(3, 13, 13, SubtitleKind.DIALOG, "Joris", "Bravo.", "Bravo."),
]
_SEGMENTS = [
    SubtitleSegment(0.0, 2.0, "Je cours je vole !"),
    SubtitleSegment(3.0, 3.5, "Aaah !"),
    SubtitleSegment(9.0, 10.0, "Coucou les amis."),
]


def _build_rows() -> tuple[SubtitleRow, ...]:
    aligned = [
        AlignedLine(AlignmentStatus.MATCHED, 0, (0,), 0.0, 2.0, 0.9, "Je cours je vole !"),
        AlignedLine(AlignmentStatus.ADDED, None, (1,), 3.0, 3.5, heard_text="Aaah !"),
        AlignedLine(AlignmentStatus.ADDED, None, (2,), 9.0, 10.0, heard_text="Coucou les amis."),
        AlignedLine(AlignmentStatus.REMOVED, 3, (), 10.0, 10.0),
    ]
    placed = [
        PlacedSound(1, 3.0, 3.5, PlacementStatus.HEARD, segment_index=1),
        PlacedSound(2, 5.0, 5.0, PlacementStatus.GUESSED),
    ]
    return build_subtitle_rows(_ITEMS, aligned, placed, _SEGMENTS)


def test_rows_show_the_script_text_with_the_speaker_and_the_heard_text_when_not_in_the_script():
    rows = _build_rows()

    assert [(row.status, row.build_shown_text()) for row in rows] == [
        (SubtitleStatus.MATCHED, "Rémi: (cours) Je cours, je vole !"),
        (SubtitleStatus.SOUND_HEARD, "Ossatueur: (Cri de victoire)"),
        (SubtitleStatus.SOUND_GUESSED, "(explosion sourde)"),
        (SubtitleStatus.ADDED, "Coucou les amis."),
        (SubtitleStatus.REMOVED, "Joris: Bravo."),
    ]
    assert rows[1].heard_text == "Aaah !"  # the cry is no longer an added line


def test_unsure_rows_must_be_checked_before_the_srt_is_saved():
    subtitles = FinalSubtitles(_build_rows())
    every_kind = frozenset(SubtitleKind)

    assert subtitles.list_rows_to_check(every_kind) == [2, 3]  # the guessed sound, the added line; never the cut one
    assert not subtitles.is_validated(every_kind)
    assert subtitles.list_rows_to_check(frozenset({SubtitleKind.CHARACTER_SOUND})) == []
    checked = FinalSubtitles(tuple(replace(row, is_checked=True) for row in subtitles.rows))
    assert checked.is_validated(every_kind)


def test_a_new_analysis_keeps_the_users_edits_and_checks():
    previous_rows = list(_build_rows())
    previous_rows[0] = replace(previous_rows[0], text="Je cours !", is_edited=True)
    previous_rows[2] = replace(previous_rows[2], is_checked=True)
    own_row = SubtitleRow(20.0, 21.0, SubtitleKind.DIALOG, SubtitleStatus.ADDED, "Rémi", "Merci.", is_edited=True)

    merged = merge_user_edits([*previous_rows, own_row], _build_rows())

    assert merged[0].text == "Je cours !"
    assert merged[2].is_checked
    assert merged[-1] == own_row
    assert len(merged) == len(previous_rows) + 1


_SERVER = FinishScriptItem(
    5, 20, 20, SubtitleKind.DIALOG, "SERVEUR", "Pas de chichis ! Suivant ! Hop, voilà pour toi.",
    "Pas de chichis ! Suivant ! (voit Karen) Hop, voilà pour toi.",
)  # fmt: skip


def _part_row(segment_index: int, part: tuple[int, int]) -> SubtitleRow:
    line = AlignedLine(AlignmentStatus.MATCHED, 5, (segment_index,), segment_index, segment_index + 1, 0.9, "…", part)
    (row,) = build_subtitle_rows([_SERVER], [line], [], [SubtitleSegment(0.0, 1.0, "…")] * 3)
    return row


def test_a_part_row_shows_its_words_and_the_indications_inside_them():
    first, last = _part_row(0, (0, 2)), _part_row(2, (4, 7))

    assert first.build_shown_text() == "SERVEUR: Pas de chichis"
    assert _part_row(1, (3, 7)).text == "Suivant ! (voit Karen) Hop, voilà pour toi."
    assert (last.text, last.script_part) == ("Hop, voilà pour toi.", (4, 7))


def test_the_users_edit_of_one_part_stays_on_that_part():
    first, last = _part_row(0, (0, 2)), _part_row(2, (4, 7))
    edited_first = replace(first, text="Pas de chichis !", is_edited=True)

    merged = merge_user_edits([edited_first, last], [first, last])

    assert [row.text for row in merged] == ["Pas de chichis !", "Hop, voilà pour toi."]


def test_a_variation_shows_the_words_heard_by_the_dialog_s_character_and_needs_no_check():
    line = AlignedLine(AlignmentStatus.VARIED, 0, (0,), 0.0, 2.0, 0.33, "J'arrive madame, je fonce !")
    (row,) = build_subtitle_rows(_ITEMS[:1], [line], [], [SubtitleSegment(0.0, 2.0, "J'arrive madame, je fonce !")])

    assert (row.status, row.build_shown_text()) == (SubtitleStatus.VARIED, "Rémi: J'arrive madame, je fonce !")
    assert row.script_line_index == 10 and row.is_checked  # never blocks the SRT
    assert FinalSubtitles((row,)).is_validated(frozenset(SubtitleKind))
