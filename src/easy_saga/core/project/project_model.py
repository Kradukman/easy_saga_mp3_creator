"""What a project holds: its episodes (script, analysis, user's decisions), global characters and layouts.

Everything is immutable: a change makes a new object, so the UI can keep the
previous one for undo, and saving never sees a half-changed project.
"""

import secrets
from dataclasses import dataclass, field, replace
from pathlib import Path

from easy_saga.core.episode.finish.episode_tags import EpisodeTags
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles
from easy_saga.core.episode.finish.heard_voices import HeardVoices
from easy_saga.core.episode.montage.plugin_chains import PluginChain
from easy_saga.core.episode.rushes.rush_gain import RushGain
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection, apply_type_corrections
from easy_saga.core.episode.script.character_identity import CharacterDecisions, apply_character_decisions
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.editing.page_layouts import DEFAULT_LAYOUT_KEY, ScriptPageLayout
from easy_saga.core.episode.script.editing.script_elements import analyze_script_elements
from easy_saga.core.episode.script.script_structure import StructureDecisions
from easy_saga.core.episode.script.text_format import EpisodeFormatting
from easy_saga.core.episode.sound_design.sound_recommendations import CueRecommendations

_ID_RANDOM_BYTES = 4
EPISODE_ID_PREFIX = "ep_"
CHARACTER_ID_PREFIX = "ch_"
SETUP_ID_PREFIX = "su_"
ACTOR_ID_PREFIX = "ac_"
# Path given to the analysis of a script typed in the app (it has no file).
_TYPED_SCRIPT_SUFFIX = ".fountain"


@dataclass(frozen=True)
class EpisodeSource:
    """The file an episode was imported from (kept for reference: it is never read again).

    Attributes:
        original_path: Where the file was when imported.
        file_format: Lower-case extension without the dot.
        sha1: Hash of the file content, to tell if the file changed since.
    """

    original_path: str
    file_format: str
    sha1: str


@dataclass(frozen=True)
class Episode:
    """One script of the project, with its analysis and everything the user decided.

    Attributes:
        episode_id: Never changes (the episode file is named after it).
        title: Shown on the episode tab.
        rule_based_script: Analysis by the rules (or the typed text, when edited).
        automatic_script: Rules + AI second opinion (same as `rule_based_script` without AI).
        type_corrections, character_decisions, structure_decisions: The user's decisions.
        is_text_edited: The text was typed or changed in the editor: types are the user's.
        source: The imported file, None for a script typed in the app.
        page_layout_key: Layout of the editor (built-in, custom, or original formatting).
        export_path: Last Fountain file the script was exported to, "" if never.
        formatting: The episode's formatting rules (layout changes, characters' and setups' formats).
        rush_paths: The audio files of the Rushes tab, in order (the files are not copied).
        rush_transcripts: The transcripts (speech to text) of those rushes that have one.
        rush_gains: The volume changes of the rushes that have some (rush path, gain); never in the audio files.
        sound_recommendations: The library's sounds proposed for the sound cues, and which are to use.
        linking_signature: What the rushes' links were last computed from (`linking_signature.py`; "": never).
        montage_project_paths: The Reaper projects the app wrote for the episode (generated, or tidied into a new
            file), the latest first.
        plugin_chains: The plugins of the characters' and setups' folder tracks in this episode's montage.
        followed_reaper_project: The Reaper project whose playhead Script ▸ Script follows ("" when none chosen).
        final_audio_path: The finished episode's audio file (Finish), "" when none was given (the file is not copied).
        final_transcript: Its speech to text, None until done.
        final_subtitles: Its subtitles (rows edited and checked by the user), and what they were computed from.
        final_tags: The tags written into it, None until the user saw them.
        final_srt_path: The SRT file its subtitles were last saved to ("" when never).
        final_voices: The voice signature of each line of its transcript (who speaks), None until computed.
    """

    episode_id: str
    title: str
    rule_based_script: AnalyzedScript
    automatic_script: AnalyzedScript
    type_corrections: tuple[TypeCorrection, ...] = ()
    character_decisions: CharacterDecisions = field(default_factory=CharacterDecisions)
    structure_decisions: StructureDecisions = field(default_factory=StructureDecisions)
    is_text_edited: bool = False
    source: EpisodeSource | None = None
    page_layout_key: str = DEFAULT_LAYOUT_KEY
    export_path: str = ""
    formatting: EpisodeFormatting = field(default_factory=EpisodeFormatting)
    rush_paths: tuple[str, ...] = ()
    rush_transcripts: tuple[RushTranscript, ...] = ()
    rush_gains: tuple[tuple[str, RushGain], ...] = ()
    sound_recommendations: tuple[CueRecommendations, ...] = ()
    linking_signature: str = ""
    montage_project_paths: tuple[str, ...] = ()
    plugin_chains: tuple[PluginChain, ...] = ()
    followed_reaper_project: str = ""
    final_audio_path: str = ""
    final_transcript: RushTranscript | None = None
    final_subtitles: FinalSubtitles = field(default_factory=FinalSubtitles)
    final_tags: EpisodeTags | None = None
    final_srt_path: str = ""
    final_voices: HeardVoices | None = None


@dataclass(frozen=True)
class RecordingSetup:
    """A way the actor records a character that needs its own setup ("VO": another distance, another mic).

    Attributes:
        setup_id: Never changes, even when the setup is renamed.
        name: Name shown in the app ("VO").
        markers: Normalized script markers that mean this setup ("vo", "voix off").
    """

    setup_id: str
    name: str
    markers: tuple[str, ...] = ()


@dataclass(frozen=True)
class ProjectCharacter:
    """A character of the saga, shared by all episodes.

    Attributes:
        character_id: Never changes, even when the character is renamed.
        name: Name shown in the app.
        description: Free text written by the user.
        script_names: Other names the character has in scripts ("NELI", an old name...).
        recording_setups: Setups other than the normal voice, for every episode (one actor, one list).
        staging_markers: Markers the user said are not a setup, only staging ("au téléphone").
        actor_id: The actor who plays the character, "" if not cast yet.
        highlight_color: Color of the character's name when highlighted in a script ("#rrggbb"),
            "" to take the next selection color.
    """

    character_id: str
    name: str
    description: str = ""
    script_names: tuple[str, ...] = ()
    recording_setups: tuple[RecordingSetup, ...] = ()
    staging_markers: tuple[str, ...] = ()
    actor_id: str = ""
    highlight_color: str = ""


@dataclass(frozen=True)
class ActorContact:
    """A way to reach an actor.

    Attributes:
        kind: How ("Discord", "Mail", "Forum PM", "Phone"… free text).
        value: The pseudo, address or number.
    """

    kind: str
    value: str


@dataclass(frozen=True)
class Actor:
    """Someone who voices characters of the saga (an actor plays several characters).

    Attributes:
        actor_id: Never changes, even when the actor is renamed.
        name: Name or pseudo shown in the app.
        contacts: Ways to reach them.
        notes: Free text (availability, voice range…).
    """

    actor_id: str
    name: str
    contacts: tuple[ActorContact, ...] = ()
    notes: str = ""


@dataclass(frozen=True)
class Project:
    """A saga: episodes in order, global characters, their actors, the user's own page layouts.

    `dismissed_similar_pairs` holds the pairs of character names said to be different characters
    in the Characters tab (sorted pairs); each episode also keeps its own answers.
    `dictionary_words` are the words the user added to the spelling dictionary (slang, places…), for every episode.
    `reaper_track_kinds` are the kinds the user gave to Reaper tracks when tidying a project (Edit and Mix ▸ Ongoing):
    each track name, folded and without its number, with its kind ("bruitages", "sound_design"), for every episode.
    """

    name: str
    episodes: tuple[Episode, ...] = ()
    characters: tuple[ProjectCharacter, ...] = ()
    page_layouts: tuple[ScriptPageLayout, ...] = ()
    actors: tuple[Actor, ...] = ()
    dismissed_similar_pairs: tuple[tuple[str, str], ...] = ()
    dictionary_words: tuple[str, ...] = ()
    reaper_track_kinds: tuple[tuple[str, str], ...] = ()

    def find_episode(self, episode_id: str) -> Episode | None:
        """The episode of that id, or None."""
        return next((episode for episode in self.episodes if episode.episode_id == episode_id), None)

    def with_episode(self, changed_episode: Episode) -> "Project":
        """Replace the episode with the same id, or add it at the end."""
        if self.find_episode(changed_episode.episode_id) is None:
            return replace(self, episodes=self.episodes + (changed_episode,))
        episodes = tuple(
            changed_episode if episode.episode_id == changed_episode.episode_id else episode
            for episode in self.episodes
        )
        return replace(self, episodes=episodes)

    def without_episode(self, episode_id: str) -> "Project":
        """The project without the episode of that id."""
        return replace(self, episodes=tuple(episode for episode in self.episodes if episode.episode_id != episode_id))


def build_new_id(prefix: str) -> str:
    """A short random id ("ep_7f3a12c4"), unique enough within a project."""
    return prefix + secrets.token_hex(_ID_RANDOM_BYTES)


def build_empty_episode(title: str) -> Episode:
    """A new episode with no text, to be typed in the editor."""
    empty_script = analyze_script_elements([], Path(title + _TYPED_SCRIPT_SUFFIX))
    return Episode(
        episode_id=build_new_id(EPISODE_ID_PREFIX),
        title=title,
        rule_based_script=empty_script,
        automatic_script=empty_script,
        is_text_edited=True,
    )


def build_corrected_script(episode: Episode) -> AnalyzedScript:
    """Automatic analysis + the user's type corrections + the user's character decisions."""
    type_corrected_script = apply_type_corrections(episode.automatic_script, list(episode.type_corrections))
    return apply_character_decisions(type_corrected_script, episode.character_decisions)
