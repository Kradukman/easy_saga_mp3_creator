"""The configuration files: the shipped values, what the personal and project files change, the versions kept."""

from dataclasses import asdict, replace
from datetime import datetime
from functools import lru_cache
from pathlib import Path

import pytest

from easy_saga.core.common.configuration import active, history
from easy_saga.core.common.configuration.active import forget_on_change, get_configuration, set_configuration
from easy_saga.core.common.configuration.history import VersionReason, keep_loaded_versions, keep_version, list_versions
from easy_saga.core.common.configuration.loading import (
    SHIPPED_FOLDER,
    ConfigurationError,
    list_file_names,
    load_configuration,
)
from easy_saga.core.common.configuration.sections import PhraseRules, clamp_to_field_limits, get_field_limits


def _write(folder: Path, text: str, file_name: str = "rushes") -> Path:
    folder.mkdir(parents=True, exist_ok=True)
    file_path = folder / f"{file_name}.toml"
    file_path.write_text(text, encoding="utf-8")
    return file_path


def test_the_shipped_files_are_whole_and_nothing_else_is_shipped():
    load_configuration()
    assert {path.stem for path in SHIPPED_FOLDER.iterdir()} == set(list_file_names())


def test_the_shipped_values_are_those_the_code_had():
    """The values written in the code until the configuration files: the same behavior for who changes nothing."""
    assert asdict(get_configuration().rushes) == {
        "matching": {
            "good_take_similarity": 0.7,
            "good_take_coverage": 0.8,
            "good_take_letter_coverage": 0.9,
            "bad_take_precision": 0.7,
            "bad_take_shortest_match_words": 2,
            "said_alike_letter_similarity": 0.87,
            "partial_take_largest_pause_seconds": 15.0,
            "join_largest_pause_seconds": 1.5,
            "join_largest_clip_count": 3,
            "join_largest_overlap_words": 1,
            "nearby_dialogs": 25,
            "word_sharing_dialogs": 10,
            "distance_penalty": 0.01,
            "largest_distance_penalty": 0.3,
            "similar_clip_smallest_similarity": 0.5,
            "part_smallest_precision": 0.8,
            "part_shortest_words": 2,
            "part_score_penalty": 0.1,
            "known_voice_bonus": 0.05,
        },
        "coverage": {"stray_dialog_coverage": 0.25},
        "possible_takes": {"split_take_smallest_similarity": 0.5, "largest_window_dialogs": 25},
        "improvisation": {
            "largest_gap_seconds": 8.0,
            "largest_speaker_step": 2,
            "meaning_margin": 0.08,
            "variation_late_start_words": 2,
            "meaning_neighbour_dialogs": 10,
            "next_dialogs_looked_at": 3,
            "long_word_letters": 3,
        },
        "voices": {
            "signature_shortest_seconds": 0.8,
            "same_voice_largest_distance": 0.6,
            "smallest_group_clips": 3,
            "smallest_voice_share": 0.1,
            "same_actor_likeness": 0.7,
            "two_people_likeness": 0.3,
        },
        "volume": {"lowest_gain_db": -24.0, "highest_gain_db": 24.0, "keyboard_step_db": 1.0},
        "saturation": {
            "level": 0.999,
            "minimum_run_samples": 3,
            "merge_gap_seconds": 0.05,
            "next_margin_seconds": 0.001,
        },
    }


def test_the_sound_librarys_shipped_values_are_those_the_code_had():
    assert asdict(get_configuration().sound_library) == {
        "fusion": {
            "clap_spread": 0.15,
            "clap_threshold": 0.6,
            "union_tagger_threshold": 0.15,
            "weighted_threshold": 0.3,
            "cascade_candidate_threshold": 0.02,
            "cascade_candidate_count": 10,
            "cascade_clap_agreement": 0.3,
            "cascade_tagger_sure": 0.5,
            "name_agreement": 0.7,
            "name_rescue_agreement": 0.75,
            "name_rescue_tagger": 0.1,
            "name_rescue_clap": 0.5,
            "unsupported_tagger_sure": 0.25,
            "unsupported_clap_sure": 0.6,
        },
        "corrections": {"similar_for_removal": 0.85, "similar_for_addition": 0.88, "largest_example_count": 5},
    }


def test_the_project_changes_the_personal_values_which_change_the_shipped_ones(tmp_path):
    personal, project = tmp_path / "personal", tmp_path / "project"
    _write(personal, "[matching]\ngood_take_similarity = 0.6\ngood_take_coverage = 0.5\n")
    _write(project, "[matching]\ngood_take_similarity = 0.9\n[volume]\nhighest_gain_db = 12\n")

    loaded = load_configuration(personal, project)

    matching, shipped = loaded.configuration.rushes.matching, load_configuration().configuration.rushes
    assert (matching.good_take_similarity, matching.good_take_coverage) == (0.9, 0.5)
    assert matching.nearby_dialogs == shipped.matching.nearby_dialogs
    assert loaded.configuration.rushes.volume == replace(shipped.volume, highest_gain_db=12.0)
    assert loaded.problems == ()


@pytest.mark.parametrize(
    "line",
    [
        "good_take_similarity = 1.5",
        "good_take_similarity = -1",
        'good_take_similarity = "0.7"',
        "good_take_similarity = true",
        "good_take_similarity = nan",
        "nearby_dialogs = 2.5",
        "good_take_similarty = 0.7",
    ],
)
def test_a_value_that_cannot_be_used_is_told_and_left_out_the_others_are_used(tmp_path, line):
    file_path = _write(tmp_path, f"[matching]\n{line}\nbad_take_precision = 0.2\n")
    loaded = load_configuration(tmp_path)
    shipped = load_configuration().configuration.rushes.matching
    assert loaded.configuration.rushes.matching == replace(shipped, bad_take_precision=0.2)
    [problem] = loaded.problems
    assert problem.file_path == file_path and problem.place == "matching." + line.split(" ")[0] and problem.expected


@pytest.mark.parametrize("text", ["[matching", "[unknown]\nx = 1", "matching = 3", "version = 2", 'version = "1"'])
def test_a_file_that_cannot_be_used_is_told(tmp_path, text):
    _write(tmp_path, text)
    loaded = load_configuration(tmp_path)
    assert loaded.configuration == load_configuration().configuration and len(loaded.problems) == 1


def test_a_file_that_is_not_text_or_a_missing_folder_never_stops_the_app(tmp_path):
    (tmp_path / "rushes.toml").write_bytes(b"\xff\xfe\x00")
    assert len(load_configuration(tmp_path, tmp_path / "gone").problems) == 1


def test_a_shipped_file_not_whole_is_an_error(tmp_path):
    with pytest.raises(ConfigurationError):
        load_configuration(shipped_folder=tmp_path)
    _write(tmp_path, "[matching]\ngood_take_similarity = 0.7\n")
    with pytest.raises(ConfigurationError, match="matching.good_take_coverage"):
        load_configuration(shipped_folder=tmp_path)


def test_what_is_remembered_is_forgotten_when_the_configuration_changes(monkeypatch):
    monkeypatch.setattr(active, "_forget_callbacks", [])
    calls = []

    @forget_on_change
    @lru_cache
    def double(number):
        calls.append(number)
        return 2 * number

    configuration = get_configuration()
    double(1)
    set_configuration(configuration)  # the same
    double(1)
    assert calls == [1]
    rushes = configuration.rushes
    volume = replace(rushes.volume, highest_gain_db=3.0)
    set_configuration(replace(configuration, rushes=replace(rushes, volume=volume)))
    double(1)
    assert calls == [1, 1] and get_configuration().rushes.volume.highest_gain_db == 3.0
    set_configuration(None)
    assert get_configuration() == configuration


def test_versions_kept_in_the_same_tick_of_the_clock_are_all_kept_in_order(tmp_path, monkeypatch):
    class _StoppedClock(datetime):  # Windows' clock may give the same moment to two quick saves
        @classmethod
        def now(cls, tz=None):
            return datetime(2026, 12, 15, 9, 0, 0)

    monkeypatch.setattr(history, "datetime", _StoppedClock)
    for text in ("first = 1\n", "second = 1\n", "third = 1\n"):
        _write(tmp_path, text)
        keep_version(tmp_path, "rushes", VersionReason.LOADED)
    contents = [version.file_path.read_text(encoding="utf-8") for version in list_versions(tmp_path, "rushes")]
    assert contents == ["third = 1\n", "second = 1\n", "first = 1\n"]


def test_every_content_is_kept_once_in_a_row(tmp_path):
    for text in ("version = 1\n", "version = 1\n", "# by hand\n", "version = 1\n"):
        _write(tmp_path, text)
        keep_loaded_versions(tmp_path)
    contents = [version.file_path.read_text(encoding="utf-8") for version in list_versions(tmp_path, "rushes")]
    assert contents == ["version = 1\n", "# by hand\n", "version = 1\n"]  # the newest first
    keep_version(tmp_path, "rushes", VersionReason.IMPORTED)  # nothing new
    assert len(list_versions(tmp_path, "rushes")) == 3
    (tmp_path / "history" / "rushes" / "notes.toml").write_text("mine", encoding="utf-8")
    assert len(list_versions(tmp_path, "rushes")) == 3


def test_a_version_that_cannot_be_written_does_not_stop_the_app(tmp_path):
    _write(tmp_path, "version = 1\n")
    (tmp_path / "history").write_text("a file where the folder would be", encoding="utf-8")
    keep_loaded_versions(tmp_path)
    assert list_versions(tmp_path, "rushes") == []


def test_a_fields_limits_are_read_and_a_value_kept_within_them():
    assert get_field_limits(PhraseRules, "piece_seconds") == (1.0, 10.0)
    assert clamp_to_field_limits(PhraseRules, "piece_seconds", 30.0) == 10.0
    assert clamp_to_field_limits(PhraseRules, "piece_seconds", 0.2) == 1.0
    assert clamp_to_field_limits(PhraseRules, "piece_seconds", 3.0) == 3.0
