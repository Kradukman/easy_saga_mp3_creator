"""Voices of a rush that may be one person: the grouping can split an actor in two (a shout, another tone).

Like similar character names, every pair of voices is proposed (the user did not say "Different"), the most alike
first, with a verdict and its reason. The clue, like "they reply to each other" for names: do the two voices play
the same characters? Each voice's takes per character are compared (the cosine of the two counts, from 0: no
character in common, to 1: the same characters in the same proportions).
"""

import enum
import math
from dataclasses import dataclass
from itertools import combinations

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.sections import VoiceRules
from easy_saga.core.episode.rushes.dialog_takes import count_takes_by_speaker
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, list_voices
from easy_saga.core.episode.rushes.script_dialogs import DialogLine


class VoiceSimilarityVerdict(enum.Enum):
    """Whether two voices of a rush are the same actor, two people, or unsure."""

    SAME_ACTOR = "same_actor"
    UNSURE = "unsure"
    TWO_PEOPLE = "two_people"


@dataclass(frozen=True)
class SimilarVoicePair:
    """Two voices of a rush that may be the same person.

    Attributes:
        first_voice, second_voice: The voice with the most clips first.
        first_clip_count, second_clip_count: Their clips.
        verdict: What the pair probably is.
        likeness: How alike the characters they play are (0 to 1; 0 when a voice has no takes).
        first_speakers, second_speakers: Their characters with their takes, the most takes first (empty for a voice
            set aside, or not linked yet: its characters are not known).
    """

    first_voice: int
    first_clip_count: int
    second_voice: int
    second_clip_count: int
    verdict: VoiceSimilarityVerdict
    likeness: float
    first_speakers: tuple[tuple[str, int], ...]
    second_speakers: tuple[tuple[str, int], ...]

    def list_shared_speakers(self) -> list[str]:
        """The characters both voices play, in the first voice's order."""
        second_names = {speaker for speaker, _take_count in self.second_speakers}
        return [speaker for speaker, _take_count in self.first_speakers if speaker in second_names]


def find_similar_voice_pairs(
    transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]
) -> list[SimilarVoicePair]:
    """Every pair of the rush's voices not said different, the most alike first."""
    clip_counts = {voice: 0 for voice in list_voices(transcript)}
    for clip_marks in transcript.clip_marks:
        if clip_marks.voice is not None:
            clip_counts[clip_marks.voice] += 1
    speakers_by_voice = {voice: tuple(count_takes_by_speaker(transcript, dialog_lines, voice)) for voice in clip_counts}
    by_size = sorted(clip_counts, key=lambda voice: (-clip_counts[voice], voice))
    voice_pairs = []
    for first_voice, second_voice in combinations(by_size, 2):
        if (min(first_voice, second_voice), max(first_voice, second_voice)) in transcript.different_voice_pairs:
            continue
        first_speakers, second_speakers = speakers_by_voice[first_voice], speakers_by_voice[second_voice]
        likeness = _measure_likeness(first_speakers, second_speakers)
        voice_pairs.append(
            SimilarVoicePair(
                first_voice,
                clip_counts[first_voice],
                second_voice,
                clip_counts[second_voice],
                _get_verdict(likeness, bool(first_speakers and second_speakers)),
                likeness,
                first_speakers,
                second_speakers,
            )
        )
    return sorted(voice_pairs, key=lambda voice_pair: -voice_pair.likeness)  # stable: by size among equals


def _measure_likeness(
    first_speakers: tuple[tuple[str, int], ...], second_speakers: tuple[tuple[str, int], ...]
) -> float:
    """The cosine of the two voices' takes per character."""
    first_counts, second_counts = dict(first_speakers), dict(second_speakers)
    shared_product = sum(take_count * second_counts.get(speaker, 0) for speaker, take_count in first_counts.items())
    first_length = math.sqrt(sum(take_count**2 for take_count in first_counts.values()))
    second_length = math.sqrt(sum(take_count**2 for take_count in second_counts.values()))
    if not first_length or not second_length:
        return 0.0
    return shared_product / (first_length * second_length)


def _get_verdict(likeness: float, are_characters_known: bool) -> VoiceSimilarityVerdict:
    if not are_characters_known:
        return VoiceSimilarityVerdict.UNSURE
    if likeness >= _get_rules().same_actor_likeness:
        return VoiceSimilarityVerdict.SAME_ACTOR
    if likeness <= _get_rules().two_people_likeness:
        return VoiceSimilarityVerdict.TWO_PEOPLE
    return VoiceSimilarityVerdict.UNSURE


def _get_rules() -> VoiceRules:
    return get_configuration().rushes.voices
