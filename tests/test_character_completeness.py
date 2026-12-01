"""A character's dialogs recorded in the episode's rushes, and those still missing."""

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.character_completeness import CharacterCompleteness, measure_completeness
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, RushTranscript, TakeKind

DIALOG_LINES = tuple(
    DialogLine(line_index, speaker, "SCÈNE 1", f"Réplique {line_index}")
    for line_index, speaker in enumerate(["LUC", "HAN", "LUC", "LUC", "HAN", "LUC"])
)


def _rush(rush_path, *linked_lines, kind=TakeKind.GOOD, outtake_voices=frozenset()):
    """A rush whose clips are takes of these dialogs (by line index)."""
    segments = tuple(SubtitleSegment(row, row + 0.5, "…") for row in range(len(linked_lines)))
    clip_marks = tuple(
        ClipMarks(ClipLink(line_index, f"Réplique {line_index}"), kind, voice=1) for line_index in linked_lines
    )
    return RushTranscript(rush_path, "fr", 1, 1, segments, clip_marks, outtake_voices)


def test_takes_of_every_rush_count_and_the_missing_dialogs_are_listed_in_order():
    first_rush = _rush("/rushes/a.wav", 0, 2)
    second_rush = _rush("/rushes/b.wav", 2, 5, kind=TakeKind.BAD)  # a bad take counts as recorded

    (luc, han) = measure_completeness((first_rush, second_rush), DIALOG_LINES, ["LUC", "HAN"])

    assert (luc.recorded_count, luc.total, luc.percent) == (3, 4, 75)
    assert [dialog_line.line_index for dialog_line in luc.missing] == [3]
    assert (han.recorded_count, han.percent) == (0, 0)
    assert [dialog_line.line_index for dialog_line in han.missing] == [1, 4]


def test_outtakes_are_not_takes():
    set_aside = _rush("/rushes/a.wav", 0, 2, 3, 5, outtake_voices=frozenset({1}))
    excluded = _rush("/rushes/b.wav", 0, kind=TakeKind.OUTTAKE)  # a character its voice cannot be playing

    (luc,) = measure_completeness((set_aside, excluded), DIALOG_LINES, ["LUC"])

    assert luc.percent == 0


def test_a_percent_is_rounded_down_so_100_means_nothing_is_missing():
    assert CharacterCompleteness("LUC", 199, DIALOG_LINES[:1]).percent == 99
    assert CharacterCompleteness("LUC", 4, ()).percent == 100


def test_a_dialog_split_between_characters_counts_for_each():
    shared_lines = (*DIALOG_LINES, DialogLine(6, "LUC, HAN", "SCÈNE 1", "Réplique 6", ("LUC", "HAN")))

    (luc, han) = measure_completeness((_rush("/rushes/a.wav", 6),), shared_lines, ["LUC", "HAN"])

    assert (luc.recorded_count, luc.total, han.recorded_count, han.total) == (1, 5, 1, 3)
