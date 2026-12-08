"""The montage's "track per rush" layout, and the cutting of a rush's clip shared by every layout.

With `TakesLayout.TRACK_PER_RUSH`, each character's folder holds one track per rush the character speaks in, named
"<character> – <rush file name>": a rush where an actor plays two characters gives two tracks, one in each folder. The
clips are not aligned with the script or the other tracks: each sits at its own time in the rush (widened by the
margin), so the tracks cut from one rush stay in sync. Every kind the user selected is placed, each clip named
"<kind>: <text>" and colored as its kind; no track is muted.

The kind of a clip: Blooper, Outtake (its kind, or its voice set aside), Bad, Improvisation, Not a take as marked; a
clip of no kind (or Good) is a good take when it is linked to a dialog of the script, else not a take.
Its character: the speaker of its dialog when it is linked to one; else (not a take, outtake, blooper…) the character
of the nearest linked clip before it in the rush, then after it, from the same voice first when the voices are known.
A clip of a rush without any linked clip is left out.
"""

from collections.abc import Mapping, Sequence
from dataclasses import replace
from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.montage.montage_model import MontageClip, MontageNames, MontageOptions, MontageTrack
from easy_saga.core.episode.rushes.dialog_coverage import VoiceCharacters, find_voice_character, find_voice_characters
from easy_saga.core.episode.rushes.rush_gain import RushGain, get_gain_db_at
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind, is_outtake, resolve_clip_link
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

_CLIP_NAME_LENGTH = 40  # characters of the text shown as the clip's name
_KINDS_AS_MARKED = frozenset({TakeKind.BAD, TakeKind.IMPROVISATION, TakeKind.NOT_A_TAKE})


def build_rush_tracks(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    gains_by_path: Mapping[str, RushGain],
    names: MontageNames,
    options: MontageOptions,
    character_names: Mapping[str, str] | None = None,
) -> dict[str, list[MontageTrack]]:
    """Each speaker's tracks, one per rush it speaks in (the rushes in their order), each with the clips of the
    included kinds at their rush times. `character_names`: the name each speaker's tracks begin with (else the
    speaker)."""
    dialogs_by_index = {dialog_line.line_index: dialog_line for dialog_line in dialog_lines}
    tracks_by_speaker: dict[str, list[MontageTrack]] = {}
    for transcript in transcripts:
        clips_by_speaker = _build_speaker_clips(transcript, dialogs_by_index, gains_by_path, names, options)
        for speaker, clips in clips_by_speaker.items():
            character_name = (character_names or {}).get(speaker, speaker)
            track_name = f"{character_name} – {Path(transcript.rush_path).stem}"
            tracks_by_speaker.setdefault(speaker, []).append(MontageTrack(track_name, tuple(clips)))
    return tracks_by_speaker


def cut_rush_clip(
    rush_path: str,
    segment: SubtitleSegment,
    rush_gain: RushGain,
    margin_seconds: float,
    speech_position_seconds: float,
    name: str,
) -> MontageClip:
    """A clip of a rush widened by the margin on both sides (never before the rush's start), placed so that its speech
    starts at `speech_position_seconds`; its gain is the rush's at the clip's middle."""
    clip_start_seconds = max(0.0, segment.start_seconds - margin_seconds)
    clip_end_seconds = segment.end_seconds + margin_seconds
    middle_seconds = (segment.start_seconds + segment.end_seconds) / 2
    return MontageClip(
        rush_path,
        clip_start_seconds,
        clip_end_seconds - clip_start_seconds,
        speech_position_seconds - (segment.start_seconds - clip_start_seconds),
        get_gain_db_at(rush_gain, middle_seconds),
        name,
    )


def build_clip_name(text: str) -> str:
    """The beginning of a text, as a clip's name."""
    if len(text) <= _CLIP_NAME_LENGTH:
        return text
    return text[:_CLIP_NAME_LENGTH].rstrip() + "…"


def _build_speaker_clips(
    transcript: RushTranscript,
    dialogs_by_index: Mapping[int, DialogLine],
    gains_by_path: Mapping[str, RushGain],
    names: MontageNames,
    options: MontageOptions,
) -> dict[str, list[MontageClip]]:
    """The rush's clips of the included kinds, by speaker (in order of their first clip), at their rush times."""
    linked_dialogs = _find_linked_dialogs(transcript, dialogs_by_index)
    voice_characters = find_voice_characters(transcript, tuple(dialogs_by_index.values()), {})
    rush_gain = gains_by_path.get(transcript.rush_path, RushGain())
    clips_by_speaker: dict[str, list[MontageClip]] = {}
    for row, segment in enumerate(transcript.segments):
        take_kind = _get_clip_kind(transcript, row, linked_dialogs[row] is not None)
        speaker = _find_speaker(transcript, row, linked_dialogs, voice_characters)
        if not options.is_kind_included(take_kind) or speaker is None:
            continue
        dialog_line = linked_dialogs[row]
        text = dialog_line.text if dialog_line is not None else segment.text
        clip = cut_rush_clip(
            transcript.rush_path,
            segment,
            rush_gain,
            options.clip_margin_seconds,
            segment.start_seconds,  # at its time in the rush
            f"{names.get_kind_label(take_kind)}: {build_clip_name(text)}",
        )
        clip = replace(clip, color=options.colors.get_kind_color(take_kind))
        clips_by_speaker.setdefault(speaker, []).append(clip)
    return clips_by_speaker


def _find_linked_dialogs(
    transcript: RushTranscript, dialogs_by_index: Mapping[int, DialogLine]
) -> list[DialogLine | None]:
    """The dialog of the script each clip is linked to (an outtake never is), or None."""
    dialog_texts = {line_index: dialog_line.text for line_index, dialog_line in dialogs_by_index.items()}
    linked_dialogs: list[DialogLine | None] = []
    for row, clip_marks in enumerate(transcript.clip_marks):
        line_index = None
        if clip_marks.link is not None and not is_outtake(transcript, row):
            line_index = resolve_clip_link(clip_marks.link, dialog_texts)
        linked_dialogs.append(dialogs_by_index[line_index] if line_index is not None else None)
    return linked_dialogs


def _get_clip_kind(transcript: RushTranscript, row: int, is_linked: bool) -> TakeKind:
    """The kind a clip is placed as (see the module's docstring)."""
    marked_kind = transcript.clip_marks[row].kind
    if marked_kind == TakeKind.BLOOPER:
        return TakeKind.BLOOPER
    if is_outtake(transcript, row):
        return TakeKind.OUTTAKE
    if marked_kind in _KINDS_AS_MARKED:
        return marked_kind
    return TakeKind.GOOD if is_linked else TakeKind.NOT_A_TAKE


def _find_speaker(
    transcript: RushTranscript, row: int, linked_dialogs: list[DialogLine | None], voice_characters: VoiceCharacters
) -> str | None:
    """The speaker of the clip's dialog, else the one character its voice plays, else of the nearest linked clip:
    before it, then after it; of the same voice first (when known), then of any voice. None when no clip of the rush
    is linked."""
    if linked_dialogs[row] is not None:
        return linked_dialogs[row].speaker
    voice = transcript.clip_marks[row].voice
    voice_character = find_voice_character(voice_characters, voice)
    if voice_character is not None:
        return voice_character
    rows_before = range(row - 1, -1, -1)
    rows_after = range(row + 1, len(linked_dialogs))
    voices_to_match = (voice, None) if voice is not None else (None,)
    for voice_to_match in voices_to_match:
        for nearby_rows in (rows_before, rows_after):
            speaker = _find_first_speaker(transcript, nearby_rows, linked_dialogs, voice_to_match)
            if speaker is not None:
                return speaker
    return None


def _find_first_speaker(
    transcript: RushTranscript,
    rows: Sequence[int],
    linked_dialogs: list[DialogLine | None],
    voice: int | None,
) -> str | None:
    """The speaker of the first linked clip among `rows` (said by `voice`, when given)."""
    for row in rows:
        dialog_line = linked_dialogs[row]
        if dialog_line is not None and (voice is None or transcript.clip_marks[row].voice == voice):
            return dialog_line.speaker
    return None
