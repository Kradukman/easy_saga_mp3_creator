"""The rushes' transcripts in a project folder: SRT files next to the episode, their clips in the episode file."""

import json
from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.rushes.rush_transcript import ClipLink, ClipMarks, TakeKind
from easy_saga.core.project.project_storage import (
    EPISODES_FOLDER_NAME,
    load_project,
    save_project,
)
from project_storage_fixtures import _build_project


def test_transcripts_are_srt_files_in_the_project_and_removed_ones_are_deleted(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    first_episode = project.episodes[0]
    srt_path = project_folder / "transcripts" / f"{first_episode.episode_id}-1.srt"
    assert "Par ici ! Vite !" in srt_path.read_text(encoding="utf-8")

    without_transcripts = replace(first_episode, rush_transcripts=())
    save_project(project_folder, replace(project, episodes=(without_transcripts, project.episodes[1])))

    assert not srt_path.exists()


def test_a_missing_srt_file_only_loses_its_transcript(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    for srt_path in (project_folder / "transcripts").glob("*.srt"):
        srt_path.unlink()

    loaded_project = load_project(project_folder)

    assert loaded_project.unreadable_episode_files == ()
    assert loaded_project.project.episodes[0].rush_transcripts == ()


def test_an_old_transcript_entry_without_clips_loads_with_empty_marks(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{project.episodes[0].episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    del json_episode["rush_transcripts"][0]["clips"]
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")

    (transcript,) = load_project(project_folder).project.episodes[0].rush_transcripts

    assert transcript.clip_marks == (ClipMarks(), ClipMarks())


def test_the_part_of_a_dialog_a_clip_says_is_saved_and_old_links_have_none(tmp_path: Path):
    project = _build_project(tmp_path)
    episode = project.episodes[0]
    (transcript,) = episode.rush_transcripts
    part_marks = ClipMarks(ClipLink(4, "Hello Frank. I'm so happy.", (2, 5)), TakeKind.GOOD)
    whole_marks = ClipMarks(ClipLink(6, "Hi."), TakeKind.GOOD)
    transcript = replace(transcript, clip_marks=(part_marks, whole_marks))
    project = replace(project, episodes=(replace(episode, rush_transcripts=(transcript,)), *project.episodes[1:]))
    project_folder = tmp_path / "Ma saga.esaga"

    save_project(project_folder, project)

    (loaded,) = load_project(project_folder).project.episodes[0].rush_transcripts
    assert loaded.clip_marks == (part_marks, whole_marks)
    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{episode.episode_id}.json"
    json_clips = json.loads(episode_file.read_text(encoding="utf-8"))["rush_transcripts"][0]["clips"]
    assert json_clips[0]["part"] == [2, 5] and "part" not in json_clips[1]
