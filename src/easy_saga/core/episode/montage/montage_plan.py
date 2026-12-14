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

Or, with a track per rush (`TakesLayout.TRACK_PER_RUSH`, `rush_tracks.py`): the character's folder holds one track
per rush it speaks in, the clips at their time in the rush (not aligned with the script), with the other kinds too
(not a take, outtakes, bloopers) when the user includes them; no setup folders, no track muted.

Every take's clip is named "<kind>: <dialog beginning>" ("Good: Où étais-tu ?") and has its kind's color, in every
layout.

Sound design (when included): a "Sound design" folder after the characters, its tracks re-used the same way: the first
sound to use of each cue on "Sound 1", the second on "Sound 2"…; only "Sound 1" is heard.

Places (when included, not with a track per rush: its clips do not follow the script): `montage_places.py`, each place's
plugins in a container switched on while the montage is in that place (`place_ranges.py`).

Plugins (`MontageOptions.is_plugins_on_folders`): each character's folder gets the character's plugins, each setup
folder the setup's (`MontageOptions.folder_plugins`: the episode's chains, chosen in Edit and Mix ▸ Characters).

Colors (`MontageColors`): the tracks of a Good take, Bad take and Improvisation folder get their kind's color, and every
folder inside Characters (Characters included) the character folder color; Sound design has its own two colors.

Time: the dialogs follow the script, all characters together. Every clip of a dialog starts at the same time (the
user picks one in the editor); the next dialog starts `DIALOG_GAP_SECONDS` after the end of the longest one. A dialog
said in parts (`montage_parts.py`) has its parts one after the other, each `DIALOG_GAP_SECONDS` after the longest take
of the part before; the takes of one part start together and are stacked like a dialog's. A dialog
without any clip takes no time. Each clip is widened by the margin of the options on both sides (never before the
rush's start), its speech staying aligned with the other takes of its dialog. Outtakes, bloopers, "not a take" and
clips linked to no dialog are left out (except with a track per rush). A sound cue takes its own time like a dialog,
between the dialogs around its line: its sounds (whole files) start together and the next dialog starts after the
longest one; a cue without a sound whose length is known takes no time.
"""

from collections.abc import Mapping
from dataclasses import replace

from easy_saga.core.episode.montage.montage_model import (
    BAD_TAG,
    GOOD_TAG,
    IMPROVISATION_TAG,
    TAGS_IN_ORDER,
    MontageClip,
    MontageColors,
    MontageFolder,
    MontageNames,
    MontageOptions,
    MontagePlan,
    MontageTrack,
    TakesLayout,
)
from easy_saga.core.episode.montage.montage_parts import group_takes_by_part
from easy_saga.core.episode.montage.montage_places import build_places_folder
from easy_saga.core.episode.montage.montage_sound_cues import MontageSoundCue
from easy_saga.core.episode.montage.place_ranges import PlacedSlot
from easy_saga.core.episode.montage.plugin_chains import CHARACTER_FOLDER_SETUP_ID
from easy_saga.core.episode.montage.rush_tracks import build_clip_name, build_rush_tracks, cut_rush_clip
from easy_saga.core.episode.rushes.dialog_takes import ClipPlace, list_takes_by_dialog
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript, TakeKind
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.project.project_characters import find_project_character
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.project.recording_setups import EpisodeRecordingSetups

DIALOG_GAP_SECONDS = 0.5
_NORMAL_VOICE_SETUP_ID = ""  # the setup id of the normal voice (see recording_setups.CharacterLine)


# The clips of one dialog (or of one part of a dialog), by tag, in recording order; None leaves a track free (the
# parts of a dialog that also has whole takes go on the tracks after them).
_DialogClips = dict[str, list[MontageClip | None]]
# A dialog's clips: one group for its whole takes, then one per part (only the groups that have clips).
_DialogGroups = list[_DialogClips]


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
    clips_by_dialog, clips_by_cue, placed_slots = _place_clips(
        dialog_lines, transcripts, gains_by_path, included_cues, sound_lengths_by_path or {}, options
    )
    clips_by_dialog = {
        line_index: _put_parts_after_whole_takes(
            [_mark_take_kinds(dialog_clips, names, options.colors) for dialog_clips in dialog_groups]
        )
        for line_index, dialog_groups in clips_by_dialog.items()
    }
    character_folders = _build_character_folders(
        dialog_lines, transcripts, gains_by_path, recording_setups, clips_by_dialog, names, options
    )
    colors = options.colors
    characters_folder = None
    if character_folders:
        characters_folder = MontageFolder(names.characters, tuple(character_folders))
        characters_folder = _color_folder(characters_folder, colors.character_folder)  # the tracks have their kind's
    sound_design_folder = _build_sound_design_folder(clips_by_cue, names)
    if sound_design_folder is not None:
        sound_design_folder = _color_folder(sound_design_folder, colors.sound_folder, colors.sound_track)
    places_folder = None
    if options.places is not None and options.takes_layout != TakesLayout.TRACK_PER_RUSH:
        places_folder = build_places_folder(characters_folder, placed_slots, options.places, names)
    return MontagePlan(characters_folder, options.clip_fade_seconds, sound_design_folder, places_folder)


def _build_character_folders(
    dialog_lines: tuple[DialogLine, ...],
    transcripts: tuple[RushTranscript, ...],
    gains_by_path: Mapping[str, RushGain],
    recording_setups: EpisodeRecordingSetups,
    clips_by_dialog: Mapping[int, _DialogGroups],
    names: MontageNames,
    options: MontageOptions,
) -> list[MontageFolder]:
    """The folder of each character that has clips, in order of first speech: its takes laid out by dialog, or (a
    track per rush) its rushes' tracks."""
    dialogs_by_speaker = _group_dialogs_by_speaker(dialog_lines)
    characters = {
        speaker: find_project_character(recording_setups.characters, speaker) for speaker in dialogs_by_speaker
    }
    character_names = {speaker: character.name if character else speaker for speaker, character in characters.items()}
    is_track_per_rush = options.takes_layout == TakesLayout.TRACK_PER_RUSH
    rush_tracks_by_speaker = (
        build_rush_tracks(transcripts, dialog_lines, gains_by_path, names, options, character_names)
        if is_track_per_rush
        else {}
    )
    character_folders = []
    for speaker, speaker_dialogs in dialogs_by_speaker.items():
        character, character_name = characters[speaker], character_names[speaker]
        if is_track_per_rush:
            character_folder = MontageFolder(character_name, tracks=tuple(rush_tracks_by_speaker.get(speaker, ())))
        else:
            setup_ids = _find_dialog_setup_ids(speaker_dialogs, character, recording_setups)
            character_folder = _build_character_folder(
                character_name, character, speaker_dialogs, setup_ids, clips_by_dialog, names, options
            )
        if character is not None and options.is_plugins_on_folders:
            folder_plugins = options.folder_plugins.get((character.character_id, CHARACTER_FOLDER_SETUP_ID), ())
            character_folder = replace(character_folder, plugins=folder_plugins)
        if character_folder.folders or character_folder.tracks:
            character_folders.append(character_folder)
    return character_folders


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
) -> tuple[dict[int, _DialogGroups], list[list[MontageClip]], list[PlacedSlot]]:
    """Every dialog's included clips by tag, and every cue's sounds (cues without one left out), placed in time in
    the script's order: each dialog or cue starts after the longest clip (its end) of the one before; and the time
    each placed dialog or cue takes (its slot: where the places are heard)."""
    transcripts_by_path = {transcript.rush_path: transcript for transcript in transcripts}
    takes_by_dialog = list_takes_by_dialog(transcripts, dialog_lines, is_improvisation_included=True)
    slots: list[DialogLine | MontageSoundCue] = sorted([*dialog_lines, *sound_cues], key=lambda slot: slot.line_index)
    clips_by_dialog: dict[int, _DialogGroups] = {}
    clips_by_cue: list[list[MontageClip]] = []
    placed_slots: list[PlacedSlot] = []
    position_seconds = 0.0
    for slot in slots:
        if isinstance(slot, MontageSoundCue):
            slot_clips = _build_cue_clips(slot, sound_lengths_by_path, position_seconds)
            if slot_clips:
                clips_by_cue.append(slot_clips)
        else:
            clip_places = takes_by_dialog.get(slot.line_index, [])
            dialog_groups = _build_dialog_groups(
                slot, clip_places, transcripts_by_path, gains_by_path, position_seconds, options
            )
            if dialog_groups:
                clips_by_dialog[slot.line_index] = dialog_groups
            slot_clips = [clip for dialog_clips in dialog_groups for clips in dialog_clips.values() for clip in clips]
        if slot_clips:
            # A clip whose start was cut by the rush's start begins later: the slot lasts until the latest end.
            slot_end_seconds = max(clip.position_seconds + clip.length_seconds for clip in slot_clips)
            placed_slots.append(PlacedSlot(slot.line_index, position_seconds, slot_end_seconds))
            position_seconds = slot_end_seconds + DIALOG_GAP_SECONDS
    return clips_by_dialog, clips_by_cue, placed_slots


def _build_dialog_groups(
    dialog_line: DialogLine,
    clip_places: list[ClipPlace],
    transcripts_by_path: Mapping[str, RushTranscript],
    gains_by_path: Mapping[str, RushGain],
    position_seconds: float,
    options: MontageOptions,
) -> _DialogGroups:
    """The dialog's whole takes and its first part's takes from `position_seconds`, each next part after the longest
    take of the one before."""
    whole_takes, part_groups = group_takes_by_part(clip_places, transcripts_by_path)
    arguments = (transcripts_by_path, gains_by_path)
    groups = [_build_dialog_clips(dialog_line, whole_takes, *arguments, position_seconds, options)]  # maybe empty
    part_position_seconds = position_seconds
    for part_places in part_groups:
        part_clips = _build_dialog_clips(dialog_line, part_places, *arguments, part_position_seconds, options)
        groups.append(part_clips)
        clips = [clip for tag_clips in part_clips.values() for clip in tag_clips]
        if clips:
            part_end_seconds = max(clip.position_seconds + clip.length_seconds for clip in clips)
            part_position_seconds = part_end_seconds + DIALOG_GAP_SECONDS
    return groups if any(groups) else []


def _put_parts_after_whole_takes(dialog_groups: _DialogGroups) -> _DialogGroups:
    """The parts' takes on the tracks after the whole takes' (the whole take is heard; the parts are alternatives),
    by leaving those tracks free in each part's group; the groups without clips left out."""
    if not dialog_groups:
        return []
    whole_clips, *part_groups = dialog_groups
    shifted_parts = [
        {tag: [None] * len(whole_clips.get(tag, [])) + clips for tag, clips in part_clips.items()}
        for part_clips in part_groups
    ]
    return [dialog_clips for dialog_clips in (whole_clips, *shifted_parts) if dialog_clips]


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
            sound_path, 0.0, sound_lengths_by_path[sound_path], position_seconds, 0.0, build_clip_name(sound_cue.text)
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
    margin_seconds = options.clip_margin_seconds
    # The speech of every take starts `margin` after the dialog's position, even when the rush starts too early.
    clip = cut_rush_clip(
        rush_path,
        transcript.segments[row],
        gains_by_path.get(rush_path, RushGain()),
        margin_seconds,
        position_seconds + margin_seconds,
        build_clip_name(dialog_line.text),
    )
    return _get_tag(transcript.clip_marks[row].kind), clip


def _get_tag(kind: TakeKind | None) -> str:
    """The tag folder of a take: a take whose kind is not decided yet counts as a good one."""
    if kind == TakeKind.IMPROVISATION:
        return IMPROVISATION_TAG
    if kind == TakeKind.BAD:
        return BAD_TAG
    return GOOD_TAG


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
    clips_by_dialog: Mapping[int, _DialogGroups],
    names: MontageNames,
    options: MontageOptions,
) -> MontageFolder:
    """A character's folder: its takes (`_lay_out_takes`), inside one folder per setup when it uses more than one."""
    used_setup_ids = _sort_setup_ids(set(setup_ids.values()), character)
    if len(used_setup_ids) == 1:
        dialog_clips = [
            dialog_group
            for dialog_line in speaker_dialogs
            for dialog_group in clips_by_dialog.get(dialog_line.line_index, [])
        ]
        return _lay_out_takes(character_name, character_name, dialog_clips, names, options)
    setups_by_id = {setup.setup_id: setup for setup in character.recording_setups} if character else {}
    setup_folders = []
    for setup_id in used_setup_ids:
        dialog_clips = [
            dialog_group
            for dialog_line in speaker_dialogs
            if setup_ids[dialog_line.line_index] == setup_id
            for dialog_group in clips_by_dialog.get(dialog_line.line_index, [])
        ]
        setup = setups_by_id.get(setup_id)
        setup_name = setup.name if setup else names.normal_voice
        setup_folder = _lay_out_takes(setup_name, f"{character_name} {setup_name}", dialog_clips, names, options)
        if setup is not None and options.is_plugins_on_folders:
            setup_plugins = options.folder_plugins.get((character.character_id, setup.setup_id), ())
            setup_folder = replace(setup_folder, plugins=setup_plugins)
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
    tag_names = {GOOD_TAG: names.good_take, BAD_TAG: names.bad_take, IMPROVISATION_TAG: names.improvisation}
    tag_colors = {GOOD_TAG: colors.good_track, BAD_TAG: colors.bad_track, IMPROVISATION_TAG: colors.improvisation_track}
    tag_folders = []
    for tag in TAGS_IN_ORDER:
        clip_lists = [clips_by_tag[tag] for clips_by_tag in dialog_clips if tag in clips_by_tag]
        if not clip_lists:
            continue
        track_count = max(len(clips) for clips in clip_lists)
        tracks = tuple(
            MontageTrack(
                f"{tag_names[tag]} {track_number + 1}",
                _take_clips_at(clip_lists, track_number),
                is_muted=not (tag == GOOD_TAG and track_number == 0),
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
        [clip for tag in TAGS_IN_ORDER for clip in clips_by_tag.get(tag, [])] for clips_by_tag in dialog_clips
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
    tag_labels = {GOOD_TAG: names.good_label, BAD_TAG: names.bad_label, IMPROVISATION_TAG: names.improvisation_label}
    tag_colors = {GOOD_TAG: colors.good_track, BAD_TAG: colors.bad_track, IMPROVISATION_TAG: colors.improvisation_track}
    return {
        tag: [replace(clip, name=f"{tag_labels[tag]}: {clip.name}", color=tag_colors[tag]) for clip in clips if clip]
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


def _take_clips_at(clip_lists: list[list[MontageClip | None]], track_number: int) -> tuple[MontageClip, ...]:
    """The clip at `track_number` of each dialog that has that many (track 0: every dialog's first clip; a free place,
    None, gives none)."""
    return tuple(
        clips[track_number] for clips in clip_lists if len(clips) > track_number and clips[track_number] is not None
    )
