"""The values of the configuration files: a class per file, a class per table of the file.

The values are in `easy_saga/config/*.toml`, never here: a field only says its type, its limits, and by its name its
place in the file (`rushes.matching.good_take_similarity`: file rushes.toml, table [matching]). A new value is a field
here and a line in the shipped file.
"""

from dataclasses import dataclass, field, fields
from typing import Any


def _limits(smallest: float, largest: float) -> dict[str, float]:
    return {"smallest": smallest, "largest": largest}


def _share() -> Any:
    return field(metadata=_limits(0.0, 1.0))


def _number(smallest: float, largest: float) -> Any:
    return field(metadata=_limits(smallest, largest))


def get_field_limits(rules_class: type, field_name: str) -> tuple[float, float]:
    """The smallest and largest value a field of a table class may take (`TimingRules`, "group_largest_lines")."""
    rule_field = next(rule_field for rule_field in fields(rules_class) if rule_field.name == field_name)
    return rule_field.metadata["smallest"], rule_field.metadata["largest"]


def clamp_to_field_limits(rules_class: type, field_name: str, value: float) -> float:
    """The value kept within the field's limits (a setting the user saved, read back)."""
    smallest, largest = get_field_limits(rules_class, field_name)
    return min(max(value, smallest), largest)


@dataclass(frozen=True)
class MatchingRules:
    """rushes.toml [matching]: when a clip is a good, bad or partial take of a dialog, and how clips are joined."""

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
    """rushes.toml [coverage]: when a dialog counts as said only in passing (a stray dialog)."""

    stray_dialog_coverage: float = _share()


@dataclass(frozen=True)
class PossibleTakeRules:
    """rushes.toml [possible_takes]: when a clip is split into several takes, and how far the search looks."""

    split_take_smallest_similarity: float = _share()
    largest_window_dialogs: int = _number(1, 1000)


@dataclass(frozen=True)
class ImprovisationRules:
    """rushes.toml [improvisation]: when a clip is an improvisation or a variation of a dialog."""

    largest_gap_seconds: float = _number(0.0, 600.0)
    largest_speaker_step: int = _number(1, 100)
    meaning_margin: float = _share()
    variation_late_start_words: int = _number(0, 100)
    meaning_neighbour_dialogs: int = _number(1, 1000)
    next_dialogs_looked_at: int = _number(0, 100)
    long_word_letters: int = _number(1, 20)


@dataclass(frozen=True)
class VoiceRules:
    """rushes.toml [voices]: how the voices of a rush are told apart and grouped."""

    signature_shortest_seconds: float = _number(0.0, 60.0)
    same_voice_largest_distance: float = _number(0.0, 2.0)
    smallest_group_clips: int = _number(1, 1000)
    smallest_voice_share: float = _share()
    same_actor_likeness: float = _share()
    two_people_likeness: float = _share()


@dataclass(frozen=True)
class VolumeRules:
    """rushes.toml [volume]: the limits of a rush's volume changes, and the step of one key press."""

    lowest_gain_db: float = _number(-120.0, 0.0)
    highest_gain_db: float = _number(0.0, 60.0)
    keyboard_step_db: float = _number(0.1, 12.0)


@dataclass(frozen=True)
class SaturationRules:
    """rushes.toml [saturation]: when a recording saturates, and how saturated runs are merged."""

    level: float = _share()
    minimum_run_samples: int = _number(1, 100_000)
    merge_gap_seconds: float = _number(0.0, 60.0)
    next_margin_seconds: float = _number(0.0, 1.0)


@dataclass(frozen=True)
class RushesConfiguration:
    """The values of rushes.toml, one field per table."""

    matching: MatchingRules
    coverage: CoverageRules
    possible_takes: PossibleTakeRules
    improvisation: ImprovisationRules
    voices: VoiceRules
    volume: VolumeRules
    saturation: SaturationRules


@dataclass(frozen=True)
class AlignmentRules:
    """finish.toml [alignment]: how the finished episode's transcript is aligned with the script's dialogs."""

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
    """finish.toml [placement]: where interjections and sound lines are placed in the finished episode."""

    interjection_largest_words: int = _number(0, 20)
    largest_window_seconds: float = _number(1.0, 3600.0)
    sound_window_seconds: float = _number(0.2, 10.0)
    sound_hop_seconds: float = _number(0.05, 10.0)
    shortest_silence_seconds: float = _number(0.0, 60.0)
    smallest_sound_score: float = _number(-1.0, 1.0)


@dataclass(frozen=True)
class TimingRules:
    """finish.toml [timing]: how long a subtitle stays, how long its lines are, and when lines are grouped."""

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
    """finish.toml [voices]: how a character's voice is recognized in the finished episode."""

    centroid_smallest_similarity: float = _share()
    centroid_shortest_seconds: float = _number(0.0, 60.0)
    centroid_least_lines: int = _number(1, 100)
    pick_smallest_similarity: float = _number(-1.0, 1.0)
    pick_margin: float = _share()


@dataclass(frozen=True)
class FinishConfiguration:
    """The values of finish.toml, one field per table."""

    alignment: AlignmentRules
    placement: PlacementRules
    timing: TimingRules
    voices: FinishVoiceRules


@dataclass(frozen=True)
class PhraseRules:
    """dictation.toml [phrases]: when a dictated phrase ends, and where a long one is cut into pieces."""

    end_pause_seconds: float = _number(0.1, 5.0)
    piece_seconds: float = _number(1.0, 10.0)
    quiet_moment_seconds: float = _number(0.01, 1.0)
    cut_search_seconds: float = _number(0.05, 5.0)


@dataclass(frozen=True)
class DictationCorrectionRules:
    """dictation.toml [correction]: when a dictated word is corrected into a known word."""

    similar_word_smallest_similarity: float = _share()
    shortest_corrected_letters: int = _number(1, 20)
    largest_joined_words: int = _number(1, 5)
    shortest_script_word_letters: int = _number(1, 20)
    largest_names_told: int = _number(0, 200)
    checked_sentence_largest_tokens: int = _number(10, 1000)


@dataclass(frozen=True)
class DictationConfiguration:
    """The values of dictation.toml, one field per table."""

    phrases: PhraseRules
    correction: DictationCorrectionRules


@dataclass(frozen=True)
class SoundFusionRules:
    """sound_library.toml [fusion]: how the two models' scores become a sound's tags (`sound_tag_fusion.py`)."""

    clap_spread: float = _share()
    clap_threshold: float = _share()
    union_tagger_threshold: float = _share()
    weighted_threshold: float = _share()
    cascade_candidate_threshold: float = _share()
    cascade_candidate_count: int = _number(1, 100)
    cascade_clap_agreement: float = _share()
    cascade_tagger_sure: float = _share()
    name_agreement: float = _share()
    name_rescue_agreement: float = _share()
    name_rescue_tagger: float = _share()
    name_rescue_clap: float = _share()
    unsupported_tagger_sure: float = _share()
    unsupported_clap_sure: float = _share()


@dataclass(frozen=True)
class TagCorrectionRules:
    """sound_library.toml [corrections]: when a tag correction is repeated on close sounds (`tag_corrections.py`)."""

    similar_for_removal: float = _share()
    similar_for_addition: float = _share()
    largest_example_count: int = _number(1, 50)


@dataclass(frozen=True)
class SoundLibraryConfiguration:
    """The values of sound_library.toml, one field per table."""

    fusion: SoundFusionRules
    corrections: TagCorrectionRules


@dataclass(frozen=True)
class Configuration:
    """One field per file."""

    rushes: RushesConfiguration
    finish: FinishConfiguration
    dictation: DictationConfiguration
    sound_library: SoundLibraryConfiguration


# The files about the computer, not about a saga: a project has none.
COMPUTER_FILES = frozenset({"dictation", "sound_library"})
