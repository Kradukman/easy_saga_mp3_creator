"""The montage's data: what the user chooses (names, colors, options) and what the montage holds (folders, tracks,
clips), built by `montage_plan.py` and written by `reaper_project.py`."""

from collections.abc import Mapping
from dataclasses import dataclass, field
from enum import Enum

from easy_saga.core.episode.montage.script_places import PlaceLines
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS
from easy_saga.core.reaper.reaper_envelopes import EnvelopePoint
from easy_saga.core.reaper.reaper_fx_chain import ReaperContainer
from easy_saga.core.reaper.reaper_plugins import ReaperPlugin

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
    places: str = "Places"
    ambiance: str = "ambiance"  # after a place's name: the empty track inside its folder ("Taverne ambiance")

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


class PlacesLayout(Enum):
    """Where the places' effects go: a track per place in a Places folder, or every place on one track; or the same
    as folder tracks, the user adding their ambiance tracks inside."""

    TRACK_PER_PLACE = "track_per_place"
    ONE_TRACK = "one_track"
    FOLDER_PER_PLACE = "folder_per_place"
    ONE_FOLDER = "one_folder"

    @property
    def is_one_track(self) -> bool:
        """Whether every place is on one track (or folder): its routing is a `OneTrackRouting`, else a
        `PlaceTrackRouting`."""
        return self in (PlacesLayout.ONE_TRACK, PlacesLayout.ONE_FOLDER)

    @property
    def is_folder(self) -> bool:
        """Whether the places' effects are on folder tracks, holding the user's ambiance tracks."""
        return self in (PlacesLayout.FOLDER_PER_PLACE, PlacesLayout.ONE_FOLDER)

    @classmethod
    def build(cls, is_one_track: bool, is_folder: bool) -> "PlacesLayout":
        """The layout with every place on one track or a track per place, as tracks or folders."""
        if is_one_track:
            return cls.ONE_FOLDER if is_folder else cls.ONE_TRACK
        return cls.FOLDER_PER_PLACE if is_folder else cls.TRACK_PER_PLACE


class OneTrackRouting(Enum):
    """How the voices reach the places' one track."""

    AROUND_CHARACTERS = "around_characters"  # a Places folder holds Characters: the voices go through its containers
    SEND = "send"  # a Places track receives a send from Characters


class PlaceTrackRouting(Enum):
    """How the voices reach each place's track."""

    SEND_AND_VOLUME = "send_and_volume"  # a send from Characters, heard only in its place (its volume automated)
    SEND = "send"  # a send from Characters, always heard (only the effects' bypass automated)
    NO_SEND = "no_send"  # no send: the user routes the voices


@dataclass(frozen=True)
class MontagePlace:
    """A place of the script and the plugins of its container (Edit and Mix ▸ Places)."""

    key: str
    name: str
    plugins: tuple[ReaperPlugin, ...] = ()


@dataclass(frozen=True)
class MontagePlacesOptions:
    """The places put in the montage: each with its plugins, where the script says each place starts (and its
    scenes), and the layout and routing the user chose."""

    places: tuple[MontagePlace, ...]
    place_lines: PlaceLines
    layout: PlacesLayout = PlacesLayout.TRACK_PER_PLACE
    one_track_routing: OneTrackRouting = OneTrackRouting.AROUND_CHARACTERS
    track_routing: PlaceTrackRouting = PlaceTrackRouting.SEND_AND_VOLUME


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
        places: The places, their plugins and how they are laid out; None: no places in the montage.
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
    places: MontagePlacesOptions | None = None

    def is_tag_included(self, tag: str) -> bool:
        """True when the takes of that tag (good, bad, improvisation) go into the montage."""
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
class MontageReceive:
    """A send a track receives from a folder of the montage (by its name), its volume automated when there are
    points (else always heard)."""

    source_name: str
    volume_points: tuple[EnvelopePoint, ...] = ()


@dataclass(frozen=True)
class MontageTrack:
    """An audio track and its clips, in time order; a muted track is not heard in the montage. Its color is
    "#rrggbb", or "" for Reaper's own. It may hold containers of effects (a place's) and receive sends."""

    name: str
    clips: tuple[MontageClip, ...]
    is_muted: bool = False
    color: str = ""
    containers: tuple[ReaperContainer, ...] = ()
    receives: tuple[MontageReceive, ...] = ()


@dataclass(frozen=True)
class MontageFolder:
    """A folder track: its folders first, then its tracks; its color is "#rrggbb", or "" for Reaper's own. It may
    hold effects and containers, and receive sends."""

    name: str
    folders: tuple["MontageFolder", ...] = ()
    tracks: tuple[MontageTrack, ...] = ()
    color: str = ""
    plugins: tuple[ReaperPlugin, ...] = ()  # effects on the folder track, in chain order
    containers: tuple[ReaperContainer, ...] = ()  # containers of effects after them (the places')
    receives: tuple[MontageReceive, ...] = ()  # sends the folder track receives (a place's folder)

    def list_tracks(self) -> list[MontageTrack]:
        """Every audio track inside, at any depth."""
        tracks = list(self.tracks)
        for folder in self.folders:
            tracks.extend(folder.list_tracks())
        return tracks


@dataclass(frozen=True)
class MontagePlan:
    """The montage: the Characters folder (one folder per character inside), then the Sound design folder, then the
    Places folder (each None when it has nothing); every clip fades in and out over `clip_fade_seconds`. The Places
    folder may hold the Characters folder (the voices go through its containers): it is then first."""

    characters_folder: MontageFolder | None
    clip_fade_seconds: float = DEFAULT_CLIP_FADE_SECONDS
    sound_design_folder: MontageFolder | None = None
    places_folder: MontageFolder | None = None

    @property
    def character_folders(self) -> tuple[MontageFolder, ...]:
        """The folder of each character, inside Characters."""
        return self.characters_folder.folders if self.characters_folder is not None else ()

    def list_folders(self) -> list[MontageFolder]:
        """The folders at the top of the montage, in order: Characters, Sound design, Places; or Places (holding
        Characters), then Sound design."""
        if self.places_folder is not None and self.characters_folder in self.places_folder.folders:
            top_folders = (self.places_folder, self.sound_design_folder)
        else:
            top_folders = (self.characters_folder, self.sound_design_folder, self.places_folder)
        return [folder for folder in top_folders if folder is not None]

    def list_tracks(self) -> list[MontageTrack]:
        """Every track of the plan, folder by folder."""
        tracks: list[MontageTrack] = []
        for folder in self.list_folders():
            tracks.extend(folder.list_tracks())
        return tracks

    def count_clips(self) -> int:
        """Every clip: the takes and the sounds."""
        return sum(len(track.clips) for track in self.list_tracks())

    def count_sound_clips(self) -> int:
        """The number of sound design clips (0 without a sound design folder)."""
        if self.sound_design_folder is None:
            return 0
        return sum(len(track.clips) for track in self.sound_design_folder.list_tracks())
