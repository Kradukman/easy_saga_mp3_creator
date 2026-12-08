"""The Finish feature's part of an episode file: the finished episode's audio, its subtitles, its tags.

    "finish": {
        "audio_path": "…/Episode 6.mp3", "srt_path": "…/Episode 6.srt",
        "transcript": {…},              (transcript_storage: the speech to text, in transcripts/<id>-final.srt)
        "subtitles": {"signature": "…", "rows": [{"start": 1.2, "end": 3.4, "kind": "dialog", …}]},
        "tags": {"title": "…", "artist": "…", …} or null
    }

A damaged row or tag is left out (the analysis or the proposal makes it again); an episode saved before Finish has
none of it.
"""

from dataclasses import asdict, fields
from pathlib import Path

from easy_saga.core.episode.finish.episode_tags import EpisodeTags
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, SubtitleRow, SubtitleStatus
from easy_saga.core.episode.finish.finish_script_items import SubtitleKind
from easy_saga.core.project.project_model import Episode
from easy_saga.core.project.transcript_storage import (
    final_transcript_to_json,
    final_voices_to_json,
    read_final_transcript,
    read_final_voices,
    read_word_span,
)

_FINISH_KEY = "finish"


def finish_to_json(episode: Episode) -> dict:
    """The episode's Finish part, JSON-ready."""
    return {
        "audio_path": episode.final_audio_path,
        "srt_path": episode.final_srt_path,
        "transcript": final_transcript_to_json(episode),
        "subtitles": {
            "signature": episode.final_subtitles.signature,
            "rows": [_row_to_json(row) for row in episode.final_subtitles.rows],
        },
        "tags": _tags_to_json(episode.final_tags) if episode.final_tags else None,
        "voices": final_voices_to_json(episode),
    }


def read_finish_fields(project_folder: Path, json_episode: dict) -> dict:
    """The Episode fields of the Finish part of an episode file (to give to `dataclasses.replace`)."""
    json_finish = json_episode.get(_FINISH_KEY)
    if not isinstance(json_finish, dict):
        return {}
    json_subtitles = json_finish.get("subtitles") or {}
    return {
        "final_audio_path": str(json_finish.get("audio_path", "")),
        "final_srt_path": str(json_finish.get("srt_path", "")),
        "final_transcript": read_final_transcript(project_folder, json_finish.get("transcript")),
        "final_subtitles": FinalSubtitles(
            tuple(row for row in map(_row_from_json, json_subtitles.get("rows", [])) if row is not None),
            str(json_subtitles.get("signature", "")),
        ),
        "final_tags": _tags_from_json(json_finish.get("tags")),
        "final_voices": read_final_voices(project_folder, json_finish.get("voices")),
    }


def _row_to_json(row: SubtitleRow) -> dict:
    return {
        "start": row.start_seconds,
        "end": row.end_seconds,
        "kind": row.kind.value,
        "status": row.status.value,
        "speaker": row.speaker,
        "text": row.text,
        "line_index": row.script_line_index,
        "heard": row.heard_text,
        "similarity": row.similarity,
        "edited": row.is_edited,
        "checked": row.is_checked,
        **({"part": list(row.script_part)} if row.script_part else {}),
    }


def _row_from_json(json_row: object) -> SubtitleRow | None:
    if not isinstance(json_row, dict):
        return None
    try:
        line_index = json_row.get("line_index")
        return SubtitleRow(
            start_seconds=float(json_row["start"]),
            end_seconds=float(json_row["end"]),
            kind=SubtitleKind(json_row["kind"]),
            status=SubtitleStatus(json_row["status"]),
            speaker=str(json_row.get("speaker", "")),
            text=str(json_row.get("text", "")),
            script_line_index=int(line_index) if line_index is not None else None,
            heard_text=str(json_row.get("heard", "")),
            similarity=float(json_row.get("similarity", 0.0)),
            is_edited=bool(json_row.get("edited", False)),
            is_checked=bool(json_row.get("checked", False)),
            script_part=read_word_span(json_row.get("part")),
        )
    except (KeyError, TypeError, ValueError):
        return None


def _tags_to_json(tags: EpisodeTags) -> dict:
    json_tags = asdict(tags)
    json_tags["actors"] = list(tags.actors)
    return json_tags


def _tags_from_json(json_tags: object) -> EpisodeTags | None:
    if not isinstance(json_tags, dict):
        return None
    values = {}
    for tag_field in fields(EpisodeTags):
        value = json_tags.get(tag_field.name)
        if tag_field.name == "actors":
            values["actors"] = tuple(str(actor) for actor in value or [])
        elif tag_field.name in ("track_number", "track_total"):
            values[tag_field.name] = int(value) if isinstance(value, int) else None
        else:
            values[tag_field.name] = str(value or "")
    return EpisodeTags(**values)
