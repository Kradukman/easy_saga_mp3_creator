"""The rushes' transcripts in the project folder: one .srt file each, listed in the episode file.

    MySaga.esaga/transcripts/<episode id>-<n>.srt
    MySaga.esaga/transcripts/<episode id>-final.srt   (the finished episode's, Finish ▸ SRT Analysis)
    MySaga.esaga/transcripts/<episode id>-final.voices.npz   (the voice of each of its lines: who speaks)

The episode file lists, for each transcript, its rush, its .srt file, its language, the audio file's size and
modification time, what each clip is (`"clips"`: its linked dialog line, kind of take and voice, in the .srt's
order; the .srt stays plain SubRip for other tools), which voices are outtakes (`"outtake_voices"`) and which pairs
of voices the user said are two people (`"different_voice_pairs"`). A missing
or damaged .srt file only loses that transcript.
"""

from pathlib import Path
from typing import IO
from zipfile import BadZipFile

import numpy

from easy_saga.audio.srt_file import read_srt, write_srt
from easy_saga.core.common.file_writing import write_file_atomically, write_text_atomically
from easy_saga.core.episode.finish.heard_voices import HeardVoices
from easy_saga.core.episode.rushes.rush_transcript import NO_MARKS, ClipLink, ClipMarks, RushTranscript, TakeKind
from easy_saga.core.project.project_model import Episode, Project

TRANSCRIPTS_FOLDER_NAME = "transcripts"


def rush_transcripts_to_json(episode: Episode) -> list[dict]:
    """The episode file's list of transcripts (their .srt files are written by `write_transcript_files`)."""
    return [
        {
            "rush_path": transcript.rush_path,
            "srt_file": _get_srt_file_name(episode.episode_id, transcript_index),
            "language": transcript.language,
            "file_size": transcript.file_size,
            "file_modified_ns": transcript.file_modified_ns,
            "clips": [_clip_marks_to_json(clip_marks) for clip_marks in transcript.clip_marks],
            "outtake_voices": sorted(transcript.outtake_voices),
            "different_voice_pairs": [list(voice_pair) for voice_pair in sorted(transcript.different_voice_pairs)],
        }
        for transcript_index, transcript in enumerate(episode.rush_transcripts)
    ]


def final_transcript_to_json(episode: Episode) -> dict | None:
    """The episode file's entry for the finished episode's transcript (its .srt is written by
    `write_transcript_files`); None when there is none."""
    transcript = episode.final_transcript
    if transcript is None:
        return None
    return {
        "audio_path": transcript.rush_path,
        "srt_file": get_final_srt_file_name(episode.episode_id),
        "language": transcript.language,
        "file_size": transcript.file_size,
        "file_modified_ns": transcript.file_modified_ns,
    }


def write_transcript_files(project_folder: Path, episode: Episode) -> None:
    """Write the episode's .srt files (each to a temporary file first, then renamed over the old one)."""
    transcripts_folder = project_folder / TRANSCRIPTS_FOLDER_NAME
    srt_files = [
        (_get_srt_file_name(episode.episode_id, transcript_index), transcript)
        for transcript_index, transcript in enumerate(episode.rush_transcripts)
    ]
    if episode.final_transcript is not None:
        srt_files.append((get_final_srt_file_name(episode.episode_id), episode.final_transcript))
    for srt_file_name, transcript in srt_files:
        transcripts_folder.mkdir(parents=True, exist_ok=True)
        write_text_atomically(transcripts_folder / srt_file_name, write_srt(transcript.segments))
    if episode.final_voices is not None:
        transcripts_folder.mkdir(parents=True, exist_ok=True)
        write_file_atomically(
            transcripts_folder / get_final_voices_file_name(episode.episode_id),
            lambda voices_file: _save_voices(voices_file, episode.final_voices),
        )


def final_voices_to_json(episode: Episode) -> dict | None:
    """The episode file's entry for the finished episode's voices (None when none)."""
    if episode.final_voices is None:
        return None
    return {"file": get_final_voices_file_name(episode.episode_id), "model_key": episode.final_voices.model_key}


def read_final_voices(project_folder: Path, json_voices: object) -> HeardVoices | None:
    """The voices listed in an episode file (None when none, or their file is unreadable: computed again)."""
    if not isinstance(json_voices, dict):
        return None
    try:
        with numpy.load(project_folder / TRANSCRIPTS_FOLDER_NAME / str(json_voices["file"])) as saved:
            return HeardVoices(
                saved["signatures"],
                tuple(float(start) for start in saved["starts"]),
                tuple(float(end) for end in saved["ends"]),
                str(json_voices.get("model_key", "")),
            )
    except (KeyError, TypeError, ValueError, OSError, EOFError, BadZipFile):
        return None


def read_final_transcript(project_folder: Path, json_transcript: object) -> RushTranscript | None:
    """The finished episode's transcript listed in an episode file (None when none, or its .srt is unreadable: it
    will be transcribed again)."""
    if not isinstance(json_transcript, dict):
        return None
    try:
        srt_path = project_folder / TRANSCRIPTS_FOLDER_NAME / str(json_transcript["srt_file"])
        return RushTranscript(
            rush_path=str(json_transcript["audio_path"]),
            language=str(json_transcript.get("language", "")),
            file_size=int(json_transcript["file_size"]),
            file_modified_ns=int(json_transcript["file_modified_ns"]),
            segments=read_srt(srt_path.read_text(encoding="utf-8")),
        )
    except (KeyError, TypeError, ValueError, OSError):
        return None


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
                    clip_marks=tuple(
                        _clip_marks_from_json(json_marks) for json_marks in json_transcript.get("clips", [])
                    ),
                    outtake_voices=frozenset(int(voice) for voice in json_transcript.get("outtake_voices", [])),
                    different_voice_pairs=frozenset(
                        (int(first_voice), int(second_voice))
                        for first_voice, second_voice in json_transcript.get("different_voice_pairs", [])
                    ),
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
    kept_file_names |= {
        get_final_srt_file_name(episode.episode_id) for episode in project.episodes if episode.final_transcript
    }
    kept_file_names |= {
        get_final_voices_file_name(episode.episode_id) for episode in project.episodes if episode.final_voices
    }
    for saved_path in [*transcripts_folder.glob("*.srt"), *transcripts_folder.glob("*.npz")]:
        if saved_path.name not in kept_file_names:
            saved_path.unlink(missing_ok=True)


def _clip_marks_to_json(clip_marks: ClipMarks) -> dict | None:
    if clip_marks == NO_MARKS:
        return None
    return {
        "line_index": clip_marks.link.line_index if clip_marks.link else None,
        "line_text": clip_marks.link.line_text if clip_marks.link else "",
        "kind": clip_marks.kind.value if clip_marks.kind else None,
        "link_by_user": clip_marks.is_link_set_by_user,
        "kind_by_user": clip_marks.is_kind_set_by_user,
        "kept_apart": clip_marks.is_kept_apart,
        "voice": clip_marks.voice,
        **({"part": list(clip_marks.link.part)} if clip_marks.link and clip_marks.link.part else {}),
    }


def _clip_marks_from_json(json_marks: object) -> ClipMarks:
    """A clip's marks (an unknown kind or a damaged entry gives no marks: the automatic linking redoes them)."""
    if not isinstance(json_marks, dict):
        return NO_MARKS
    line_index = json_marks.get("line_index")
    clip_link = None
    if line_index is not None:
        clip_link = ClipLink(
            int(line_index), str(json_marks.get("line_text", "")), read_word_span(json_marks.get("part"))
        )
    kind_value = json_marks.get("kind")
    take_kind = TakeKind(kind_value) if kind_value in {kind.value for kind in TakeKind} else None
    return ClipMarks(
        link=clip_link,
        kind=take_kind,
        is_link_set_by_user=bool(json_marks.get("link_by_user", False)),
        is_kind_set_by_user=bool(json_marks.get("kind_by_user", False)),
        is_kept_apart=bool(json_marks.get("kept_apart", False)),
        voice=int(voice) if isinstance(voice := json_marks.get("voice"), int) else None,
    )


def read_word_span(json_part: object) -> tuple[int, int] | None:
    """A part of a dialog saved as [first, last] (none for a damaged entry, or one saved before parts)."""
    if isinstance(json_part, list) and len(json_part) == 2 and all(isinstance(word, int) for word in json_part):
        return (json_part[0], json_part[1])
    return None


def _get_srt_file_name(episode_id: str, transcript_index: int) -> str:
    return f"{episode_id}-{transcript_index + 1}.srt"


def get_final_srt_file_name(episode_id: str) -> str:
    """The file name of the finished episode's subtitles."""
    return f"{episode_id}-final.srt"


def get_final_voices_file_name(episode_id: str) -> str:
    """The file name of the voices heard in the finished episode."""
    return f"{episode_id}-final.voices.npz"


def _save_voices(voices_file: IO[bytes], voices: HeardVoices) -> None:
    numpy.savez(
        voices_file,
        signatures=voices.signatures,
        starts=numpy.array(voices.starts),
        ends=numpy.array(voices.ends),
    )
