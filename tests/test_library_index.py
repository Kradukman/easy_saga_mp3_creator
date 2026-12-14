"""The saved library list: folders, sounds, and the analysis kept while a file is unchanged."""

import os

import pytest

from easy_saga.core.application.sound_library.library_index import (
    load_library_index,
    merge_scan,
    needs_analysis,
    save_library_index,
    set_sound_analysis,
    set_sound_gain,
)
from easy_saga.core.application.sound_library.library_scan import SoundAnalysis, scan_library_folder

MODELS = ("ced", "clap")
ANALYSIS = SoundAnalysis(MODELS, {"Horse": 0.61234567}, {"hooves": 0.7}, tuple([0.5] * 512), 1.25)


def _write_files(root, *relative_paths):
    for relative_path in relative_paths:
        file_path = root / relative_path
        file_path.parent.mkdir(parents=True, exist_ok=True)
        file_path.write_bytes(b"1234")


def _analysed_library(tmp_path):
    _write_files(tmp_path, "Sons/horse.wav", "Sons/Water/rain.wav")
    library_folder = scan_library_folder(tmp_path / "Sons")
    assert set_sound_analysis(library_folder, library_folder.audio_files[0], ANALYSIS)
    return library_folder


def test_the_list_and_the_analyses_are_saved_and_read_back(tmp_path):
    library_folder = _analysed_library(tmp_path)
    index_path = tmp_path / "app" / "library_index.json"
    save_library_index(index_path, [library_folder])
    [loaded_folder] = load_library_index(index_path)
    assert [sound.path for sound in loaded_folder.list_all_audio_files()] == [
        tmp_path / "Sons" / "horse.wav",
        tmp_path / "Sons" / "Water" / "rain.wav",
    ]
    horse_analysis = loaded_folder.audio_files[0].analysis
    assert horse_analysis.tagger_scores == {"Horse": 0.6123}
    assert horse_analysis.clap_vector == pytest.approx([0.5] * 512)
    assert loaded_folder.subfolders[0].audio_files[0].analysis is None
    assert loaded_folder.audio_files[0].is_same_file_as(library_folder.audio_files[0])


def test_a_missing_or_broken_file_is_an_empty_library(tmp_path):
    assert load_library_index(tmp_path / "missing.json") == []
    (tmp_path / "broken.json").write_text("{not json", encoding="utf-8")
    assert load_library_index(tmp_path / "broken.json") == []


def test_a_new_scan_keeps_the_analysis_of_unchanged_files_only(tmp_path):
    saved_folder = _analysed_library(tmp_path)
    _write_files(tmp_path, "Sons/new.wav")
    merged_folder = merge_scan(scan_library_folder(tmp_path / "Sons"), saved_folder)
    assert [sound.analysis is not None for sound in merged_folder.audio_files] == [True, False]  # horse, new

    (tmp_path / "Sons" / "horse.wav").write_bytes(b"changed sound")
    changed_folder = merge_scan(scan_library_folder(tmp_path / "Sons"), merged_folder)
    assert changed_folder.audio_files[0].analysis is None


def test_a_file_changed_after_its_scan_does_not_take_the_analysis(tmp_path):
    _write_files(tmp_path, "Sons/a.wav")
    library_folder = scan_library_folder(tmp_path / "Sons")
    old_sound = library_folder.audio_files[0]
    os.utime(old_sound.path, (0, 0))
    rescanned_folder = scan_library_folder(tmp_path / "Sons")
    assert not set_sound_analysis(rescanned_folder, old_sound, ANALYSIS)


def test_needs_analysis_when_never_analysed_or_by_other_models(tmp_path):
    library_folder = _analysed_library(tmp_path)
    analysed_sound, other_sound = library_folder.list_all_audio_files()
    assert not needs_analysis(analysed_sound, MODELS)
    assert needs_analysis(analysed_sound, ("ced-v2", "clap"))
    assert needs_analysis(other_sound, MODELS)


def test_the_names_words_are_saved_and_old_analyses_read_without_them(tmp_path):
    _write_files(tmp_path, "Sons/pas_neige.wav")
    library_folder = scan_library_folder(tmp_path / "Sons")
    named_analysis = SoundAnalysis(MODELS, {}, {}, (0.0,) * 512, 1.0, ("footsteps", "snow"), {"Run": 0.66})
    set_sound_analysis(library_folder, library_folder.audio_files[0], named_analysis)
    index_path = tmp_path / "library_index.json"
    save_library_index(index_path, [library_folder])
    loaded_analysis = load_library_index(index_path)[0].audio_files[0].analysis
    assert (loaded_analysis.name_words, loaded_analysis.name_label_scores) == (("footsteps", "snow"), {"Run": 0.66})

    index_text = index_path.read_text(encoding="utf-8").replace(
        ', "name_words": ["footsteps", "snow"], "name_labels": {"Run": 0.66}', ""
    )
    index_path.write_text(index_text, encoding="utf-8")
    old_analysis = load_library_index(index_path)[0].audio_files[0].analysis
    assert (old_analysis.name_words, old_analysis.name_label_scores) == ((), {})


def test_the_volume_changes_are_saved_and_kept_when_the_file_changes(tmp_path):
    _write_files(tmp_path, "Sons/door.wav")
    library_folder = scan_library_folder(tmp_path / "Sons")
    assert set_sound_gain(library_folder, tmp_path / "Sons" / "door.wav", ((0.0, 1.5, -6.0),))
    index_path = tmp_path / "library_index.json"
    save_library_index(index_path, [library_folder])
    [loaded_folder] = load_library_index(index_path)
    assert loaded_folder.audio_files[0].gain_passages == ((0.0, 1.5, -6.0),)

    (tmp_path / "Sons" / "door.wav").write_bytes(b"another door")
    merged_folder = merge_scan(scan_library_folder(tmp_path / "Sons"), loaded_folder)
    assert merged_folder.audio_files[0].gain_passages == ((0.0, 1.5, -6.0),)
