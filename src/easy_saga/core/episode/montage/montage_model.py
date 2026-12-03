"""The montage's data: what the user chooses (names, colors, options) and what the montage holds (folders, tracks,
clips), built by `montage_plan.py` and written by `reaper_project.py`."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from easy_saga.core.common.reaper_plugins import ReaperPlugin
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS

# The tags of the takes placed in the montage: a take's kind, a kind not decided yet counting as good.
GOOD_TAG, BAD_TAG, IMPROVISATION_TAG = "good", "bad", "improvisation"
TAGS_IN_ORDER = (GOOD_TAG, BAD_TAG, IMPROVISATION_TAG)


@dataclass(frozen=True)
class MontageNames:
    """The names written in the montage, in the user's language (the tracks are "<tag name> 1", "<tag name> 2"…)."""

    good_take: str = "Good take"
    bad_take: str = "Bad take"
    improvisation: str = "Improvisation"
    good_label: str = "Good"  # before a clip's name ("Good: Où étais-tu ?")
    bad_label: str = "Bad"
    improvisation_label: str = "Improvisation"
    not_a_take_label: str = "Not a take"  # the other kinds, placed only with a track per rush
    outtake_label: str = "Outtake"
    blooper_label: str = "Blooper"
    normal_voice: str = "Normal voice"
    characters: str = "Characters"
    sound_design: str = "Sound design"
    sound: str = "Sound"

    def get_kind_label(self, take_kind: TakeKind) -> str:
        """The word before the name of a clip of this kind ("Good", "Not a take"…)."""
        labels_by_kind = {
            TakeKind.GOOD: self.good_label,
            TakeKind.BAD: self.bad_label,
            TakeKind.IMPROVISATION: self.improvisation_label,
            TakeKind.NOT_A_TAKE: self.not_a_take_label,
            TakeKind.OUTTAKE: self.outtake_label,
            TakeKind.BLOOPER: self.blooper_label,
        }
        return labels_by_kind[take_kind]


DEFAULT_CLIP_FADE_SECONDS = 0.25


class TakesLayout(Enum):
    """How a character's takes are laid out in its folder."""

    FOLDER_PER_KIND = "folder_per_kind"  # a Good take, Bad take and Improvisation folder
    COLORED_CLIPS = "colored_clips"  # plain tracks "Joe 1"…, the kinds told by the clips' colors
    TRACK_PER_RUSH = "track_per_rush"  # a track per rush the character speaks in, the clips at their rush times


@dataclass(frozen=True)
class MontageColors:
    """The colors of the montage's tracks and folders, "#rrggbb" ("" leaves Reaper's own color): the take tracks in the
    colors of their kind (`take_kind_colors.DEFAULT_TAKE_KIND_COLORS` by default), the character folders dark yellow,
    the sound design greens (its folder darker than its tracks). Not a take, Outtake and Blooper color only clips (a
    track per rush)."""

    good_track: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.GOOD]
    bad_track: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.BAD]
    improvisation_track: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.IMPROVISATION]
    character_folder: str = "#b7950b"
    sound_track: str = "#6fcf97"
    sound_folder: str = "#219653"
    not_a_take_clip: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.NOT_A_TAKE]
    outtake_clip: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.OUTTAKE]
    blooper_clip: str = DEFAULT_TAKE_KIND_COLORS[TakeKind.BLOOPER]

    def get_kind_color(self, take_kind: TakeKind) -> str:
        """The color of a clip (or a take track) of this kind."""
        colors_by_kind = {
            TakeKind.GOOD: self.good_track,
            TakeKind.BAD: self.bad_track,
            TakeKind.IMPROVISATION: self.improvisation_track,
            TakeKind.NOT_A_TAKE: self.not_a_take_clip,
            TakeKind.OUTTAKE: self.outtake_clip,
            TakeKind.BLOOPER: self.blooper_clip,
        }
        return colors_by_kind[take_kind]


@dataclass(frozen=True)
class MontageOptions:
    """What the user chose for the montage.

    Attributes:
        clip_margin_seconds: Added before the start and after the end of every clip.
        clip_fade_seconds: The fade in and the fade out of every clip.
        is_good_included, is_bad_included, is_improvisation_included: Which kinds of take are placed.
        is_not_a_take_included, is_outtake_included, is_blooper_included: Which other clips are placed (only with a
            track per rush: the other layouts place the takes of dialogs).
        is_sound_design_included: The sound cues are placed, in a Sound design folder.
        takes_layout: How each character's takes are laid out (`TakesLayout`).
        is_plugins_on_folders: Each character's plugins on its folder track, each setup's on its setup folder.
        folder_plugins: The plugins of each folder, by (character id, setup id; "" for the character's own folder):
            the episode's chains, or those re-used from an earlier episode (`plugin_chains.py`).
        colors: The colors of the tracks and folders.
    """

    clip_margin_seconds: float = 0.0
    clip_fade_seconds: float = DEFAULT_CLIP_FADE_SECONDS
    is_good_included: bool = True
    is_bad_included: bool = True
    is_improvisation_included: bool = True
    is_not_a_take_included: bool = False
    is_outtake_included: bool = False
    is_blooper_included: bool = False
    is_sound_design_included: bool = False
    takes_layout: TakesLayout = TakesLayout.FOLDER_PER_KIND
    is_plugins_on_folders: bool = False
    folder_plugins: Mapping[tuple[str, str], tuple[ReaperPlugin, ...]] = field(default_factory=dict)
    colors: MontageColors = MontageColors()

    def is_tag_included(self, tag: str) -> bool:
        included_by_tag = {
            GOOD_TAG: self.is_good_included,
            BAD_TAG: self.is_bad_included,
            IMPROVISATION_TAG: self.is_improvisation_included,
        }
        return included_by_tag[tag]

    def is_kind_included(self, take_kind: TakeKind) -> bool:
        """Whether the clips of this kind are placed (with a track per rush)."""
        included_by_kind = {
            TakeKind.GOOD: self.is_good_included,
            TakeKind.BAD: self.is_bad_included,
            TakeKind.IMPROVISATION: self.is_improvisation_included,
            TakeKind.NOT_A_TAKE: self.is_not_a_take_included,
            TakeKind.OUTTAKE: self.is_outtake_included,
            TakeKind.BLOOPER: self.is_blooper_included,
        }
        return included_by_kind[take_kind]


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
    plugins: tuple[ReaperPlugin, ...] = ()  # effects on the folder track, in chain order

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
