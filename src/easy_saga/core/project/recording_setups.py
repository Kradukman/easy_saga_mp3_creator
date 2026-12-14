"""Recording setups of a character: "Jerefa" and "Jerefa VO" are one character, recorded two ways.

A speech carries markers: the qualifiers written with the name ("Jerefa VO", "Zarbi (voix off)")
and the first indication of the speech before any dialog ("(au téléphone)"). A marker that
repeats for a character, or that is a usual setup word, is suggested as a setup. The user
decides: a setup (the actor records it differently: distance, mic, effect) or only staging
(recorded like the normal voice; the montage uses it later). Setups belong to the global
character, so they apply to every episode.
"""

import re
from collections.abc import Callable
from dataclasses import dataclass, field, replace

from easy_saga.core.common.text_folding import fold_accents
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.line_types import is_dialog_type, is_indication_type
from easy_saga.core.episode.script.script_structure import Speech, build_script_structure
from easy_saga.core.project.project_characters import EpisodeCharacterSummary, find_project_character
from easy_saga.core.project.project_model import (
    SETUP_ID_PREFIX,
    Project,
    ProjectCharacter,
    RecordingSetup,
    build_new_id,
)

# A marker seen this many times for a character is suggested even if it is not a usual setup word.
_MIN_REPEATED_MARKER_LINES = 2
# Usual words of a recording setup (normalized: no accents, no punctuation).
_SETUP_WORDS = (
    "vo",
    "voix off",
    "off",
    "hors champ",
    "telephone",
    "phone",
    "radio",
    "talkie",
    "megaphone",
    "haut parleur",
    "interphone",
    "en fond",
    "au loin",
    "micro",
)
_NOT_WORD_PATTERN = re.compile(r"[^\w\s]")
_DIALOG_EXCERPT_LENGTH = 60


@dataclass(frozen=True)
class CharacterLine:
    """One speech of a character, in one episode.

    Attributes:
        episode_id, episode_title: The episode.
        first_line_index, last_line_index: First (the cue) and last lines of the speech in the episode.
        cue_text: The cue line as written ("Jerefa VO").
        dialog_text: What the character says (the dialog parts of the speech).
        markers: Normalized markers of the speech ("vo", "au telephone").
        marker_texts: The same markers as written ("VO", "(au téléphone)").
        setup_id: The recording setup of the speech, "" for the normal voice.
    """

    episode_id: str
    episode_title: str
    first_line_index: int
    last_line_index: int
    cue_text: str
    dialog_text: str
    markers: tuple[str, ...]
    marker_texts: tuple[str, ...]
    setup_id: str


@dataclass(frozen=True)
class SetupSuggestion:
    """A marker that may be a recording setup of the character.

    Attributes:
        marker: Normalized marker ("vo").
        shown_text: The marker as first written ("VO").
        line_count: Lines of the character with this marker, in the whole saga.
        example_line: The first such line ("Jerefa VO: Bonjour…").
    """

    marker: str
    shown_text: str
    line_count: int
    example_line: str


@dataclass(frozen=True)
class EpisodeRecordingSetups:
    """The recording setups as one episode's Characters view shows them.

    Attributes:
        characters: Global characters speaking in the episode (with their setups).
        lines_by_character_id: Their lines in this episode only.
        suggestions_by_character_id: Their setups to review, counted over the whole saga.
    """

    characters: tuple[ProjectCharacter, ...] = ()
    lines_by_character_id: dict[str, tuple[CharacterLine, ...]] = field(default_factory=dict)
    suggestions_by_character_id: dict[str, tuple[SetupSuggestion, ...]] = field(default_factory=dict)


def normalize_marker(marker_text: str) -> str:
    """The identity of a marker: "(V.O.)" -> "vo", "Au Téléphone," -> "au telephone"."""
    text_without_dots = fold_accents(marker_text).replace(".", "")  # "V.O." is one word: "vo"
    return " ".join(_NOT_WORD_PATTERN.sub(" ", text_without_dots).casefold().split())


def list_character_lines(
    project: Project, character: ProjectCharacter, summaries: list[EpisodeCharacterSummary]
) -> list[CharacterLine]:
    """Every speech of the character in the saga, in episode order, with its markers and setup."""
    return list_lines_of_characters(project, (character,), summaries)[character.character_id]


def list_lines_of_characters(
    project: Project, characters: tuple[ProjectCharacter, ...], summaries: list[EpisodeCharacterSummary]
) -> dict[str, list[CharacterLine]]:
    """The lines of several characters at once (each episode's structure is built once), by character id."""
    lines_by_character_id: dict[str, list[CharacterLine]] = {character.character_id: [] for character in characters}
    characters_by_id = {character.character_id: character for character in characters}
    for summary in summaries:
        corrected_script = summary.corrected_script
        structure = build_script_structure(corrected_script, summary.episode.structure_decisions)
        for speech in structure.speeches:
            for character_id in _find_speaking_character_ids(project, speech):
                if character_id in characters_by_id:
                    character_line = _build_character_line(
                        summary, corrected_script, speech, characters_by_id[character_id]
                    )
                    lines_by_character_id[character_id].append(character_line)
    return lines_by_character_id


def count_setup_lines(character_lines: list[CharacterLine]) -> dict[str, int]:
    """Number of lines per setup id ("" for the normal voice)."""
    line_counts: dict[str, int] = {}
    for character_line in character_lines:
        line_counts[character_line.setup_id] = line_counts.get(character_line.setup_id, 0) + 1
    return line_counts


def list_episode_recording_setups(
    project: Project, lines_by_character_id: dict[str, list[CharacterLine]]
) -> dict[str, EpisodeRecordingSetups]:
    """Split the saga-wide lines of the characters by episode (no new analysis), with their suggestions."""
    characters_by_id = {character.character_id: character for character in project.characters}
    setups_by_episode_id: dict[str, EpisodeRecordingSetups] = {
        episode.episode_id: EpisodeRecordingSetups() for episode in project.episodes
    }
    for character_id, character_lines in lines_by_character_id.items():
        character = characters_by_id.get(character_id)
        if character is None:
            continue
        suggestions = tuple(suggest_recording_setups(character, character_lines))
        for episode_id in dict.fromkeys(character_line.episode_id for character_line in character_lines):
            episode_lines = tuple(line for line in character_lines if line.episode_id == episode_id)
            setups_by_episode_id[episode_id] = _with_episode_character(
                setups_by_episode_id[episode_id], character, episode_lines, suggestions
            )
    return setups_by_episode_id


def find_line_setup(markers: tuple[str, ...], character: ProjectCharacter) -> RecordingSetup | None:
    """The setup of a speech with these markers, None for the normal voice."""
    for setup in character.recording_setups:
        if set(markers).intersection(setup.markers):
            return setup
    return None


def suggest_recording_setups(
    character: ProjectCharacter, character_lines: list[CharacterLine]
) -> list[SetupSuggestion]:
    """Markers that may be setups: repeated, or usual setup words; not already decided. Most frequent first."""
    decided_markers = {marker for setup in character.recording_setups for marker in setup.markers}
    decided_markers.update(character.staging_markers)
    suggestions_by_marker: dict[str, SetupSuggestion] = {}
    for character_line in character_lines:
        for marker, marker_text in zip(character_line.markers, character_line.marker_texts, strict=True):
            if marker in decided_markers:
                continue
            suggestion = suggestions_by_marker.get(marker)
            if suggestion is None:
                example_line = f"{character_line.cue_text}: {character_line.dialog_text[:_DIALOG_EXCERPT_LENGTH]}"
                suggestions_by_marker[marker] = SetupSuggestion(marker, marker_text, 1, example_line)
            else:
                suggestions_by_marker[marker] = replace(suggestion, line_count=suggestion.line_count + 1)
    suggestions = [
        suggestion
        for suggestion in suggestions_by_marker.values()
        if suggestion.line_count >= _MIN_REPEATED_MARKER_LINES or _is_setup_word(suggestion.marker)
    ]
    return sorted(suggestions, key=lambda suggestion: -suggestion.line_count)


def with_setup_created(project: Project, character_id: str, marker: str, setup_name: str) -> Project:
    """A new setup of the character, meaning this marker."""
    new_setup = RecordingSetup(build_new_id(SETUP_ID_PREFIX), setup_name, (marker,))
    return _with_character_changed(
        project,
        character_id,
        lambda character: replace(character, recording_setups=character.recording_setups + (new_setup,)),
    )


def with_marker_added_to_setup(project: Project, character_id: str, setup_id: str, marker: str) -> Project:
    """This marker also means an existing setup ("V.O." for the "VO" setup)."""

    def add_marker(character: ProjectCharacter) -> ProjectCharacter:
        setups = tuple(
            replace(setup, markers=setup.markers + (marker,))
            if setup.setup_id == setup_id and marker not in setup.markers
            else setup
            for setup in character.recording_setups
        )
        return replace(character, recording_setups=setups)

    return _with_character_changed(project, character_id, add_marker)


def with_marker_as_staging(project: Project, character_id: str, marker: str) -> Project:
    """Not a setup: the actor records it like the normal voice (it stays an indication for the montage)."""
    return _with_character_changed(
        project,
        character_id,
        lambda character: replace(
            character, staging_markers=tuple(dict.fromkeys((*character.staging_markers, marker)))
        ),
    )


def with_setup_renamed(project: Project, character_id: str, setup_id: str, setup_name: str) -> Project:
    """The project with a character's recording setup renamed; a blank name changes nothing."""

    def rename_setup(character: ProjectCharacter) -> ProjectCharacter:
        setups = tuple(
            replace(setup, name=setup_name) if setup.setup_id == setup_id else setup
            for setup in character.recording_setups
        )
        return replace(character, recording_setups=setups)

    if not setup_name.strip():
        return project
    return _with_character_changed(project, character_id, rename_setup)


def with_setup_removed(project: Project, character_id: str, setup_id: str) -> Project:
    """Remove a setup: its lines go back to the normal voice and its markers are suggested again."""
    return _with_character_changed(
        project,
        character_id,
        lambda character: replace(
            character,
            recording_setups=tuple(setup for setup in character.recording_setups if setup.setup_id != setup_id),
        ),
    )


def _with_episode_character(
    episode_setups: EpisodeRecordingSetups,
    character: ProjectCharacter,
    episode_lines: tuple[CharacterLine, ...],
    suggestions: tuple[SetupSuggestion, ...],
) -> EpisodeRecordingSetups:
    """The episode's setups with one more speaking character."""
    return EpisodeRecordingSetups(
        characters=episode_setups.characters + (character,),
        lines_by_character_id={**episode_setups.lines_by_character_id, character.character_id: episode_lines},
        suggestions_by_character_id={**episode_setups.suggestions_by_character_id, character.character_id: suggestions},
    )


def _with_character_changed(
    project: Project, character_id: str, change_character: Callable[[ProjectCharacter], ProjectCharacter]
) -> Project:
    characters = tuple(
        change_character(character) if character.character_id == character_id else character
        for character in project.characters
    )
    return replace(project, characters=characters)


def _find_speaking_character_ids(project: Project, speech: Speech) -> list[str]:
    """The global characters saying the speech (several for a shared line)."""
    character_ids = []
    for speaker_name in speech.character_names:
        speaker_character = find_project_character(project.characters, speaker_name)
        if speaker_character is not None and speaker_character.character_id not in character_ids:
            character_ids.append(speaker_character.character_id)
    return character_ids


def _build_character_line(
    summary: EpisodeCharacterSummary, corrected_script: AnalyzedScript, speech: Speech, character: ProjectCharacter
) -> CharacterLine:
    script_lines = corrected_script.loaded_script.lines
    marker_texts_by_marker: dict[str, str] = {}
    for marker_text in _find_speech_markers(corrected_script, speech):
        marker_texts_by_marker.setdefault(normalize_marker(marker_text), marker_text)  # first spelling wins
    markers = tuple(marker_texts_by_marker)
    setup = find_line_setup(markers, character)
    return CharacterLine(
        episode_id=summary.episode.episode_id,
        episode_title=summary.episode.title,
        first_line_index=speech.first_line_index,
        last_line_index=speech.last_line_index,
        cue_text=script_lines[speech.first_line_index].text.strip(),
        dialog_text=_collect_speech_dialog(corrected_script, speech),
        markers=markers,
        marker_texts=tuple(marker_texts_by_marker.values()),
        setup_id=setup.setup_id if setup is not None else "",
    )


def _find_speech_markers(corrected_script: AnalyzedScript, speech: Speech) -> list[str]:
    """The indications written with the name, then the first indication before any dialog.

    "Jerefa VO" gives "VO"; "JEREFA" then "(au téléphone)" gives "(au téléphone)"; in an
    edited script, where a qualifier became a direction line of the speech, the same.
    """
    script_lines = corrected_script.loaded_script.lines
    marker_texts = []
    has_marker_after_cue = False
    for line_index in range(speech.first_line_index, speech.last_line_index + 1):
        classified_line = corrected_script.classified_lines[line_index]
        is_cue_line = classified_line.is_cue_line
        for segment in classified_line.segments:
            if is_dialog_type(segment.element_type):
                return [marker_text for marker_text in marker_texts if normalize_marker(marker_text)]
            if not is_indication_type(segment.element_type):
                continue
            if is_cue_line or not has_marker_after_cue:
                marker_texts.append(script_lines[line_index].text[segment.start : segment.end].strip())
                has_marker_after_cue = has_marker_after_cue or not is_cue_line
    return [marker_text for marker_text in marker_texts if normalize_marker(marker_text)]


def _collect_speech_dialog(corrected_script: AnalyzedScript, speech: Speech) -> str:
    script_lines = corrected_script.loaded_script.lines
    dialog_parts = []
    for line_index in range(speech.first_line_index, speech.last_line_index + 1):
        for segment in corrected_script.classified_lines[line_index].dialog_segments:
            dialog_parts.append(script_lines[line_index].text[segment.start : segment.end].strip())
    return " ".join(dialog_parts)


def _is_setup_word(marker: str) -> bool:
    """True if the marker contains a usual setup word ("au telephone" contains "telephone")."""
    marker_words = f" {marker} "
    return any(f" {setup_word} " in marker_words for setup_word in _SETUP_WORDS)
