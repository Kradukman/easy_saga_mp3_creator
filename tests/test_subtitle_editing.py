"""The user's changes to the finished episode's subtitles: text, times, speaker, kind, checks, rows added, deleted,
joined, split, linked to the script or not."""

from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, SubtitleRow, SubtitleStatus
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem, SubtitleKind
from easy_saga.core.episode.finish.subtitle_editing import (
    can_split_row,
    with_added_row,
    with_row_linked,
    with_row_split,
    with_row_text,
    with_row_times,
    with_row_unlinked,
    with_rows_checked,
    with_rows_joined,
    with_rows_kind,
    with_rows_speaker,
    without_row,
)

_SUBTITLES = FinalSubtitles(
    (
        SubtitleRow(1.0, 3.0, SubtitleKind.DIALOG, SubtitleStatus.MATCHED, "Rémi", "Me voilà madame !", 10, "Me voilà"),
        SubtitleRow(4.0, 6.0, SubtitleKind.DIALOG, SubtitleStatus.ADDED, "", "Coucou", heard_text="Coucou",
                    is_checked=False),
        SubtitleRow(7.0, 7.0, SubtitleKind.SOUND_DESIGN, SubtitleStatus.SOUND_GUESSED, "", "(boum)", 12,
                    is_checked=False),
    )
)  # fmt: skip


def test_a_changed_row_is_edited_and_checked():
    subtitles = with_row_text(_SUBTITLES, 1, " Coucou les amis ")

    assert (subtitles.rows[1].text, subtitles.rows[1].is_edited, subtitles.rows[1].is_checked) == (
        "Coucou les amis",
        True,
        True,
    )
    assert subtitles.rows[0] == _SUBTITLES.rows[0]


def test_new_times_put_the_row_back_in_order():
    subtitles = with_row_times(_SUBTITLES, 2, 2.0, 0.5)

    assert [row.text for row in subtitles.rows] == ["(boum)", "Me voilà madame !", "Coucou"]
    assert (subtitles.rows[0].start_seconds, subtitles.rows[0].end_seconds) == (0.5, 2.0)


def test_speaker_kind_and_checks_change_on_several_rows():
    subtitles = with_rows_speaker(_SUBTITLES, [0, 1], "Joris")
    subtitles = with_rows_kind(subtitles, [2], SubtitleKind.CHARACTER_SOUND)
    subtitles = with_rows_checked(subtitles, [1, 2], True)

    assert [row.speaker for row in subtitles.rows] == ["Joris", "Joris", ""]
    assert subtitles.rows[2].kind is SubtitleKind.CHARACTER_SOUND
    assert subtitles.is_validated(frozenset(SubtitleKind))
    assert not with_rows_checked(subtitles, [0], False).rows[0].is_checked


def test_rows_are_added_deleted_joined_and_split():
    added = with_added_row(_SUBTITLES, 3.2, 3.8)
    assert (added.rows[1].status, added.rows[1].text, added.rows[1].is_edited) == (SubtitleStatus.ADDED, "", True)

    assert [row.text for row in without_row(_SUBTITLES, 1).rows] == ["Me voilà madame !", "(boum)"]

    joined = with_rows_joined(_SUBTITLES, 0)
    assert (joined.rows[0].text, joined.rows[0].end_seconds, len(joined.rows)) == ("Me voilà madame ! Coucou", 6.0, 2)

    assert can_split_row(_SUBTITLES.rows[0], 2.0) and not can_split_row(_SUBTITLES.rows[1], 5.0)
    split = with_row_split(_SUBTITLES, 0, 2.0)
    assert [(row.start_seconds, row.end_seconds, row.speaker) for row in split.rows[:2]] == [
        (1.0, 2.0, "Rémi"),
        (2.0, 3.0, "Rémi"),
    ]
    assert " ".join(row.text for row in split.rows[:2]) == "Me voilà madame !"


def test_a_row_is_linked_to_a_script_line_or_unlinked():
    item = FinishScriptItem(3, 20, 20, SubtitleKind.CHARACTER_SOUND, "Ossatueur", "", "(Cri de victoire)", "Cri")

    linked = with_row_linked(_SUBTITLES, 1, item)
    assert (linked.rows[1].status, linked.rows[1].build_shown_text(), linked.rows[1].script_line_index) == (
        SubtitleStatus.MATCHED,
        "Ossatueur: (Cri de victoire)",
        20,
    )

    unlinked = with_row_unlinked(_SUBTITLES, 0)
    assert (unlinked.rows[0].status, unlinked.rows[0].text, unlinked.rows[0].script_line_index) == (
        SubtitleStatus.ADDED,
        "Me voilà",
        None,
    )
