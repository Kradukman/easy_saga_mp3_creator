"""The rough montage of an episode: its rushes' clips laid out as folders and tracks, before any file format.

A "Characters" folder holds one folder per character of the episode (in order of first speech); inside it one folder
per recording setup when the character uses more than one in the episode; inside that a Good take, a Bad take and an
Improvisation folder. A folder without clips is left out (a kind the user did not include, a setup or a character
without takes). A tag folder has as many tracks as the largest number of its clips for one dialog: the first clip of
each dialog goes on track 1, the second on track 2…, so the tracks are re-used from dialog to dialog.
Every track is muted except the first one of each Good take folder: the montage plays one take per dialog.

Or, with plain tracks (`MontageOptions.takes_layout` COLORED_CLIPS): the character's (or setup's) folder
holds plain tracks "Joe 1", "Joe 2"… (inside a setup "Joe Phone 1"…), re-used the same way, each dialog's clips
stacked good, then bad, then improvisation; only the first track is heard.

Every take's clip is named "<kind>: <dialog beginning>" ("Good: Où étais-tu ?") and has its kind's color, in both
layouts.

Sound design (when included): a "Sound design" folder after the characters, its tracks re-used the same way: the first
sound to use of each cue on "Sound 1", the second on "Sound 2"…; only "Sound 1" is heard.

Colors (`MontageColors`): the tracks of a Good take, Bad take and Improvisation folder get their kind's color, and every
folder inside Characters (Characters included) the character folder color; Sound design has its own two colors.

Time: the dialogs follow the script, all characters together. Every clip of a dialog starts at the same time (the
user picks one in the editor); the next dialog starts `DIALOG_GAP_SECONDS` after the end of the longest one. A dialog
without any clip takes no time. Each clip is widened by the margin of the options on both sides (never before the
rush's start), its speech staying aligned with the other takes of its dialog. Outtakes, bloopers, "not a take" and
clips linked to no dialog are left out. A sound cue takes its own time like a dialog, between the dialogs around its
line: its sounds (whole files) start together and the next dialog starts after the longest one; a cue without a sound
whose length is known takes no time.
"""

from collections.abc import Mapping
from dataclasses import dataclass, replace
from enum import Enum

from easy_saga.core.episode.montage.montage_sound_cues import MontageSoundCue
from easy_saga.core.episode.rushes.dialog_matching import ClipPlace, list_takes_by_dialog
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.rushes.rush_gain import RushGain, get_gain_db_at
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS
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
    good_label: str = "Good"  # before a clip's name ("Good: Où étais-tu ?")
    bad_label: str = "Bad"
    improvisation_label: str = "Improvisation"
    normal_voice: str = "Normal voice"
    characters: str = "Characters"
    sound_design: str = "Sound design"
    sound: str = "Sound"


DEFAULT_CLIP_FADE_SECONDS = 0.25


class TakesLayout(Enum):
    """How a character's takes are laid out in its folder."""

    FOLDER_PER_KIND = "folder_per_kind"  # a Good take, Bad take and Improvisation folder
    COLORED_CLIPS = "colored_clips"  # plain tracks "Joe 1"…, the kinds told by the clips' colors


@dataclass(frozen=True)
class MontageColors:
    """The colors of the montage's tracks and folders, "#rrggbb" ("" leaves Reaper's own color): the take tracks in the
    colors of their kind (`take_kind_colors.DEFAULT_TAKE_KIND_COLORS` by default), the character folders dark yellow,
    the sound design greens (its folder darker than its tracks)."""

    good_track: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.GOOD]
    bad_track: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.BAD]
    improvisation_track: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.IMPROVISATION]
    character_folder: str = "#b7950b"
    sound_track: str = "#6fcf97"
    sound_folder: str = "#219653"


@dataclass(frozen=True)
class MontageOptions:
    """What the user chose for the montage.

    Attributes:
        clip_margin_seconds: Added before the start and after the end of every clip.
        clip_fade_seconds: The fade in and the fade out of every clip.
        is_good_included, is_bad_included, is_improvisation_included: Which kinds of take are placed.
        is_sound_design_included: The sound cues are placed, in a Sound design folder.
        takes_layout: How each character's takes are laid out (`TakesLayout`).
        colors: The colors of the tracks and folders.
    """

    clip_margin_seconds: float = 0.0
    clip_fade_seconds: float = DEFAULT_CLIP_FADE_SECONDS
    is_good_included: bool = True
    is_bad_included: bool = True
    is_improvisation_included: bool = True
    is_sound_design_included: bool = False
    takes_layout: TakesLayout = TakesLayout.FOLDER_PER_KIND
    colors: MontageColors = MontageColors()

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
        name: The beginning of its dialog (after its kind for a take: "Good: …").
        color: "#rrggbb" (a take: its kind's color), or "" for its track's.
    """

    rush_path: str
    rush_start_seconds: float
    length_seconds: float
    position_seconds: float
    gain_db: float
    name: str
    color: str = ""


@dataclass(frozen=True)
class MontageTrack:
    """An audio track and its clips, in time order; a muted track is not heard in the montage. Its color is
    "#rrggbb", or "" for Reaper's own."""

    name: str
    clips: tuple[MontageClip, ...]
    is_muted: bool = False
    color: str = ""


@dataclass(frozen=True)
class MontageFolder:
    """A folder track: its folders first, then its tracks; its color is "#rrggbb", or "" for Reaper's own."""

    name: str
    folders: tuple["MontageFolder", ...] = ()
    tracks: tuple[MontageTrack, ...] = ()
    color: str = ""

    def list_tracks(self) -> list[MontageTrack]:
        """Every audio track inside, at any depth."""
        tracks = list(self.tracks)
        for folder in self.folders:
            tracks.extend(folder.list_tracks())
        return tracks


@dataclass(frozen=True)
class MontagePlan:
    """The montage: the Characters folder (one folder per character inside), then the Sound design folder (each None
    when it has no clip); every clip fades in and out over `clip_fade_seconds`."""

    characters_folder: MontageFolder | None
    clip_fade_seconds: float = DEFAULT_CLIP_FADE_SECONDS
    sound_design_folder: MontageFolder | None = None

    @property
    def character_folders(self) -> tuple[MontageFolder, ...]:
        """The folder of each character, inside Characters."""
        return self.characters_folder.folders if self.characters_folder is not None else ()

    def list_folders(self) -> list[MontageFolder]:
        """The folders at the top of the montage, in order: Characters, then Sound design."""
        top_folders = (self.characters_folder, self.sound_design_folder)
        return [folder for folder in top_folders if folder is not None]

    def list_tracks(self) -> list[MontageTrack]:
        tracks: list[MontageTrack] = []
        for folder in self.list_folders():
            tracks.extend(folder.list_tracks())
        return tracks

    def count_clips(self) -> int:
        """Every clip: the takes and the sounds."""
        return sum(len(track.clips) for track in self.list_tracks())

    def count_sound_clips(self) -> int:
        if self.sound_design_folder is None:
            return 0
        return sum(len(track.clips) for track in self.sound_design_folder.list_tracks())


# The clips of one dialog, by tag, in recording order.
_DialogClips = dict[str, list[MontageClip]]


def build_montage_plan(
    dialog_lines: tuple[DialogLine, ...],
    transcripts: tuple[RushTranscript, ...],
    gains_by_path: Mapping[str, RushGain],
    recording_setups: EpisodeRecordingSetups,
    names: MontageNames = MontageNames(),
    options: MontageOptions = MontageOptions(),
    sound_cues: tuple[MontageSoundCue, ...] = (),
    sound_lengths_by_path: Mapping[str, float] | None = None,
) -> MontagePlan:
    """The montage of an episode from its script's dialogs (in reading order) and its rushes' linked clips; with the
    sound design included, its sound cues too (a sound whose length is not in `sound_lengths_by_path` is left out)."""
    included_cues = sound_cues if options.is_sound_design_included else ()
    clips_by_dialog, clips_by_cue = _place_clips(
        dialog_lines, transcripts, gains_by_path, included_cues, sound_lengths_by_path or {}, options
    )
    clips_by_dialog = {
        line_index: _mark_take_kinds(dialog_clips, names, options.colors)
        for line_index, dialog_clips in clips_by_dialog.items()
    }
    character_folders = []
    for speaker, speaker_dialogs in _group_dialogs_by_speaker(dialog_lines).items():
        character = find_project_character(recording_setups.characters, speaker)
        setup_ids = _find_dialog_setup_ids(speaker_dialogs, character, recording_setups)
        character_name = character.name if character else speaker
        character_folder = _build_character_folder(
            character_name, character, speaker_dialogs, setup_ids, clips_by_dialog, names, options
        )
        if character_folder.folders or character_folder.tracks:
            character_folders.append(character_folder)
    colors = options.colors
    characters_folder = None
    if character_folders:
        characters_folder = MontageFolder(names.characters, tuple(character_folders))
        characters_folder = _color_folder(characters_folder, colors.character_folder)  # the tracks have their kind's
    sound_design_folder = _build_sound_design_folder(clips_by_cue, names)
    if sound_design_folder is not None:
        sound_design_folder = _color_folder(sound_design_folder, colors.sound_folder, colors.sound_track)
    return MontagePlan(characters_folder, options.clip_fade_seconds, sound_design_folder)


def _color_folder(folder: MontageFolder, folder_color: str, track_color: str = "") -> MontageFolder:
    """The folder with `folder_color` on it and on every folder inside, and `track_color` on every track inside (when
    given: else the tracks keep theirs)."""
    colored_folders = tuple(_color_folder(child, folder_color, track_color) for child in folder.folders)
    colored_tracks = tuple(replace(track, color=track_color or track.color) for track in folder.tracks)
    return replace(folder, folders=colored_folders, tracks=colored_tracks, color=folder_color)


def _place_clips(
    dialog_lines: tuple[DialogLine, ...],
    transcripts: tuple[RushTranscript, ...],
    gains_by_path: Mapping[str, RushGain],
    sound_cues: tuple[MontageSoundCue, ...],
    sound_lengths_by_path: Mapping[str, float],
    options: MontageOptions,
) -> tuple[dict[int, _DialogClips], list[list[MontageClip]]]:
    """Every dialog's included clips by tag, and every cue's sounds (cues without one left out), placed in time in
    the script's order: each dialog or cue starts after the longest clip (its end) of the one before."""
    transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
    takes_by_dialog = list_takes_by_dialog(transcripts, dialog_lines, is_improvisation_included=True)
    slots: list[DialogLine | MontageSoundCue] = sorted([*dialog_lines, *sound_cues], key=lambda slot: slot.line_index)
    clips_by_dialog: dict[int, _DialogClips] = {}
    clips_by_cue: list[list[MontageClip]] = []
    position_seconds = 0.0
    for slot in slots:
        if isinstance(slot, MontageSoundCue):
            slot_clips = _build_cue_clips(slot, sound_lengths_by_path, position_seconds)
            if slot_clips:
                clips_by_cue.append(slot_clips)
        else:
            clip_places = takes_by_dialog.get(slot.line_index, [])
            dialog_clips = _build_dialog_clips(
                slot, clip_places, transcripts_by_path, gains_by_path, position_seconds, options
            )
            if dialog_clips:
                clips_by_dialog[slot.line_index] = dialog_clips
            slot_clips = [clip for clips in dialog_clips.values() for clip in clips]
        if slot_clips:
            # A clip whose start was cut by the rush's start begins later: the slot lasts until the latest end.
            slot_end_seconds = max(clip.position_seconds + clip.length_seconds for clip in slot_clips)
            position_seconds = slot_end_seconds + DIALOG_GAP_SECONDS
    return clips_by_dialog, clips_by_cue


def _build_dialog_clips(
    dialog_line: DialogLine,
    clip_places: list[ClipPlace],
    transcripts_by_path: Mapping[str, RushTranscript],
    gains_by_path: Mapping[str, RushGain],
    position_seconds: float,
    options: MontageOptions,
) -> _DialogClips:
    """The dialog's takes of the included kinds, by tag, starting at `position_seconds`."""
    dialog_clips: _DialogClips = {}
    for clip_place in clip_places:
        tag, clip = _build_clip(clip_place, transcripts_by_path, gains_by_path, position_seconds, dialog_line, options)
        if options.is_tag_included(tag):
            dialog_clips.setdefault(tag, []).append(clip)
    return dialog_clips


def _build_cue_clips(
    sound_cue: MontageSoundCue, sound_lengths_by_path: Mapping[str, float], position_seconds: float
) -> list[MontageClip]:
    """The cue's sounds whose length is known, each a whole file starting at `position_seconds`, as it sounds."""
    return [
        MontageClip(
            sound_path, 0.0, sound_lengths_by_path[sound_path], position_seconds, 0.0, _build_clip_name(sound_cue.text)
        )
        for sound_path in sound_cue.sound_paths
        if sound_path in sound_lengths_by_path
    ]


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
    options: MontageOptions,
) -> MontageFolder:
    """A character's folder: its takes (`_lay_out_takes`), inside one folder per setup when it uses more than one."""
    used_setup_ids = _sort_setup_ids(set(setup_ids.values()), character)
    if len(used_setup_ids) == 1:
        dialog_clips = [clips_by_dialog.get(dialog_line.line_index, {}) for dialog_line in speaker_dialogs]
        return _lay_out_takes(character_name, character_name, dialog_clips, names, options)
    setup_names = {setup.setup_id: setup.name for setup in character.recording_setups} if character else {}
    setup_folders = []
    for setup_id in used_setup_ids:
        dialog_clips = [
            clips_by_dialog.get(dialog_line.line_index, {})
            for dialog_line in speaker_dialogs
            if setup_ids[dialog_line.line_index] == setup_id
        ]
        setup_name = setup_names.get(setup_id, names.normal_voice)
        setup_folder = _lay_out_takes(setup_name, f"{character_name} {setup_name}", dialog_clips, names, options)
        if setup_folder.folders or setup_folder.tracks:
            setup_folders.append(setup_folder)
    return MontageFolder(character_name, tuple(setup_folders))


def _lay_out_takes(
    folder_name: str,
    track_prefix: str,
    dialog_clips: list[_DialogClips],
    names: MontageNames,
    options: MontageOptions,
) -> MontageFolder:
    """A folder of takes: a folder per kind of take, or plain tracks named "<track_prefix> N"."""
    if options.takes_layout == TakesLayout.FOLDER_PER_KIND:
        return MontageFolder(folder_name, _build_tag_folders(dialog_clips, names, options.colors))
    return MontageFolder(folder_name, tracks=_build_mixed_tracks(track_prefix, dialog_clips))


def _sort_setup_ids(setup_ids: set[str], character: ProjectCharacter | None) -> list[str]:
    """The normal voice first, then the setups in the character's order."""
    known_order = [_NORMAL_VOICE_SETUP_ID]
    if character:
        known_order += [setup.setup_id for setup in character.recording_setups]
    return [setup_id for setup_id in known_order if setup_id in setup_ids]


def _build_tag_folders(
    dialog_clips: list[_DialogClips], names: MontageNames, colors: MontageColors
) -> tuple[MontageFolder, ...]:
    """Good take, Bad take, Improvisation: the folders that have clips, each with its re-used tracks in its kind's
    color. Only the first track of Good take is heard."""
    tag_names = {_GOOD: names.good_take, _BAD: names.bad_take, _IMPROVISATION: names.improvisation}
    tag_colors = {_GOOD: colors.good_track, _BAD: colors.bad_track, _IMPROVISATION: colors.improvisation_track}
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
                color=tag_colors[tag],
            )
            for track_number in range(track_count)
        )
        tag_folders.append(MontageFolder(tag_names[tag], tracks=tracks))
    return tuple(tag_folders)


def _build_mixed_tracks(track_prefix: str, dialog_clips: list[_DialogClips]) -> tuple[MontageTrack, ...]:
    """Plain tracks for every kind of take: each dialog's clips stacked good, bad, then improvisation, the Nth on
    track N; only the first track is heard. The clips' colors tell the kinds apart."""
    clip_lists = [
        [clip for tag in _TAGS_IN_ORDER for clip in clips_by_tag.get(tag, [])] for clips_by_tag in dialog_clips
    ]
    clip_lists = [clips for clips in clip_lists if clips]
    if not clip_lists:
        return ()
    track_count = max(len(clips) for clips in clip_lists)
    return tuple(
        MontageTrack(f"{track_prefix} {track_number + 1}", _take_clips_at(clip_lists, track_number), track_number > 0)
        for track_number in range(track_count)
    )


def _mark_take_kinds(dialog_clips: _DialogClips, names: MontageNames, colors: MontageColors) -> _DialogClips:
    """Each clip named after its kind ("Good: …") and colored as its kind."""
    tag_labels = {_GOOD: names.good_label, _BAD: names.bad_label, _IMPROVISATION: names.improvisation_label}
    tag_colors = {_GOOD: colors.good_track, _BAD: colors.bad_track, _IMPROVISATION: colors.improvisation_track}
    return {
        tag: [replace(clip, name=f"{tag_labels[tag]}: {clip.name}", color=tag_colors[tag]) for clip in clips]
        for tag, clips in dialog_clips.items()
    }


def _build_sound_design_folder(clips_by_cue: list[list[MontageClip]], names: MontageNames) -> MontageFolder | None:
    """The Sound design folder: track N holds the Nth sound of every cue; only the first track is heard. None when no
    cue has a sound."""
    if not clips_by_cue:
        return None
    track_count = max(len(clips) for clips in clips_by_cue)
    tracks = tuple(
        MontageTrack(f"{names.sound} {track_number + 1}", _take_clips_at(clips_by_cue, track_number), track_number > 0)
        for track_number in range(track_count)
    )
    return MontageFolder(names.sound_design, tracks=tracks)


def _take_clips_at(clip_lists: list[list[MontageClip]], track_number: int) -> tuple[MontageClip, ...]:
    """The clip at `track_number` of each dialog that has that many (track 0: every dialog's first clip)."""
    return tuple(clips[track_number] for clips in clip_lists if len(clips) > track_number)
