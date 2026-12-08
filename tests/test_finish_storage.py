"""The Finish part of an episode file: the finished episode's audio, transcript, subtitles and tags."""

import json

import numpy
from dataclasses import replace
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.finish.episode_tags import EpisodeTags
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, SubtitleRow, SubtitleStatus
from easy_saga.core.episode.finish.finish_script_items import SubtitleKind
from easy_saga.core.episode.finish.heard_voices import build_heard_voices
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.project.project_storage import EPISODES_FOLDER_NAME, load_project, save_project
from easy_saga.core.project.transcript_storage import TRANSCRIPTS_FOLDER_NAME
from project_storage_fixtures import _build_project


def _finished_episode(episode):
    transcript = RushTranscript("/audio/Episode 1.mp3", "fr", 1234, 5678, (SubtitleSegment(1.0, 2.5, "Bonjour."),))
    rows = (
        SubtitleRow(1.0, 2.5, SubtitleKind.DIALOG, SubtitleStatus.MATCHED, "Rémi", "Bonjour.", 4, "Bonjour.", 1.0),
        SubtitleRow(
            3.0, 3.0, SubtitleKind.SOUND_DESIGN, SubtitleStatus.SOUND_GUESSED, "", "(boum)", 6, is_checked=False
        ),
        SubtitleRow(4.0, 5.0, SubtitleKind.DIALOG, SubtitleStatus.MATCHED, "Rémi", "Je vole !", 4, script_part=(2, 3)),
    )
    tags = EpisodeTags("Épisode 1", "Piwil", "Rémi sans amis", 1, 8, "2026", "Audio drama", ("Fox", "Zoé"))
    return replace(
        episode,
        final_audio_path="/audio/Episode 1.mp3",
        final_transcript=transcript,
        final_subtitles=FinalSubtitles(rows, "signature"),
        final_tags=tags,
        final_srt_path="/audio/Episode 1.srt",
        final_voices=build_heard_voices(numpy.array([[0.6, 0.8]], dtype="float32"), transcript.segments, "campplus"),
    )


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
