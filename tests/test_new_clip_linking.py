"""A new clip linked between its neighbours' dialogs, and the lines that seem to be one take."""

from dataclasses import replace

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.dialog_matching import link_clips_to_dialogs
from easy_saga.core.episode.rushes.new_clip_linking import (
    SplitTake,
    find_split_takes,
    link_new_clip,
    list_possible_takes,
)
from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    ClipMarks,
    RushTranscript,
    TakeKind,
    with_clip_voices,
    with_segments_joined,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

DIALOGS = (
    DialogLine(2, "LUC", "SCÈNE 1", "Tu viens avec moi sur la planète rouge ?"),
    DialogLine(4, "LUC", "SCÈNE 1", "Et maintenant ? Où va-t'on ?"),
    DialogLine(6, "LUC", "SCÈNE 1", "Il faut réparer le vaisseau avant demain."),
    DialogLine(8, "LUC", "SCÈNE 2", "Où va-t'on ?"),  # far away: a better match, outside the window
)


def _transcript(*timed_texts):
    segments = tuple(SubtitleSegment(start, end, text) for start, end, text in timed_texts)
    return RushTranscript("/rushes/luc.wav", "fr", 1, 1, segments, ())


def _luc_rush():
    """Luc says his second dialog in two lines, with other words in the second one."""
    return _transcript(
        (0.0, 3.0, "Tu viens avec moi sur la planète rouge ?"),
        (5.0, 8.4, "Et maintenant"),
        (9.1, 10.1, "Où est-ce qu'on va ?"),
        (13.0, 16.0, "Il faut réparer le vaisseau avant demain."),
    )


def test_the_lines_of_a_reworded_dialog_seem_to_be_one_take():
    (linked,) = link_clips_to_dialogs((_luc_rush(),), DIALOGS)

    (split_take,) = find_split_takes(linked, DIALOGS)

    assert (split_take.first_row, split_take.last_row) == (1, 2)
    assert split_take.dialog_line == DIALOGS[1]
    assert 0.5 <= split_take.similarity < 0.7


def test_lines_of_two_voices_or_far_apart_are_not_one_take():
    (linked,) = link_clips_to_dialogs((_luc_rush(),), DIALOGS)
    two_voices = with_clip_voices(linked, (1, 1, 2, 1))
    assert find_split_takes(two_voices, DIALOGS) == []

    far_apart = _transcript(
        (0.0, 3.0, "Tu viens avec moi sur la planète rouge ?"),
        (5.0, 8.4, "Et maintenant"),
        (12.0, 13.0, "Où est-ce qu'on va ?"),  # 3.6 s later: another take, not the end of this one
        (16.0, 19.0, "Il faut réparer le vaisseau avant demain."),
    )
    (linked_far_apart,) = link_clips_to_dialogs((far_apart,), DIALOGS)
    assert find_split_takes(linked_far_apart, DIALOGS) == []


def test_a_new_clip_is_linked_to_a_dialog_between_its_neighbours_takes():
    (linked,) = link_clips_to_dialogs((_luc_rush(),), DIALOGS)
    joined = with_segments_joined(linked, 1, 2)
    rush_with_part_of_a_dialog = _transcript(
        (0.0, 3.0, "Tu viens avec moi sur la planète rouge ?"),
        (5.0, 7.0, "Où va-t'on ?"),
        (13.0, 16.0, "Il faut réparer le vaisseau avant demain."),
    )
    (linked_part,) = link_clips_to_dialogs((rush_with_part_of_a_dialog,), DIALOGS)
    new_marks = linked_part.clip_marks[:1] + (ClipMarks(),) + linked_part.clip_marks[2:]
    unlinked_part = replace(linked_part, clip_marks=new_marks)  # the same clip, as a new one (no marks)

    relinked_part = link_new_clip(unlinked_part, 1, DIALOGS)

    assert link_new_clip(joined, 1, DIALOGS).clip_marks[1].link is None  # reworded: for the user to link
    assert relinked_part.clip_marks[1].link.line_index == 4  # between dialogs 2 and 6, not the far dialog 8
    assert relinked_part.clip_marks[1].kind == TakeKind.BAD


def test_a_new_clip_is_never_linked_to_a_character_its_voice_cannot_play():
    leias_dialogs = DIALOGS[:2] + (DialogLine(5, "LEIA", "SCÈNE 1", "Où va-t'on ?"),) + DIALOGS[2:3]
    rush = _transcript(
        (0.0, 3.0, "Tu viens avec moi sur la planète rouge ?"),
        (5.0, 7.0, "Où va-t'on ?"),  # Leia's whole dialog, and a part of Luc's
        (13.0, 16.0, "Il faut réparer le vaisseau avant demain."),
    )
    (linked,) = link_clips_to_dialogs((rush,), leias_dialogs)
    as_new = replace(linked, clip_marks=linked.clip_marks[:1] + (ClipMarks(),) + linked.clip_marks[2:])

    assert link_new_clip(as_new, 1, leias_dialogs).clip_marks[1].link.line_index == 5  # Leia's, alike
    luc_only = link_new_clip(as_new, 1, leias_dialogs, frozenset({"LEIA"}))
    assert luc_only.clip_marks[1].link.line_index == 4  # Luc's, as a bad take


def test_the_possible_takes_of_a_dialog_are_single_clips_and_lines_to_join_best_first():
    (linked,) = link_clips_to_dialogs((_luc_rush(),), DIALOGS)
    split_takes = {linked.rush_path: find_split_takes(linked, DIALOGS)}
    unlinked = replace(linked, clip_marks=linked.clip_marks[:1] + (ClipMarks(), ClipMarks()) + linked.clip_marks[3:])

    possible_takes = list_possible_takes(DIALOGS[1], (unlinked,), split_takes, DIALOGS)

    assert [(take.first_row, take.last_row) for take in possible_takes] == [(1, 2), (1, 1)]
    assert possible_takes[0].similarity > possible_takes[1].similarity
    assert list_possible_takes(DIALOGS[0], (unlinked,), split_takes, DIALOGS) == []  # its take is not offered again


def test_a_clip_linked_to_another_characters_dialog_is_not_a_possible_take():
    """Tasheman 8: Leia's missing dialogs proposed Josephe's takes (close words)."""
    dialogs = (
        DialogLine(2, "JOSEPHE", "SCÈNE 1", "Il faut réparer le vaisseau avant demain."),
        DialogLine(4, "LEIA", "SCÈNE 1", "Il faut réparer le vaisseau demain."),
        DialogLine(6, "LEIA", "SCÈNE 1", "Il faut réparer ce vaisseau avant demain matin."),
    )
    rush = _transcript((0.0, 3.0, "Il faut réparer le vaisseau avant demain."))

    def linked_to(line_index):
        link = ClipLink(line_index, next(d.text for d in dialogs if d.line_index == line_index))
        return replace(rush, clip_marks=(ClipMarks(link, TakeKind.GOOD),))

    def proposed(transcript):
        return list_possible_takes(dialogs[1], (transcript,), {}, dialogs)

    assert proposed(linked_to(2)) == []  # Josephe's take
    assert len(proposed(replace(rush, clip_marks=(ClipMarks(),)))) == 1  # unlinked: proposed
    assert len(proposed(linked_to(6))) == 1  # another dialog of Leia: still proposed
    split_take = SplitTake(0, 0, dialogs[1], 0.6)
    assert list_possible_takes(dialogs[1], (linked_to(2),), {rush.rush_path: [split_take]}, dialogs) == []
