"""The takes of a dialog said in parts, grouped for the montage: the takes of the whole dialog, then a group per part.

A dialog's parts (Joe's speech said between Frank's lines, or sentence by sentence) are placed one after the other in
its slot; the takes of the same part (overlapping spans: a retake, a stopped attempt) are alternatives, stacked on the
tracks like the takes of a dialog. The takes of the whole dialog start with the first part.
"""

from collections.abc import Mapping

from easy_saga.core.episode.rushes.dialog_takes import ClipPlace
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript


def group_takes_by_part(
    clip_places: list[ClipPlace], transcripts_by_path: Mapping[str, RushTranscript]
) -> tuple[list[ClipPlace], list[list[ClipPlace]]]:
    """(the takes of the whole dialog, the takes of each part in the dialog's order), each in recording order."""
    whole_takes: list[ClipPlace] = []
    part_takes: list[tuple[tuple[int, int], int, ClipPlace]] = []
    for recording_order, (rush_path, row) in enumerate(clip_places):
        part = transcripts_by_path[rush_path].clip_marks[row].link.part
        if part is None:
            whole_takes.append((rush_path, row))
        else:
            part_takes.append((part, recording_order, (rush_path, row)))
    groups: list[list[ClipPlace]] = []
    group_last_word = -1
    for (first_word, last_word), _order, clip_place in sorted(part_takes):
        if groups and first_word <= group_last_word:  # the same part again
            groups[-1].append(clip_place)
            group_last_word = max(group_last_word, last_word)
        else:
            groups.append([clip_place])
            group_last_word = last_word
    return whole_takes, [sorted(group, key=clip_places.index) for group in groups]
