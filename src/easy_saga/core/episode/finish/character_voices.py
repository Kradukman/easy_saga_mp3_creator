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
from easy_saga.core.common.configuration.sections import AlignmentRules, FinishVoiceRules
from easy_saga.core.common.vectors import normalize
from easy_saga.core.episode.finish.dialog_exchanges import ExchangePart, PartChooser, choose_most_alike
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


def build_voice_part_chooser(
    signatures: numpy.ndarray,
    dialog_speakers: Sequence[str],
    character_voices: CharacterVoices,
    actor_ids_by_speaker: Mapping[str, str],
    voice_rules: FinishVoiceRules,
    alignment_rules: AlignmentRules,
) -> PartChooser:
    """How a line's part is chosen with the voices (`dialog_exchanges.find_exchange_parts`): between parts of
    different characters about as alike (`exchange_tie_margin`), the one of the line's voice; a part too short to be
    sure of alone ("Hi"), only when the line's voice is its character's (among every known voice)."""

    def choose(segment_index: int, candidates: list[ExchangePart]) -> ExchangePart | None:
        signature = signatures[segment_index]
        best = choose_most_alike(candidates, alignment_rules)
        if best is None:
            heard_speaker = pick_speaker(
                signature, list(character_voices), character_voices, actor_ids_by_speaker, voice_rules
            )
            short_parts = [
                candidate for candidate in candidates if dialog_speakers[candidate.dialog_index] == heard_speaker
            ]
            return max(short_parts, key=lambda candidate: candidate.part.similarity, default=None)
        rivals = [
            candidate
            for candidate in candidates
            if candidate.part.word_count >= alignment_rules.part_shortest_words
            and dialog_speakers[candidate.dialog_index] != dialog_speakers[best.dialog_index]
            and best.part.similarity - candidate.part.similarity <= alignment_rules.exchange_tie_margin
        ]
        if not rivals:
            return best
        speakers = [dialog_speakers[candidate.dialog_index] for candidate in (best, *rivals)]
        heard_speaker = pick_speaker(signature, speakers, character_voices, actor_ids_by_speaker, voice_rules)
        chosen = [
            candidate for candidate in (best, *rivals) if dialog_speakers[candidate.dialog_index] == heard_speaker
        ]
        return max(chosen, key=lambda candidate: candidate.part.similarity, default=best)

    return choose


def find_line_speakers(
    aligned_lines: Sequence[AlignedLine],
    voices: HeardVoices,
    character_voices: CharacterVoices,
    actor_ids_by_speaker: Mapping[str, str],
    rules: FinishVoiceRules,
) -> dict[int, str]:
    """The character each line not in the script is said by, from its voice (by heard line; none when unsure)."""
    speakers = {}
    for line in aligned_lines:
        if line.status is not AlignmentStatus.ADDED:
            continue
        segment_index = line.segment_indexes[0]
        speaker = pick_speaker(
            voices.signatures[segment_index], list(character_voices), character_voices, actor_ids_by_speaker, rules
        )
        if speaker is not None:
            speakers[segment_index] = speaker
    return speakers
