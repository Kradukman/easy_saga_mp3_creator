"""Tests for saving and loading a project folder: nothing is analyzed again, nothing is lost."""

import json
from dataclasses import replace
from pathlib import Path

import pytest

from easy_saga.core.project.project_storage import (
    EPISODES_FOLDER_NAME,
    PROJECT_FILE_NAME,
    SOURCES_FOLDER_NAME,
    ProjectFileError,
    load_project,
    save_project,
)
from project_storage_fixtures import SCRIPT_TEXT, _build_project


def test_a_saved_project_loads_back_equal(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"

    save_project(project_folder, project)
    loaded_project = load_project(project_folder)

    assert loaded_project.unreadable_episode_files == ()
    assert loaded_project.project == project
    first_episode_id = project.episodes[0].episode_id
    assert (project_folder / SOURCES_FOLDER_NAME / f"{first_episode_id}.txt").read_text(encoding="utf-8") == SCRIPT_TEXT


def test_saving_only_changed_episodes_and_removing_deleted_ones(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "saga.esaga"
    save_project(project_folder, project)
    first_episode, second_episode = project.episodes
    first_episode_file = project_folder / EPISODES_FOLDER_NAME / f"{first_episode.episode_id}.json"
    marked_text = first_episode_file.read_text(encoding="utf-8") + "  "  # still valid JSON; gone if written again
    first_episode_file.write_text(marked_text, encoding="utf-8")
    renamed_project = project.with_episode(replace(second_episode, title="Épisode 2 bis"))

    save_project(project_folder, renamed_project, changed_episode_ids={second_episode.episode_id})

    assert first_episode_file.read_text(encoding="utf-8") == marked_text  # unchanged episode: not written again
    assert load_project(project_folder).project == renamed_project
    without_first = renamed_project.without_episode(first_episode.episode_id)
    save_project(project_folder, without_first, changed_episode_ids=set())
    assert sorted(path.stem for path in (project_folder / EPISODES_FOLDER_NAME).iterdir()) == [
        second_episode.episode_id
    ]
    assert load_project(project_folder).project == without_first


def test_a_damaged_episode_is_reported_and_the_others_still_open(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "saga.esaga"
    save_project(project_folder, project)
    damaged_episode_id = project.episodes[0].episode_id
    (project_folder / EPISODES_FOLDER_NAME / f"{damaged_episode_id}.json").write_text("{not json", encoding="utf-8")

    loaded_project = load_project(project_folder)

    assert loaded_project.unreadable_episode_files == (f"{damaged_episode_id}.json",)
    assert [episode.title for episode in loaded_project.project.episodes] == ["Episode 2"]


@pytest.mark.parametrize(
    "project_file_content", ["[1, 2]", "{broken", json.dumps({"format_version": 99, "episodes": []})]
)
def test_a_damaged_or_newer_project_file_is_refused(tmp_path: Path, project_file_content: str):
    project_folder = tmp_path / "saga.esaga"
    project_folder.mkdir()
    (project_folder / PROJECT_FILE_NAME).write_text(project_file_content, encoding="utf-8")

    with pytest.raises(ProjectFileError):
        load_project(project_folder)


def test_a_missing_project_is_refused(tmp_path: Path):
    with pytest.raises(ProjectFileError):
        load_project(tmp_path / "nothing.esaga")


def test_an_episode_saved_with_a_single_rush_or_none_opens(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    first_episode_id = project.episodes[0].episode_id
    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{first_episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    del json_episode["rush_paths"]
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    assert load_project(project_folder).project.episodes[0].rush_paths == ()

    json_episode["rush_path"] = "/rushes/old.wav"  # saved before several rushes
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    assert load_project(project_folder).project.episodes[0].rush_paths == ("/rushes/old.wav",)


def test_a_project_saved_before_the_reaper_track_kinds_opens_without_any(tmp_path: Path):
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, _build_project(tmp_path))
    project_file = project_folder / PROJECT_FILE_NAME
    json_project = json.loads(project_file.read_text(encoding="utf-8"))
    del json_project["reaper_track_kinds"]
    project_file.write_text(json.dumps(json_project), encoding="utf-8")

    assert load_project(project_folder).project.reaper_track_kinds == ()


def test_the_generated_reaper_projects_are_saved_with_their_episode(tmp_path: Path):
    project = _build_project(tmp_path)
    episode = replace(project.episodes[0], montage_project_paths=("/montage/Episode 1.rpp", "/montage/old.rpp"))
    project = replace(project, episodes=(episode, *project.episodes[1:]))
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    assert load_project(project_folder).project.episodes[0].montage_project_paths == episode.montage_project_paths

    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{episode.episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    del json_episode["montage_projects"]  # saved before they were remembered
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    assert load_project(project_folder).project.episodes[0].montage_project_paths == ()
