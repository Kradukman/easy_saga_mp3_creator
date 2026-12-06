"""The saga's characters across episodes: link the names found in each script to one global character.

A name spoken in an episode (after that episode's merges and splits) belongs to the
global character whose name, or one of whose script names, has the same identity key
("NELI" and "Neli" are one character). The episodes a character appears in are always
computed from the analyses, never stored, so they cannot get out of date.

The name suggestions use the whole project: each episode gets what the other episodes
know (`list_project_name_knowledge`), and the Characters tab proposes similar global
characters (`find_similar_project_characters`). Each episode is summarized once
(`summarize_episodes`) and the summary is shared by these computations.
"""

from collections.abc import Iterable
from dataclasses import dataclass, replace

from easy_saga.core.project.project_model import (
    CHARACTER_ID_PREFIX,
    Episode,
    Project,
    ProjectCharacter,
    build_corrected_script,
    build_new_id,
)
from easy_saga.core.episode.montage.script_places import build_place_key, list_places
from easy_saga.core.episode.script.name_matching import add_missing_names, name_key
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.character_identity import CharacterDecisions, is_group_name
from easy_saga.core.episode.script.character_suggestions import (
    ProjectNameKnowledge,
    SimilarNamePair,
    SpeakingTurn,
    are_names_similar,
    build_similar_name_pair,
    is_shared_name,
    keep_best_typo_targets,
    list_speaking_turns,
    sort_similar_name_pairs,
)
from easy_saga.core.episode.script.script_overview import CharacterStats, compute_character_stats


@dataclass(frozen=True)
class CharacterAppearance:
    """A character in one episode: how much they speak there.

    Attributes:
        episode_id, episode_title: The episode.
        script_name: The name the character has in that script.
        spoken_line_count: Number of cues.
        word_count: Number of dialog words.
    """

    episode_id: str
    episode_title: str
    script_name: str
    spoken_line_count: int
    word_count: int


@dataclass(frozen=True)
class EpisodeCharacterSummary:
    """What an episode says about its characters, computed once from its corrected analysis.

    Attributes:
        episode: The episode.
        character_stats: Lines and words of each speaking name (group names left out).
        speaking_turns: The cue lines in order, to count who replies to whom.
        corrected_script: The episode's analysis with all the user's decisions applied.
    """

    episode: Episode
    character_stats: tuple[CharacterStats, ...]
    speaking_turns: tuple[SpeakingTurn, ...]
    corrected_script: AnalyzedScript


def summarize_episodes(project: Project) -> list[EpisodeCharacterSummary]:
    """One summary per episode, in episode order (the slow part: each episode's corrections are applied once)."""
    summaries = []
    for episode in project.episodes:
        corrected_script = build_corrected_script(episode)
        character_stats = tuple(
            stats
            for stats in compute_character_stats(corrected_script)
            if not is_group_name(stats.name, episode.character_decisions)
        )
        speaking_turns = tuple(list_speaking_turns(corrected_script))
        summaries.append(EpisodeCharacterSummary(episode, character_stats, speaking_turns, corrected_script))
    return summaries


def find_project_character(characters: tuple[ProjectCharacter, ...], script_name: str) -> ProjectCharacter | None:
    """The global character with this name, or with it among its script names."""
    character_key = name_key(script_name)
    for character in characters:
        character_keys = {name_key(known_name) for known_name in (character.name, *character.script_names)}
        if character_key in character_keys:
            return character
    return None


def map_actor_ids_by_speaker(characters: tuple[ProjectCharacter, ...], speakers: Iterable[str]) -> dict[str, str]:
    """The casting of a script's speakers: the actor id of the global character each name is ("" when not cast or
    not a known character)."""
    actor_ids_by_speaker = {}
    for speaker in speakers:
        character = find_project_character(characters, speaker)
        actor_ids_by_speaker[speaker] = character.actor_id if character else ""
    return actor_ids_by_speaker


def sync_project_characters(project: Project, summaries: list[EpisodeCharacterSummary] | None = None) -> Project:
    """Add a global character for each new speaking name; drop empty ones no episode uses any more.

    A character the user described is kept even when no script names them any more. A script name no episode
    uses any more is forgotten (a merged "Joey" whose cues are gone): typed again later, it is a new character.
    """
    summaries = summaries if summaries is not None else summarize_episodes(project)
    used_name_keys = _list_used_name_keys(summaries)
    characters = [
        replace(
            character,
            script_names=tuple(name for name in character.script_names if name_key(name) in used_name_keys),
        )
        for character in project.characters
    ]
    for summary in summaries:
        for character_stats in summary.character_stats:
            if find_project_character(tuple(characters), character_stats.name) is None:
                characters.append(ProjectCharacter(build_new_id(CHARACTER_ID_PREFIX), character_stats.name))
    appearances_by_id = list_character_appearances(replace(project, characters=tuple(characters)), summaries)
    kept_characters = tuple(
        character
        for character in characters
        if appearances_by_id.get(character.character_id) or character.description.strip()
    )
    return replace(project, characters=kept_characters)


def list_character_appearances(
    project: Project, summaries: list[EpisodeCharacterSummary] | None = None
) -> dict[str, list[CharacterAppearance]]:
    """For each global character id, the episodes they speak in, in episode order."""
    summaries = summaries if summaries is not None else summarize_episodes(project)
    appearances_by_id: dict[str, list[CharacterAppearance]] = {}
    for summary in summaries:
        episode = summary.episode
        for character_stats in summary.character_stats:
            character = find_project_character(project.characters, character_stats.name)
            if character is None:
                continue
            appearance = CharacterAppearance(
                episode.episode_id,
                episode.title,
                character_stats.name,
                character_stats.spoken_line_count,
                character_stats.word_count,
            )
            appearances_by_id.setdefault(character.character_id, []).append(appearance)
    return appearances_by_id


def with_character_changed(project: Project, character_id: str, name: str, description: str) -> Project:
    """Rename or describe a character; an old name stays a script name, so the scripts still match."""
    changed_characters = []
    for character in project.characters:
        if character.character_id == character_id:
            script_names = character.script_names
            is_renamed = name_key(name) != name_key(character.name)
            if is_renamed and character.name not in script_names:
                script_names = script_names + (character.name,)
            character = replace(
                character, name=name.strip() or character.name, description=description, script_names=script_names
            )
        changed_characters.append(character)
    return replace(project, characters=tuple(changed_characters))


def with_character_highlight_color(project: Project, script_name: str, color: str) -> Project:
    """Give the character with this script name its own highlight color ("" goes back to the selection colors).

    A name not known in the project yet becomes a new global character, so its color is kept.
    """
    character = find_project_character(project.characters, script_name)
    if character is None:
        new_character = ProjectCharacter(build_new_id(CHARACTER_ID_PREFIX), script_name, highlight_color=color)
        return replace(project, characters=project.characters + (new_character,))
    changed_characters = tuple(
        replace(known_character, highlight_color=color) if known_character is character else known_character
        for known_character in project.characters
    )
    return replace(project, characters=changed_characters)


def list_highlight_colors(project: Project, script_names: tuple[str, ...]) -> dict[str, str]:
    """Script name -> own highlight color, for the names whose global character has one."""
    colors_by_name = {}
    for script_name in script_names:
        character = find_project_character(project.characters, script_name)
        if character is not None and character.highlight_color:
            colors_by_name[script_name] = character.highlight_color
    return colors_by_name


def with_characters_merged(project: Project, kept_character_id: str, merged_character_id: str) -> Project:
    """The merged character becomes the kept one: its names, description, setups and staging markers go to it."""
    characters_by_id = {character.character_id: character for character in project.characters}
    kept_character = characters_by_id.get(kept_character_id)
    merged_character = characters_by_id.get(merged_character_id)
    if kept_character is None or merged_character is None or kept_character_id == merged_character_id:
        return project
    script_names = tuple(
        dict.fromkeys((*kept_character.script_names, merged_character.name, *merged_character.script_names))
    )
    descriptions = [text for text in (kept_character.description.strip(), merged_character.description.strip()) if text]
    kept_markers = {marker for setup in kept_character.recording_setups for marker in setup.markers}
    added_setups = tuple(
        setup for setup in merged_character.recording_setups if not kept_markers.intersection(setup.markers)
    )
    merged_into_kept = replace(
        kept_character,
        script_names=script_names,
        description="\n".join(descriptions),
        recording_setups=kept_character.recording_setups + added_setups,
        staging_markers=tuple(dict.fromkeys((*kept_character.staging_markers, *merged_character.staging_markers))),
        actor_id=kept_character.actor_id or merged_character.actor_id,
        highlight_color=kept_character.highlight_color or merged_character.highlight_color,
    )
    characters = tuple(
        merged_into_kept if character.character_id == kept_character_id else character
        for character in project.characters
        if character.character_id != merged_character_id
    )
    return replace(project, characters=characters)


def list_project_name_knowledge(
    project: Project, summaries: list[EpisodeCharacterSummary] | None = None
) -> dict[str, ProjectNameKnowledge]:
    """For each episode id, what the *other* episodes know about names (their names, merges, "different" answers,
    places)."""
    summaries = summaries if summaries is not None else summarize_episodes(project)
    dismissed_pairs = _list_all_dismissed_pairs(project)
    same_character_names = tuple(
        (character.name, *character.script_names) for character in project.characters if character.script_names
    )
    place_names_by_episode_id = {
        summary.episode.episode_id: tuple(place.name for place in list_places(summary.corrected_script))
        for summary in summaries
    }  # read once per episode, shared by every other episode's knowledge
    knowledge_by_episode_id = {}
    for summary in summaries:
        other_summaries = [other for other in summaries if other.episode.episode_id != summary.episode.episode_id]
        knowledge_by_episode_id[summary.episode.episode_id] = ProjectNameKnowledge(
            line_counts=_count_lines_by_name(other_summaries),
            merged_names=tuple(
                (variant_name, kept_name, other.episode.title)
                for other in other_summaries
                for variant_name, kept_name in other.episode.character_decisions.merged_names
            ),
            dismissed_pairs=dismissed_pairs,
            same_character_names=same_character_names,
            place_names=add_missing_names(
                (),
                (name for other in other_summaries for name in place_names_by_episode_id[other.episode.episode_id]),
                key=build_place_key,
            ),
        )
    return knowledge_by_episode_id


def find_similar_project_characters(
    project: Project,
    appearances_by_id: dict[str, list[CharacterAppearance]],
    summaries: list[EpisodeCharacterSummary] | None = None,
) -> list[SimilarNamePair]:
    """Global characters that may be the same one written differently (for the Characters tab).

    Line counts are counted over the whole saga; replies are counted in every episode where
    both speak: two characters who reply to each other are not one.
    """
    summaries = summaries if summaries is not None else summarize_episodes(project)
    character_stats = _build_project_character_stats(project, appearances_by_id)
    dismissed_pairs = set(_list_all_dismissed_pairs(project))
    speaking_turns = _list_project_speaking_turns(project, summaries)
    similar_pairs = []
    for first_index, first_stats in enumerate(character_stats):
        for second_stats in character_stats[first_index + 1 :]:
            is_dismissed = tuple(sorted((first_stats.name, second_stats.name))) in dismissed_pairs
            if not is_dismissed and are_names_similar(first_stats.name, second_stats.name):
                similar_pair = build_similar_name_pair(first_stats, second_stats, speaking_turns)
                rare_stats = second_stats if similar_pair.second_name == second_stats.name else first_stats
                similar_pairs.append(replace(similar_pair, known_from_episode=rare_stats.first_scene_title))
    return sort_similar_name_pairs(keep_best_typo_targets(similar_pairs))


def find_other_character(project: Project, old_name: str, new_name: str) -> ProjectCharacter | None:
    """The global character already called `new_name`, when it is not the one called `old_name` (renaming merges them).

    A change of case or spacing ("Tyfus" -> "TYFUS") is the same character: None.
    """
    other_character = find_project_character(project.characters, new_name)
    renamed_character = find_project_character(project.characters, old_name)
    if other_character is None or other_character is renamed_character:
        return None
    return other_character


def with_character_renamed(project: Project, old_name: str, new_name: str) -> Project:
    """The global character called `old_name` is now called `new_name` (the scripts are rewritten by the caller).

    When another character is already called `new_name`, the renamed one is merged into it. `old_name` is no
    longer one of its script names: a new character typed with the old name is a new character.
    """
    renamed_character = find_project_character(project.characters, old_name)
    if renamed_character is None:
        return project
    other_character = find_other_character(project, old_name, new_name)
    if other_character is not None:
        project = with_characters_merged(project, other_character.character_id, renamed_character.character_id)
        kept_character_id = other_character.character_id
    else:
        project = _with_character_name(project, renamed_character.character_id, new_name)
        kept_character_id = renamed_character.character_id
    project = _without_script_name(project, kept_character_id, old_name)
    dismissed_pairs = tuple(
        tuple(sorted((new_name if first == old_name else first, new_name if second == old_name else second)))
        for first, second in project.dismissed_similar_pairs
    )
    return replace(project, dismissed_similar_pairs=dismissed_pairs)


def with_similar_characters_dismissed(project: Project, first_name: str, second_name: str) -> Project:
    """The user said these two characters are different: no episode or tab proposes them again."""
    dismissed_pair = tuple(sorted((first_name, second_name)))
    if dismissed_pair in project.dismissed_similar_pairs:
        return project
    return replace(project, dismissed_similar_pairs=project.dismissed_similar_pairs + (dismissed_pair,))


def _list_used_name_keys(summaries: list[EpisodeCharacterSummary]) -> set[str]:
    """The names the episodes' cues use, as written and after the user's decisions (normalized)."""
    used_names = set()
    for summary in summaries:
        used_names.update(summary.episode.automatic_script.character_names)
        used_names.update(summary.corrected_script.character_names)
    return {name_key(name) for name in used_names}


def _with_character_name(project: Project, character_id: str, name: str) -> Project:
    characters = tuple(
        replace(character, name=name) if character.character_id == character_id else character
        for character in project.characters
    )
    return replace(project, characters=characters)


def _without_script_name(project: Project, character_id: str, script_name: str) -> Project:
    """Drop `script_name` (and its spellings) from the character's script names, unless it is its name."""
    character_key = name_key(script_name)
    changed_characters = []
    for character in project.characters:
        if character.character_id == character_id and name_key(character.name) != character_key:
            kept_names = tuple(name for name in character.script_names if name_key(name) != character_key)
            character = replace(character, script_names=kept_names)
        changed_characters.append(character)
    return replace(project, characters=tuple(changed_characters))


def _build_project_character_stats(
    project: Project, appearances_by_id: dict[str, list[CharacterAppearance]]
) -> list[CharacterStats]:
    """Saga-wide lines of each speaking global character (the first episode goes in the scene field)."""
    character_stats = []
    for character in project.characters:
        appearances = appearances_by_id.get(character.character_id, [])
        is_one_character = not is_group_name(character.name, CharacterDecisions()) and not is_shared_name(
            character.name
        )
        if appearances and is_one_character:
            line_count = sum(appearance.spoken_line_count for appearance in appearances)
            character_stats.append(CharacterStats(character.name, line_count, 0, appearances[0].episode_title))
    return character_stats


def _list_all_dismissed_pairs(project: Project) -> tuple[tuple[str, str], ...]:
    """The "different characters" answers of the Characters tab and of every episode."""
    dismissed_pairs = dict.fromkeys(project.dismissed_similar_pairs)
    for episode in project.episodes:
        dismissed_pairs.update(dict.fromkeys(episode.character_decisions.dismissed_similar_pairs))
    return tuple(dismissed_pairs)


def _count_lines_by_name(summaries: list[EpisodeCharacterSummary]) -> tuple[tuple[str, int, str], ...]:
    """(name, lines in these episodes, first episode where it speaks), one entry per name."""
    counts_by_key: dict[str, list] = {}
    for summary in summaries:
        for character_stats in summary.character_stats:
            character_key = name_key(character_stats.name)
            if character_key not in counts_by_key:
                counts_by_key[character_key] = [character_stats.name, 0, summary.episode.title]
            counts_by_key[character_key][1] += character_stats.spoken_line_count
    return tuple((name, line_count, episode_title) for name, line_count, episode_title in counts_by_key.values())


def _list_project_speaking_turns(project: Project, summaries: list[EpisodeCharacterSummary]) -> list[SpeakingTurn]:
    """Every episode's cue lines in a row, speakers named as global characters.

    The first turn of each episode counts as following a direction: the last speaker of an
    episode does not reply to the first speaker of the next one.
    """
    project_turns = []
    for summary in summaries:
        for turn_index, speaking_turn in enumerate(summary.speaking_turns):
            global_names = tuple(
                _get_global_name(project, speaker_name) for speaker_name in speaking_turn.speaker_names
            )
            follows_direction = speaking_turn.follows_direction or turn_index == 0
            project_turns.append(
                replace(speaking_turn, speaker_names=global_names, follows_direction=follows_direction)
            )
    return project_turns


def _get_global_name(project: Project, script_name: str) -> str:
    character = find_project_character(project.characters, script_name)
    return character.name if character is not None else script_name
