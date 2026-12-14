"""The Finish part of an episode file: the finished episode's audio, transcript, subtitles and tags."""

import json
from dataclasses import replace
from pathlib import Path

from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles
from easy_saga.core.project.project_storage import EPISODES_FOLDER_NAME, load_project, save_project
from easy_saga.core.project.transcript_storage import TRANSCRIPTS_FOLDER_NAME
from project_storage_fixtures import _build_project, _finished_episode


def test_the_finished_episode_loads_back_equal(tmp_path: Path):
    project = _build_project(tmp_path)
    episode = _finished_episode(project.episodes[0])
    project = replace(project, episodes=(episode, *project.episodes[1:]))
    project_folder = tmp_path / "Ma saga.esaga"

    save_project(project_folder, project)

    assert load_project(project_folder).project == project
    assert (project_folder / TRANSCRIPTS_FOLDER_NAME / f"{episode.episode_id}-final.srt").is_file()
    assert (project_folder / TRANSCRIPTS_FOLDER_NAME / f"{episode.episode_id}-final.voices.npz").is_file()


def test_an_episode_saved_before_finish_opens_without_it(tmp_path: Path):
    project = _build_project(tmp_path)
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{project.episodes[0].episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    del json_episode["finish"]
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")

    loaded_episode = load_project(project_folder).project.episodes[0]

    assert (loaded_episode.final_audio_path, loaded_episode.final_tags) == ("", None)
    assert loaded_episode.final_subtitles == FinalSubtitles()


def test_a_damaged_row_is_left_out_and_a_lost_transcript_is_made_again(tmp_path: Path):
    project = _build_project(tmp_path)
    episode = _finished_episode(project.episodes[0])
    project = replace(project, episodes=(episode, *project.episodes[1:]))
    project_folder = tmp_path / "Ma saga.esaga"
    save_project(project_folder, project)
    episode_file = project_folder / EPISODES_FOLDER_NAME / f"{episode.episode_id}.json"
    json_episode = json.loads(episode_file.read_text(encoding="utf-8"))
    json_episode["finish"]["subtitles"]["rows"][0]["kind"] = "unknown"
    episode_file.write_text(json.dumps(json_episode), encoding="utf-8")
    (project_folder / TRANSCRIPTS_FOLDER_NAME / f"{episode.episode_id}-final.srt").unlink()
    (project_folder / TRANSCRIPTS_FOLDER_NAME / f"{episode.episode_id}-final.voices.npz").write_bytes(b"damaged")

    loaded_episode = load_project(project_folder).project.episodes[0]
    assert loaded_episode.final_voices is None

    assert loaded_episode.final_subtitles.rows == episode.final_subtitles.rows[1:]
    assert loaded_episode.final_transcript is None
