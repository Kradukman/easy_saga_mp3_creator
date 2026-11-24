"""The rough montage of an episode: its rushes' clips laid out as folders and tracks, before any file format.

One folder per character of the episode (in order of first speech); inside it one folder per recording setup when the
character uses more than one in the episode; inside that a Good take, a Bad take and an Improvisation folder. A folder
without clips is left out (a kind the user did not include, a setup or a character without takes). A tag folder has
as many tracks as the largest number of its clips for one dialog: the first clip of each dialog goes on track 1, the
second on track 2…, so the tracks are re-used from dialog to dialog. Every track is muted except the first one of each
Good take folder: the montage plays one take per dialog.

Time: the dialogs follow the script, all characters together. Every clip of a dialog starts at the same time (the
user picks one in the editor); the next dialog starts `DIALOG_GAP_SECONDS` after the end of the longest one. A dialog
without any clip takes no time. Each clip is widened by the margin of the options on both sides (never before the
rush's start), its speech staying aligned with the other takes of its dialog. Outtakes, bloopers, "not a take" and
clips linked to no dialog are left out.
"""

from collections.abc import Mapping
from dataclasses import dataclass

from easy_saga.core.episode.rushes.dialog_matching import ClipPlace, list_takes_by_dialog
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_gain import RushGain, get_gain_db_at
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind
from easy_saga.core.project.project_characters import find_project_character
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups

DIALOG_GAP_SECONDS = 0.5
_CLIP_NAME_LENGTH = 40  # characters of the dialog shown as the clip's name
_NORMAL_VOICE_SETUP_ID = ""  # the setup id of the normal voice (see recording_setups.CharacterLine)
_GOOD, _BAD, _IMPROVISATION = "good", "bad", "improvisation"
_TAGS_IN_ORDER = (_GOOD, _BAD, _IMPROVISATION)


@dataclass(frozen=True)
class MontageNames:
    """The names written in the montage, in the user's language (the tracks are "<tag name> 1", "<tag name> 2"…)."""

    good_take: str = "Good take"
    bad_take: str = "Bad take"
    improvisation: str = "Improvisation"
    normal_voice: str = "Normal voice"


DEFAULT_CLIP_FADE_SECONDS = 0.25


@dataclass(frozen=True)
class MontageOptions:
    """What the user chose for the montage.

    Attributes:
        clip_margin_seconds: Added before the start and after the end of every clip.
        clip_fade_seconds: The fade in and the fade out of every clip.
        is_good_included, is_bad_included, is_improvisation_included: Which kinds of take are placed.
    """

    clip_margin_seconds: float = 0.0
    clip_fade_seconds: float = DEFAULT_CLIP_FADE_SECONDS
    is_good_included: bool = True
    is_bad_included: bool = True
    is_improvisation_included: bool = True

    def is_tag_included(self, tag: str) -> bool:
        included_by_tag = {
            _GOOD: self.is_good_included,
            _BAD: self.is_bad_included,
            _IMPROVISATION: self.is_improvisation_included,
        }
        return included_by_tag[tag]


@dataclass(frozen=True)
class MontageClip:
    """A passage of a rush placed in the montage.

    Attributes:
        rush_path: The audio file (never changed).
        rush_start_seconds: Where the clip starts in the rush.
        length_seconds: Its length.
        position_seconds: Where it starts in the montage.
        gain_db: The rush's volume change at the clip (0 dB when none).
        name: The beginning of its dialog.
    """

    rush_path: str
    rush_start_seconds: float
    length_seconds: float
    position_seconds: float
    gain_db: float
    name: str


@dataclass(frozen=True)
class MontageTrack:
    """An audio track and its clips, in time order; a muted track is not heard in the montage."""

    name: str
    clips: tuple[MontageClip, ...]
    is_muted: bool = False


@dataclass(frozen=True)
class MontageFolder:
    """A folder track: its folders first, then its tracks."""

    name: str
    folders: tuple["MontageFolder", ...] = ()
    tracks: tuple[MontageTrack, ...] = ()

    def list_tracks(self) -> list[MontageTrack]:
        """Every audio track inside, at any depth."""
        tracks = list(self.tracks)
        for folder in self.folders:
            tracks.extend(folder.list_tracks())
        return tracks


@dataclass(frozen=True)
class MontagePlan:
    """The montage: one folder per character; every clip fades in and out over `clip_fade_seconds`."""

    character_folders: tuple[MontageFolder, ...]
    clip_fade_seconds: float = DEFAULT_CLIP_FADE_SECONDS

    def list_tracks(self) -> list[MontageTrack]:
        tracks: list[MontageTrack] = []
        for folder in self.character_folders:
            tracks.extend(folder.list_tracks())
        return tracks

    def count_clips(self) -> int:
        return sum(len(track.clips) for track in self.list_tracks())


# The clips of one dialog, by tag, in recording order.
_DialogClips = dict[str, list[MontageClip]]


def build_montage_plan(
    dialog_lines: tuple[DialogLine, ...],
    transcripts: tuple[RushTranscript, ...],
    gains_by_path: Mapping[str, RushGain],
    recording_setups: EpisodeRecordingSetups,
    names: MontageNames = MontageNames(),
    options: MontageOptions = MontageOptions(),
) -> MontagePlan:
    """The montage of an episode from its script's dialogs (in reading order) and its rushes' linked clips."""
    clips_by_dialog = _place_clips_of_dialogs(dialog_lines, transcripts, gains_by_path, options)
    character_folders = []
    for speaker, speaker_dialogs in _group_dialogs_by_speaker(dialog_lines).items():
        character = find_project_character(recording_setups.characters, speaker)
        setup_ids = _find_dialog_setup_ids(speaker_dialogs, character, recording_setups)
        character_name = character.name if character else speaker
        character_folder = _build_character_folder(
            character_name, character, speaker_dialogs, setup_ids, clips_by_dialog, names
        )
        if character_folder.folders:
            character_folders.append(character_folder)
    return MontagePlan(tuple(character_folders), options.clip_fade_seconds)


def _place_clips_of_dialogs(
    dialog_lines: tuple[DialogLine, ...],
    transcripts: tuple[RushTranscript, ...],
    gains_by_path: Mapping[str, RushGain],
    options: MontageOptions,
) -> dict[int, _DialogClips]:
    """Every dialog's included clips by tag, placed in time: each dialog starts after the longest clip (its end)
    of the one before."""
    transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
    takes_by_dialog = list_takes_by_dialog(transcripts, dialog_lines, is_improvisation_included=True)
    clips_by_dialog: dict[int, _DialogClips] = {}
    position_seconds = 0.0
    for dialog_line in dialog_lines:
        clip_places = takes_by_dialog.get(dialog_line.line_index, [])
        if not clip_places:
            continue
        dialog_clips: _DialogClips = {}
        for clip_place in clip_places:
            tag, clip = _build_clip(
                clip_place, transcripts_by_path, gains_by_path, position_seconds, dialog_line, options
            )
            if options.is_tag_included(tag):
                dialog_clips.setdefault(tag, []).append(clip)
        if not dialog_clips:
            continue
        clips_by_dialog[dialog_line.line_index] = dialog_clips
        # A clip whose start was cut by the rush's start begins later: the dialog lasts until the latest end.
        dialog_end_seconds = max(
            clip.position_seconds + clip.length_seconds for clips in dialog_clips.values() for clip in clips
        )
        position_seconds = dialog_end_seconds + DIALOG_GAP_SECONDS
    return clips_by_dialog


def _build_clip(
    clip_place: ClipPlace,
    transcripts_by_path: Mapping[str, RushTranscript],
    gains_by_path: Mapping[str, RushGain],
    position_seconds: float,
    dialog_line: DialogLine,
    options: MontageOptions,
) -> tuple[str, MontageClip]:
    """One take of a dialog as a clip of the montage, widened by the margin, with its tag."""
    rush_path, row = clip_place
    transcript = transcripts_by_path[rush_path]
    segment = transcript.segments[row]
    middle_seconds = (segment.start_seconds + segment.end_seconds) / 2
    gain_db = get_gain_db_at(gains_by_path.get(rush_path, RushGain()), middle_seconds)
    margin_seconds = options.clip_margin_seconds
    clip_start_seconds = max(0.0, segment.start_seconds - margin_seconds)
    clip_end_seconds = segment.end_seconds + margin_seconds
    # The speech of every take starts `margin` after the dialog's position, even when the rush starts too early.
    cut_margin_seconds = margin_seconds - (segment.start_seconds - clip_start_seconds)
    clip = MontageClip(
        rush_path,
        clip_start_seconds,
        clip_end_seconds - clip_start_seconds,
        position_seconds + cut_margin_seconds,
        gain_db,
        _build_clip_name(dialog_line.text),
    )
    return _get_tag(transcript.clip_marks[row].kind), clip


def _get_tag(kind: TakeKind | None) -> str:
    """The tag folder of a take: a take whose kind is not decided yet counts as a good one."""
    if kind == TakeKind.IMPROVISATION:
        return _IMPROVISATION
    if kind == TakeKind.BAD:
        return _BAD
    return _GOOD


def _build_clip_name(dialog_text: str) -> str:
    if len(dialog_text) <= _CLIP_NAME_LENGTH:
        return dialog_text
    return dialog_text[:_CLIP_NAME_LENGTH].rstrip() + "…"


def _group_dialogs_by_speaker(dialog_lines: tuple[DialogLine, ...]) -> dict[str, list[DialogLine]]:
    """The dialogs of each speaker, the speakers in order of their first dialog."""
    dialogs_by_speaker: dict[str, list[DialogLine]] = {}
    for dialog_line in dialog_lines:
        dialogs_by_speaker.setdefault(dialog_line.speaker, []).append(dialog_line)
    return dialogs_by_speaker


def _find_dialog_setup_ids(
    speaker_dialogs: list[DialogLine],
    character: ProjectCharacter | None,
    recording_setups: EpisodeRecordingSetups,
) -> dict[int, str]:
    """The setup id of each of the speaker's dialogs (by its first line), "" for the normal voice."""
    character_lines = recording_setups.lines_by_character_id.get(character.character_id, ()) if character else ()
    setup_ids: dict[int, str] = {}
    for dialog_line in speaker_dialogs:
        setup_ids[dialog_line.line_index] = _NORMAL_VOICE_SETUP_ID
        for character_line in character_lines:
            if character_line.first_line_index <= dialog_line.line_index <= character_line.last_line_index:
                setup_ids[dialog_line.line_index] = character_line.setup_id
                break
    return setup_ids


def _build_character_folder(
    character_name: str,
    character: ProjectCharacter | None,
    speaker_dialogs: list[DialogLine],
    setup_ids: dict[int, str],
    clips_by_dialog: Mapping[int, _DialogClips],
    names: MontageNames,
) -> MontageFolder:
    """A character's folder: its tag folders, inside one folder per setup when it uses more than one."""
    used_setup_ids = _sort_setup_ids(set(setup_ids.values()), character)
    if len(used_setup_ids) == 1:
        dialog_clips = [clips_by_dialog.get(dialog_line.line_index, {}) for dialog_line in speaker_dialogs]
        return MontageFolder(character_name, _build_tag_folders(dialog_clips, names))
    setup_names = {setup.setup_id: setup.name for setup in character.recording_setups} if character else {}
    setup_folders = []
    for setup_id in used_setup_ids:
        dialog_clips = [
            clips_by_dialog.get(dialog_line.line_index, {})
            for dialog_line in speaker_dialogs
            if setup_ids[dialog_line.line_index] == setup_id
        ]
        setup_name = setup_names.get(setup_id, names.normal_voice)
        tag_folders = _build_tag_folders(dialog_clips, names)
        if tag_folders:
            setup_folders.append(MontageFolder(setup_name, tag_folders))
    return MontageFolder(character_name, tuple(setup_folders))


def _sort_setup_ids(setup_ids: set[str], character: ProjectCharacter | None) -> list[str]:
    """The normal voice first, then the setups in the character's order."""
    known_order = [_NORMAL_VOICE_SETUP_ID]
    if character:
        known_order += [setup.setup_id for setup in character.recording_setups]
    return [setup_id for setup_id in known_order if setup_id in setup_ids]


def _build_tag_folders(dialog_clips: list[_DialogClips], names: MontageNames) -> tuple[MontageFolder, ...]:
    """Good take, Bad take, Improvisation: the folders that have clips, each with its re-used tracks.
    Only the first track of Good take is heard."""
    tag_names = {_GOOD: names.good_take, _BAD: names.bad_take, _IMPROVISATION: names.improvisation}
    tag_folders = []
    for tag in _TAGS_IN_ORDER:
        clip_lists = [clips_by_tag[tag] for clips_by_tag in dialog_clips if tag in clips_by_tag]
        if not clip_lists:
            continue
        track_count = max(len(clips) for clips in clip_lists)
        tracks = tuple(
            MontageTrack(
                f"{tag_names[tag]} {track_number + 1}",
                _take_clips_at(clip_lists, track_number),
                is_muted=not (tag == _GOOD and track_number == 0),
            )
            for track_number in range(track_count)
        )
        tag_folders.append(MontageFolder(tag_names[tag], tracks=tracks))
    return tuple(tag_folders)


def _take_clips_at(clip_lists: list[list[MontageClip]], track_number: int) -> tuple[MontageClip, ...]:
    """The clip at `track_number` of each dialog that has that many (track 0: every dialog's first clip)."""
    return tuple(clips[track_number] for clips in clip_lists if len(clips) > track_number)
