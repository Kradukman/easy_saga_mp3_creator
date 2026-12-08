"""Which character speaks a line of the finished episode, from its voice.

Each character's voice is learnt from the episode itself: the mean signature of its lines linked to the script with
confidence (likeness ≥ `centroid_smallest_similarity`, at least `centroid_shortest_seconds` long, at least
`centroid_least_lines` of them). Then a line's speaker is the character whose voice is the closest, when close enough
(`pick_smallest_similarity`) and clearly closer than the next one (`pick_margin`). Two characters played by the same
actor have the same voice: the voice never decides between them (the text does).
"""

from collections.abc import Mapping, Sequence

import numpy

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.common.configuration.sections import FinishVoiceRules
from easy_saga.core.common.vectors import normalize
from easy_saga.core.episode.finish.finish_script_items import FinishScriptItem
from easy_saga.core.episode.finish.heard_voices import HeardVoices
from easy_saga.core.episode.finish.transcript_alignment import AlignedLine, AlignmentStatus

CharacterVoices = dict[str, numpy.ndarray]  # character → its mean voice signature (unit vector)


def build_character_voices(
    aligned_lines: Sequence[AlignedLine],
    items: Sequence[FinishScriptItem],
    segments: Sequence[SubtitleSegment],
    voices: HeardVoices,
    rules: FinishVoiceRules,
) -> CharacterVoices:
    """Each character's voice, from its lines linked in order with confidence (characters of a group line left out)."""
    items_by_order = {item.order: item for item in items}
    signatures_by_speaker: dict[str, list[numpy.ndarray]] = {}
    for line in aligned_lines:
        if line.status is not AlignmentStatus.MATCHED or line.item_order is None:
            continue
        speaker = items_by_order[line.item_order].speaker
        if not speaker or "," in speaker or line.similarity < rules.centroid_smallest_similarity:
            continue
        for segment_index in line.segment_indexes:
            segment = segments[segment_index]
            if segment.end_seconds - segment.start_seconds >= rules.centroid_shortest_seconds:
                signatures_by_speaker.setdefault(speaker, []).append(voices.signatures[segment_index])
    return {
        speaker: normalize(numpy.mean(signatures, axis=0))
        for speaker, signatures in signatures_by_speaker.items()
        if len(signatures) >= rules.centroid_least_lines
    }


def pick_speaker(
    signature: numpy.ndarray,
    candidates: Sequence[str],
    character_voices: CharacterVoices,
    actor_ids_by_speaker: Mapping[str, str],
    rules: FinishVoiceRules,
) -> str | None:
    """The candidate whose voice the line has (None: no voice close enough, two too close, or one actor's two
    characters)."""
    scores = sorted(
        (
            (float(signature @ character_voices[speaker]), speaker)
            for speaker in candidates
            if speaker in character_voices
        ),
        reverse=True,
    )
    if not scores or scores[0][0] < rules.pick_smallest_similarity:
        return None
    best_speaker = scores[0][1]
    if len(scores) > 1:
        second_score, second_speaker = scores[1]
        best_actor = actor_ids_by_speaker.get(best_speaker, "")
        if best_actor and best_actor == actor_ids_by_speaker.get(second_speaker, ""):
            return None
        if scores[0][0] - second_score < rules.pick_margin:
            return None
    return best_speaker
