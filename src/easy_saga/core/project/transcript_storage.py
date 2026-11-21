"""The rushes' transcripts in the project folder: one .srt file each, listed in the episode file.

    MySaga.esaga/transcripts/<episode id>-<n>.srt

The episode file lists, for each transcript, its rush, its .srt file, its language and the audio file's size and
modification time. A missing or damaged .srt file only loses that transcript (the rush is transcribed again).
"""

import os
from pathlib import Path

from easy_saga.audio.srt_file import read_srt, write_srt
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.project.project_model import Episode, Project

TRANSCRIPTS_FOLDER_NAME = "transcripts"
_TEMPORARY_SUFFIX = ".tmp"


def rush_transcripts_to_json(episode: Episode) -> list[dict]:
    """The episode file's list of transcripts (their .srt files are written by `write_transcript_files`)."""
    return [
        {
            "rush_path": transcript.rush_path,
            "srt_file": _get_srt_file_name(episode.episode_id, transcript_index),
            "language": transcript.language,
            "file_size": transcript.file_size,
            "file_modified_ns": transcript.file_modified_ns,
        }
        for transcript_index, transcript in enumerate(episode.rush_transcripts)
    ]


def write_transcript_files(project_folder: Path, episode: Episode) -> None:
    """Write the episode's .srt files (each to a temporary file first, then renamed over the old one)."""
    transcripts_folder = project_folder / TRANSCRIPTS_FOLDER_NAME
    for transcript_index, transcript in enumerate(episode.rush_transcripts):
        transcripts_folder.mkdir(parents=True, exist_ok=True)
        srt_path = transcripts_folder / _get_srt_file_name(episode.episode_id, transcript_index)
        temporary_path = srt_path.with_name(srt_path.name + _TEMPORARY_SUFFIX)
        temporary_path.write_text(write_srt(transcript.segments), encoding="utf-8")
        os.replace(temporary_path, srt_path)


def read_rush_transcripts(project_folder: Path, json_episode: dict) -> tuple[RushTranscript, ...]:
    """The transcripts listed in an episode file, read from their .srt files (unreadable ones are left out)."""
    transcripts = []
    for json_transcript in json_episode.get("rush_transcripts", []):
        try:
            srt_path = project_folder / TRANSCRIPTS_FOLDER_NAME / str(json_transcript["srt_file"])
            transcripts.append(
                RushTranscript(
                    rush_path=str(json_transcript["rush_path"]),
                    language=str(json_transcript.get("language", "")),
                    file_size=int(json_transcript["file_size"]),
                    file_modified_ns=int(json_transcript["file_modified_ns"]),
                    segments=read_srt(srt_path.read_text(encoding="utf-8")),
                )
            )
        except (KeyError, TypeError, ValueError, OSError):
            continue  # this rush will be transcribed again
    return tuple(transcripts)


def delete_removed_transcript_files(project_folder: Path, project: Project) -> None:
    """Delete the .srt files no episode lists any more (removed rushes or episodes)."""
    transcripts_folder = project_folder / TRANSCRIPTS_FOLDER_NAME
    if not transcripts_folder.is_dir():
        return
    kept_file_names = {
        _get_srt_file_name(episode.episode_id, transcript_index)
        for episode in project.episodes
        for transcript_index in range(len(episode.rush_transcripts))
    }
    for srt_path in transcripts_folder.glob("*.srt"):
        if srt_path.name not in kept_file_names:
            srt_path.unlink(missing_ok=True)


def _get_srt_file_name(episode_id: str, transcript_index: int) -> str:
    return f"{episode_id}-{transcript_index + 1}.srt"
