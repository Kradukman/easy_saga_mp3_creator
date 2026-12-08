"""The values of the configuration files: a class per file, a class per table of the file.

The values are in `easy_saga/config/*.toml`, never here: a field only says its type, its limits, and by its name its
place in the file (`rushes.matching.good_take_similarity`: file rushes.toml, table [matching]). A new value is a field
here and a line in the shipped file.
"""

from dataclasses import dataclass, field
from typing import Any


def _limits(smallest: float, largest: float) -> dict[str, float]:
    return {"smallest": smallest, "largest": largest}


def _share() -> Any:
    return field(metadata=_limits(0.0, 1.0))


def _number(smallest: float, largest: float) -> Any:
    return field(metadata=_limits(smallest, largest))


@dataclass(frozen=True)
class MatchingRules:
    good_take_similarity: float = _share()
    good_take_coverage: float = _share()
    good_take_letter_coverage: float = _share()
    bad_take_precision: float = _share()
    bad_take_shortest_match_words: int = _number(1, 20)
    said_alike_letter_similarity: float = _share()
    partial_take_largest_pause_seconds: float = _number(0.0, 600.0)
    join_largest_pause_seconds: float = _number(0.0, 60.0)
    join_largest_clip_count: int = _number(1, 10)
    join_largest_overlap_words: int = _number(0, 10)
    nearby_dialogs: int = _number(1, 1000)
    word_sharing_dialogs: int = _number(1, 1000)
    distance_penalty: float = _share()
    largest_distance_penalty: float = _share()
    similar_clip_smallest_similarity: float = _share()
    part_smallest_precision: float = _share()
    part_shortest_words: int = _number(1, 20)
    part_score_penalty: float = _share()
    known_voice_bonus: float = _share()


@dataclass(frozen=True)
class CoverageRules:
    stray_dialog_coverage: float = _share()


@dataclass(frozen=True)
class PossibleTakeRules:
    split_take_smallest_similarity: float = _share()
    largest_window_dialogs: int = _number(1, 1000)


@dataclass(frozen=True)
class ImprovisationRules:
    largest_gap_seconds: float = _number(0.0, 600.0)
    largest_speaker_step: int = _number(1, 100)
    meaning_margin: float = _share()
    variation_late_start_words: int = _number(0, 100)
    meaning_neighbour_dialogs: int = _number(1, 1000)
    next_dialogs_looked_at: int = _number(0, 100)
    long_word_letters: int = _number(1, 20)


@dataclass(frozen=True)
class VoiceRules:
    signature_shortest_seconds: float = _number(0.0, 60.0)
    same_voice_largest_distance: float = _number(0.0, 2.0)
    smallest_group_clips: int = _number(1, 1000)
    smallest_voice_share: float = _share()
    same_actor_likeness: float = _share()
    two_people_likeness: float = _share()


@dataclass(frozen=True)
class VolumeRules:
    lowest_gain_db: float = _number(-120.0, 0.0)
    highest_gain_db: float = _number(0.0, 60.0)


@dataclass(frozen=True)
class SaturationRules:
    level: float = _share()
    minimum_run_samples: int = _number(1, 100_000)
    merge_gap_seconds: float = _number(0.0, 60.0)
    next_margin_seconds: float = _number(0.0, 1.0)


@dataclass(frozen=True)
class RushesConfiguration:
    matching: MatchingRules
    coverage: CoverageRules
    possible_takes: PossibleTakeRules
    improvisation: ImprovisationRules
    voices: VoiceRules
    volume: VolumeRules
    saturation: SaturationRules


@dataclass(frozen=True)
class AlignmentRules:
    smallest_similarity: float = _share()
    match_floor: float = _share()
    candidate_dialogs: int = _number(1, 1000)
    common_word_share: float = _share()
    measured_smallest_shared_words: float = _share()
    neighbour_reach: int = _number(0, 20)
    largest_parts: int = _number(1, 100)
    part_smallest_precision: float = _share()
    largest_other_word_parts: int = _number(0, 20)
    part_largest_pause_seconds: float = _number(0.0, 600.0)
    largest_dialogs_per_sentence: int = _number(1, 5)
    moved_smallest_similarity: float = _share()
    moved_shortest_words: int = _number(1, 100)
    exchange_reach_dialogs: int = _number(0, 50)
    part_smallest_similarity: float = _share()
    part_shortest_words: int = _number(1, 20)
    exchange_tie_margin: float = _share()
    gap_largest_lines: int = _number(1, 200)
    gap_largest_dialogs: int = _number(1, 100)
    gap_largest_bundle_lines: int = _number(1, 10)
    gap_smallest_words: int = _number(1, 20)
    gap_voiced_smallest_similarity: float = _share()
    variation_largest_similarity: float = _share()


@dataclass(frozen=True)
class PlacementRules:
    interjection_largest_words: int = _number(0, 20)
    largest_window_seconds: float = _number(1.0, 3600.0)
    sound_window_seconds: float = _number(0.2, 10.0)
    sound_hop_seconds: float = _number(0.05, 10.0)
    shortest_silence_seconds: float = _number(0.0, 60.0)
    smallest_sound_score: float = _number(-1.0, 1.0)


@dataclass(frozen=True)
class TimingRules:
    smallest_display_seconds: float = _number(0.1, 60.0)
    largest_display_seconds: float = _number(0.5, 60.0)
    reading_characters_per_second: float = _number(1.0, 100.0)
    sound_display_seconds: float = _number(0.1, 60.0)
    largest_line_characters: int = _number(10, 200)
    largest_lines: int = _number(1, 5)
    smallest_gap_seconds: float = _number(0.0, 5.0)
    group_largest_lines: int = _number(1, 5)
    group_largest_seconds: float = _number(0.5, 10.0)


@dataclass(frozen=True)
class FinishVoiceRules:
    centroid_smallest_similarity: float = _share()
    centroid_shortest_seconds: float = _number(0.0, 60.0)
    centroid_least_lines: int = _number(1, 100)
    pick_smallest_similarity: float = _number(-1.0, 1.0)
    pick_margin: float = _share()


@dataclass(frozen=True)
class FinishConfiguration:
    alignment: AlignmentRules
    placement: PlacementRules
    timing: TimingRules
    voices: FinishVoiceRules


@dataclass(frozen=True)
class Configuration:
    """One field per file."""

    rushes: RushesConfiguration
    finish: FinishConfiguration


# The files about the computer, not about a saga: a project has none.
COMPUTER_FILES = frozenset({"interface", "models"})
