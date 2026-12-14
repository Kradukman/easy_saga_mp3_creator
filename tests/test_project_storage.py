"""Tests for saving and loading a project folder: nothing is analyzed again, nothing is lost."""

import json
from dataclasses import fields, replace
from pathlib import Path

import pytest

from easy_saga.core.episode.montage.plugin_chains import PluginChain
from easy_saga.core.project.project_model import Episode, Project, build_empty_episode
from easy_saga.core.project.project_storage import (
    EPISODES_FOLDER_NAME,
    FORMAT_VERSION,
    PROJECT_FILE_NAME,
    SOURCES_FOLDER_NAME,
    ProjectFileError,
    load_project,
    save_project,
)
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from project_storage_fixtures import SCRIPT_TEXT, _build_project, _finished_episode


def test_every_field_of_an_episode_and_of_a_project_is_saved(tmp_path: Path):
    """A field added to Episode or Project must be set here (else this test says so) and so be checked as saved."""
    project = _build_project(tmp_path)
    episode = replace(
        _finished_episode(project.episodes[0]),
        export_path="/exports/Episode 1.fountain",
        linking_signature="linked with these rules",
        montage_project_paths=("/montage/Episode 1.rpp",),
        followed_reaper_project="/montage/Episode 1.rpp",
        plugin_chains=(PluginChain("ch_1", "", (ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib"),)),),
    )
    project = replace(project, episodes=(episode, *project.episodes[1:]))
    default_episode = build_empty_episode("Default")
    default_project = Project(name="")
    unset_fields = _list_default_fields(episode, default_episode) + _list_default_fields(project, default_project)
    assert not unset_fields, "set them in this test, then save and load them in project_storage.py"
    project_folder = tmp_path / "Ma saga.esaga"

    save_project(project_folder, project)

    assert load_project(project_folder).project == project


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

    json_episode["rush_path"] = "/rushes/old.wav"  # saved before several rushes, by version 1
    json_episode["format_version"] = 1
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    assert load_project(project_folder).project.episodes[0].rush_paths == ("/rushes/old.wav",)

    save_project(project_folder, load_project(project_folder).project)  # saved again: in today's version
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    assert (json_episode["format_version"], json_episode["rush_paths"]) == (FORMAT_VERSION, ["/rushes/old.wav"])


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


def test_the_reaper_project_script_follows_is_saved_with_its_episode(tmp_path: Path):
    project = _build_project(tmp_path)
    episode = replace(project.episodes[0], followed_reaper_project="/montage/Episode 1_v2.rpp")
    project = replace(project, episodes=(episode, *project.episodes[1:]))
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    assert load_project(project_folder).project.episodes[0].followed_reaper_project == "/montage/Episode 1_v2.rpp"

    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{episode.episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    del json_episode["followed_reaper_project"]  # saved before it was remembered
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    assert load_project(project_folder).project.episodes[0].followed_reaper_project == ""


def test_the_plugin_lists_are_saved_with_their_episode_with_their_presets(tmp_path: Path):
    reaeq = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729", "stock - Mud Free")
    delay = ReaperPlugin(
        PluginKind.AU,
        "AUDelay",
        "Apple",
        "Apple: AUDelay",
        chunk_lines=('<AU "AU: AUDelay (Apple)" "Apple: AUDelay" ""', "YXU="),
    )  # read from a Reaper project: its chunk kept as it was
    project = _build_project(tmp_path)
    chains = (PluginChain("c1", "", (reaeq,)), PluginChain("c1", "s1", (delay, reaeq)), PluginChain("c2", "", ()))
    episode = replace(project.episodes[0], plugin_chains=chains)
    project = replace(project, episodes=(episode, *project.episodes[1:]))
    project_folder = tmp_path / "Ma saga.esaga"

    save_project(project_folder, project)

    assert load_project(project_folder).project.episodes[0].plugin_chains == chains


def test_plugins_saved_with_the_characters_by_an_earlier_version_go_to_every_episode(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    project_file = project_folder / PROJECT_FILE_NAME
    json_project = json.loads(project_file.read_text(encoding="utf-8"))
    json_project["format_version"] = 1  # the plugins were kept with the characters
    json_project["characters"] = [
        {
            "id": "c9",
            "name": "Joe",
            "plugins": [{"kind": "VST", "name": "ReaEQ", "developer": "Cockos", "key": "reaeq.vst.dylib"}],
            "recording_setups": [
                {"id": "s9", "name": "Phone", "plugins": [{"kind": "JS", "name": "Delay", "key": "delay/delay"}]}
            ],
        }
    ]
    project_file.write_text(json.dumps(json_project), encoding="utf-8")

    episodes = load_project(project_folder).project.episodes

    for episode in episodes:
        assert [
            (chain.character_id, chain.setup_id, [plugin.name for plugin in chain.plugins])
            for chain in episode.plugin_chains
        ] == [
            ("c9", "", ["ReaEQ"]),
            ("c9", "s9", ["Delay"]),
        ]


def _list_default_fields(saved: Episode | Project, default: Episode | Project) -> list[str]:
    """The fields `saved` leaves as in `default` (not checked as saved, then)."""
    return [field.name for field in fields(saved) if getattr(saved, field.name) == getattr(default, field.name)]
