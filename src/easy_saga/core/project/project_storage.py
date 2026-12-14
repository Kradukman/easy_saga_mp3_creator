"""Save and load a project folder.

    MySaga.esaga/
      project.json          name, episode order, global characters, custom layouts
      episodes/<id>.json    one episode: its lines with formatting, analyses, user's decisions
      sources/<id>.<ext>    copy of each imported file (reference only, never read again)
      transcripts/<id>-<n>.srt  the rushes' transcripts (see transcript_storage.py)

Each file is written to a temporary file first, then renamed over the old one, so a
crash never leaves a half-written file. Only changed episodes need to be rewritten.
A damaged episode file does not stop the project from opening: it is reported instead.
"""

import hashlib
import json
import shutil
from dataclasses import dataclass, replace
from pathlib import Path

from easy_saga.core.common.file_writing import write_json_atomically
from easy_saga.core.episode.montage.plugin_chains import PluginChain
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain
from easy_saga.core.episode.script.analysis.script_analyzer import RULES_VERSION, classify_again
from easy_saga.core.episode.script.analysis.type_corrections import type_corrections_from_json, type_corrections_to_json
from easy_saga.core.episode.script.character_identity import character_decisions_from_json, character_decisions_to_json
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.episode.script.editing.page_layouts import (
    DEFAULT_LAYOUT_KEY,
    page_layout_from_json,
    page_layout_to_json,
)
from easy_saga.core.episode.script.loaded_script import LoadedScript
from easy_saga.core.episode.script.script_structure import structure_decisions_from_json, structure_decisions_to_json
from easy_saga.core.episode.script.text_format import episode_formatting_from_json, episode_formatting_to_json
from easy_saga.core.episode.sound_design.sound_recommendations import (
    sound_recommendations_from_json,
    sound_recommendations_to_json,
)
from easy_saga.core.project.analyzed_script_json import (
    AnalyzedScriptJsonError,
    analysis_from_json,
    analysis_to_json,
    loaded_script_from_json,
    loaded_script_to_json,
)
from easy_saga.core.project.finish_storage import finish_to_json, read_finish_fields
from easy_saga.core.project.project_model import (
    Actor,
    ActorContact,
    Episode,
    EpisodeSource,
    Project,
    ProjectCharacter,
    RecordingSetup,
)
from easy_saga.core.project.transcript_storage import (
    delete_removed_transcript_files,
    read_rush_transcripts,
    rush_transcripts_to_json,
    write_transcript_files,
)
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin

# The version of the files this app writes; an older file is brought up to it when read (`_EPISODE_MIGRATIONS`, and
# the project-level plugins of version 1 in `load_project`). 2: an episode's rushes are always a list ("rush_paths").
FORMAT_VERSION = 2
PROJECT_FOLDER_SUFFIX = ".esaga"
PROJECT_FILE_NAME = "project.json"
EPISODES_FOLDER_NAME = "episodes"
SOURCES_FOLDER_NAME = "sources"


class ProjectFileError(Exception):
    """The project cannot be opened (missing, damaged, or made by a newer version of the app)."""


@dataclass(frozen=True)
class LoadedProject:
    """A project read from its folder.

    Attributes:
        project: Everything that could be read.
        unreadable_episode_files: Names of the episode files that are damaged (left out).
    """

    project: Project
    unreadable_episode_files: tuple[str, ...] = ()


def save_project(project_folder: Path, project: Project, changed_episode_ids: set[str] | None = None) -> None:
    """Write the project file and the episodes (all, or only the changed ones).

    Episode files of removed episodes are deleted; imported files are copied once into sources/.

    Raises:
        OSError: the folder cannot be written.
    """
    episodes_folder = project_folder / EPISODES_FOLDER_NAME
    episodes_folder.mkdir(parents=True, exist_ok=True)
    for episode in project.episodes:
        if changed_episode_ids is None or episode.episode_id in changed_episode_ids:
            _write_json_file(episodes_folder / _get_episode_file_name(episode.episode_id), episode_to_json(episode))
            _copy_source_file(project_folder, episode)
            write_transcript_files(project_folder, episode)
    _write_json_file(project_folder / PROJECT_FILE_NAME, _project_to_json(project))
    _delete_removed_episode_files(episodes_folder, project)
    delete_removed_transcript_files(project_folder, project)


def load_project(project_folder: Path) -> LoadedProject:
    """Read a project folder.

    Raises:
        ProjectFileError: project.json is missing, damaged or from a newer version.
    """
    json_project = _read_json_file(project_folder / PROJECT_FILE_NAME)
    try:
        episode_entries = list(json_project["episodes"])
        characters = tuple(
            _character_from_json(json_character) for json_character in json_project.get("characters", [])
        )
        page_layouts = tuple(
            page_layout
            for page_layout in (
                page_layout_from_json(json_layout) for json_layout in json_project.get("page_layouts", [])
            )
            if page_layout is not None
        )
        project_name = str(json_project.get("name", project_folder.stem))
        actors = tuple(_actor_from_json(json_actor) for json_actor in json_project.get("actors", []))
        dismissed_similar_pairs = tuple(
            tuple(sorted((str(first_name), str(second_name))))
            for first_name, second_name in json_project.get("dismissed_similar_pairs", [])
        )
        dictionary_words = tuple(str(word) for word in json_project.get("dictionary_words", []))
        reaper_track_kinds = tuple((str(name), str(kind)) for name, kind in json_project.get("reaper_track_kinds", []))
        # Version 1 kept the plugins with the characters; they go to each episode once, then are saved there.
        is_version_1 = json_project["format_version"] == 1
        older_chains = _read_project_level_chains(json_project.get("characters", [])) if is_version_1 else []
    except (KeyError, TypeError, ValueError) as error:
        raise ProjectFileError(f"Damaged project file: {error}") from error
    episodes, unreadable_episode_files = _load_episodes(project_folder, episode_entries)
    episodes = tuple(_with_older_chains(episode, older_chains) for episode in episodes)
    project = Project(
        name=project_name,
        episodes=episodes,
        characters=characters,
        page_layouts=page_layouts,
        actors=actors,
        dismissed_similar_pairs=dismissed_similar_pairs,
        dictionary_words=dictionary_words,
        reaper_track_kinds=reaper_track_kinds,
    )
    return LoadedProject(project, unreadable_episode_files)


def build_episode_source(script_path: Path) -> EpisodeSource:
    """Remember where a script was imported from, and a hash of its content.

    Raises:
        OSError: the file cannot be read.
    """
    file_hash = hashlib.sha1(script_path.read_bytes()).hexdigest()
    return EpisodeSource(str(script_path.resolve()), script_path.suffix.lstrip(".").lower(), file_hash)


def is_project_folder(folder: Path) -> bool:
    """True if the folder holds a project file."""
    return (folder / PROJECT_FILE_NAME).is_file()


# ----- Episodes -----------------------------------------------------------------


def episode_to_json(episode: Episode) -> dict:
    """An episode as a JSON-ready dictionary (the lines are written once for both analyses)."""
    is_automatic_same = episode.automatic_script == episode.rule_based_script
    return {
        "format_version": FORMAT_VERSION,
        "rules_version": RULES_VERSION,
        "episode_id": episode.episode_id,
        "title": episode.title,
        "source": _source_to_json(episode.source),
        "page_layout_key": episode.page_layout_key,
        "is_text_edited": episode.is_text_edited,
        "export_path": episode.export_path,
        "formatting": episode_formatting_to_json(episode.formatting),
        "rush_paths": list(episode.rush_paths),
        "rush_transcripts": rush_transcripts_to_json(episode),
        "rush_gains": {
            rush_path: [[passage.start_seconds, passage.end_seconds, passage.gain_db] for passage in rush_gain.passages]
            for rush_path, rush_gain in episode.rush_gains
        },
        "sound_recommendations": sound_recommendations_to_json(episode.sound_recommendations),
        "linking_signature": episode.linking_signature,
        "montage_projects": list(episode.montage_project_paths),
        "followed_reaper_project": episode.followed_reaper_project,
        "plugin_chains": [_plugin_chain_to_json(chain) for chain in episode.plugin_chains],
        "finish": finish_to_json(episode),
        "script": loaded_script_to_json(episode.rule_based_script.loaded_script),
        "rule_based_analysis": analysis_to_json(episode.rule_based_script),
        "automatic_analysis": None if is_automatic_same else analysis_to_json(episode.automatic_script),
        "type_corrections": type_corrections_to_json(list(episode.type_corrections)),
        "character_decisions": character_decisions_to_json(episode.character_decisions),
        "structure_decisions": structure_decisions_to_json(episode.structure_decisions),
    }


def episode_from_json(json_episode: dict) -> Episode:
    """Rebuild an episode, without analyzing anything again.

    Raises:
        ProjectFileError: the episode is damaged or from a newer version.
    """
    _check_format_version(json_episode)
    json_episode = _migrate_episode(json_episode)
    try:
        loaded_script = loaded_script_from_json(json_episode["script"])
        rule_based_script, automatic_script = _read_analyses(json_episode, loaded_script)
        script_lines = loaded_script.lines
        return Episode(
            episode_id=str(json_episode["episode_id"]),
            title=str(json_episode["title"]),
            rule_based_script=rule_based_script,
            automatic_script=automatic_script,
            type_corrections=tuple(type_corrections_from_json(json_episode.get("type_corrections", []), script_lines)),
            character_decisions=character_decisions_from_json(
                json_episode.get("character_decisions", {}), script_lines
            ),
            structure_decisions=structure_decisions_from_json(
                json_episode.get("structure_decisions", {}), script_lines
            ),
            is_text_edited=bool(json_episode.get("is_text_edited", False)),
            source=_source_from_json(json_episode.get("source")),
            page_layout_key=str(json_episode.get("page_layout_key", DEFAULT_LAYOUT_KEY)),
            export_path=str(json_episode.get("export_path", "")),
            formatting=episode_formatting_from_json(json_episode.get("formatting")),
            rush_paths=_rush_paths_from_json(json_episode),
            rush_gains=_rush_gains_from_json(json_episode.get("rush_gains", {})),
            sound_recommendations=sound_recommendations_from_json(json_episode.get("sound_recommendations")),
            linking_signature=str(json_episode.get("linking_signature", "")),
            montage_project_paths=tuple(str(path) for path in json_episode.get("montage_projects", [])),
            followed_reaper_project=str(json_episode.get("followed_reaper_project", "")),
            plugin_chains=tuple(
                PluginChain(
                    str(json_chain["character_id"]),
                    str(json_chain.get("setup_id", "")),
                    _plugins_from_json(json_chain.get("plugins", [])),
                    str(json_chain.get("place_key", "")),
                )
                for json_chain in json_episode.get("plugin_chains", [])
            ),
        )
    except (KeyError, TypeError, ValueError, AttributeError, AnalyzedScriptJsonError) as error:
        raise ProjectFileError(f"Damaged episode: {error}") from error


def _read_analyses(json_episode: dict, loaded_script: LoadedScript) -> tuple[AnalyzedScript, AnalyzedScript]:
    """The rule-based and the automatic (AI) analyses as saved; classified again by the current rules when they were
    saved with older ones and the text was not edited (an edited text holds the user's own types). The AI analysis is
    then left to be refined again (its answers are cached)."""
    rule_based_script = analysis_from_json(json_episode["rule_based_analysis"], loaded_script)
    is_text_edited = bool(json_episode.get("is_text_edited", False))
    if json_episode.get("rules_version", 1) < RULES_VERSION and not is_text_edited:
        rule_based_script = classify_again(rule_based_script)
        return rule_based_script, rule_based_script
    json_automatic_analysis = json_episode.get("automatic_analysis")
    if json_automatic_analysis is None:
        return rule_based_script, rule_based_script
    return rule_based_script, analysis_from_json(json_automatic_analysis, loaded_script)


def _rush_paths_from_json(json_episode: dict) -> tuple[str, ...]:
    return tuple(str(rush_path) for rush_path in json_episode.get("rush_paths", []))


def _migrate_episode(json_episode: dict) -> dict:
    """The episode's JSON brought up to `FORMAT_VERSION`, one version after the other (the file is not changed: the
    next save writes the new version)."""
    format_version = json_episode["format_version"]
    while format_version < FORMAT_VERSION:
        json_episode = _EPISODE_MIGRATIONS[format_version](json_episode)
        format_version += 1
    return {**json_episode, "format_version": format_version}


def _migrate_episode_1_to_2(json_episode: dict) -> dict:
    """Version 1 could keep a single rush ("rush_path", before several rushes): it becomes the list "rush_paths"."""
    if "rush_paths" in json_episode:
        return json_episode
    single_rush_path = str(json_episode.get("rush_path", ""))
    return {**json_episode, "rush_paths": [single_rush_path] if single_rush_path else []}


# The step from each version to the next: version → function giving the next version's JSON.
_EPISODE_MIGRATIONS = {1: _migrate_episode_1_to_2}


def _rush_gains_from_json(json_rush_gains: object) -> tuple[tuple[str, RushGain], ...]:
    """The rushes' volume changes (an episode saved before them has none)."""
    if not isinstance(json_rush_gains, dict):
        return ()
    return tuple(
        (
            str(rush_path),
            RushGain(tuple(GainPassage(float(start), float(end), float(gain_db)) for start, end, gain_db in passages)),
        )
        for rush_path, passages in json_rush_gains.items()
    )


def _load_episodes(project_folder: Path, episode_entries: list) -> tuple[tuple[Episode, ...], tuple[str, ...]]:
    """The episodes listed in project.json, in order; damaged ones are reported, not loaded."""
    episodes = []
    unreadable_episode_files = []
    for episode_entry in episode_entries:
        episode_file_name = _get_episode_file_name(
            str(episode_entry.get("id", "")) if isinstance(episode_entry, dict) else ""
        )
        try:
            json_episode = _read_json_file(project_folder / EPISODES_FOLDER_NAME / episode_file_name)
            episode = episode_from_json(json_episode)
            rush_transcripts = read_rush_transcripts(project_folder, json_episode)
            finish_fields = read_finish_fields(project_folder, json_episode)
            episodes.append(replace(episode, rush_transcripts=rush_transcripts, **finish_fields))
        except ProjectFileError:
            unreadable_episode_files.append(episode_file_name)
    return tuple(episodes), tuple(unreadable_episode_files)


def _get_episode_file_name(episode_id: str) -> str:
    return f"{episode_id}.json"


def _copy_source_file(project_folder: Path, episode: Episode) -> None:
    """Keep a copy of the imported file in the project, once (a missing original is skipped)."""
    if episode.source is None:
        return
    copied_path = project_folder / SOURCES_FOLDER_NAME / f"{episode.episode_id}.{episode.source.file_format}"
    original_path = Path(episode.source.original_path)
    if copied_path.exists() or not original_path.exists():
        return
    copied_path.parent.mkdir(parents=True, exist_ok=True)
    if original_path.is_dir():  # .rtfd "files" are folders on macOS
        shutil.copytree(original_path, copied_path)
    else:
        shutil.copy2(original_path, copied_path)


def _delete_removed_episode_files(episodes_folder: Path, project: Project) -> None:
    kept_file_names = {_get_episode_file_name(episode.episode_id) for episode in project.episodes}
    for episode_path in episodes_folder.glob("*.json"):
        if episode_path.name not in kept_file_names:
            episode_path.unlink(missing_ok=True)


def _source_to_json(source: EpisodeSource | None) -> dict | None:
    if source is None:
        return None
    return {"original_path": source.original_path, "file_format": source.file_format, "sha1": source.sha1}


def _source_from_json(json_source: object) -> EpisodeSource | None:
    if not isinstance(json_source, dict):
        return None
    return EpisodeSource(str(json_source["original_path"]), str(json_source["file_format"]), str(json_source["sha1"]))


# ----- Project file -------------------------------------------------------------


def _project_to_json(project: Project) -> dict:
    return {
        "format_version": FORMAT_VERSION,
        "name": project.name,
        "episodes": [{"id": episode.episode_id, "title": episode.title} for episode in project.episodes],
        "characters": [_character_to_json(character) for character in project.characters],
        "page_layouts": [page_layout_to_json(page_layout) for page_layout in project.page_layouts],
        "actors": [_actor_to_json(actor) for actor in project.actors],
        "dismissed_similar_pairs": [list(dismissed_pair) for dismissed_pair in project.dismissed_similar_pairs],
        "dictionary_words": list(project.dictionary_words),
        "reaper_track_kinds": [list(track_kind) for track_kind in project.reaper_track_kinds],
    }


def _character_to_json(character: ProjectCharacter) -> dict:
    return {
        "id": character.character_id,
        "name": character.name,
        "description": character.description,
        "script_names": list(character.script_names),
        "recording_setups": [
            {
                "id": setup.setup_id,
                "name": setup.name,
                "markers": list(setup.markers),
            }
            for setup in character.recording_setups
        ],
        "staging_markers": list(character.staging_markers),
        "actor_id": character.actor_id,
        "highlight_color": character.highlight_color,
    }


def _character_from_json(json_character: dict) -> ProjectCharacter:
    return ProjectCharacter(
        character_id=str(json_character["id"]),
        name=str(json_character["name"]),
        description=str(json_character.get("description", "")),
        script_names=tuple(str(script_name) for script_name in json_character.get("script_names", [])),
        recording_setups=tuple(
            RecordingSetup(
                str(json_setup["id"]),
                str(json_setup["name"]),
                tuple(str(marker) for marker in json_setup.get("markers", [])),
            )
            for json_setup in json_character.get("recording_setups", [])
        ),
        staging_markers=tuple(str(marker) for marker in json_character.get("staging_markers", [])),
        actor_id=str(json_character.get("actor_id", "")),
        highlight_color=str(json_character.get("highlight_color", "")),
    )


def _read_project_level_chains(json_characters: list) -> list[PluginChain]:
    """The plugins a project saved with its characters and setups before they were kept per episode."""
    older_chains = []
    for json_character in json_characters:
        character_id = str(json_character["id"])
        older_chains.append(PluginChain(character_id, "", _plugins_from_json(json_character.get("plugins", []))))
        for json_setup in json_character.get("recording_setups", []):
            setup_plugins = _plugins_from_json(json_setup.get("plugins", []))
            older_chains.append(PluginChain(character_id, str(json_setup["id"]), setup_plugins))
    return [chain for chain in older_chains if chain.plugins]


def _with_older_chains(episode: Episode, older_chains: list[PluginChain]) -> Episode:
    """The episode with the project-level plugins of the rows it has no chain for (once: then saved per episode)."""
    own_rows = {chain.target for chain in episode.plugin_chains}
    added_chains = tuple(chain for chain in older_chains if chain.target not in own_rows)
    return replace(episode, plugin_chains=episode.plugin_chains + added_chains) if added_chains else episode


def _plugin_chain_to_json(chain: PluginChain) -> dict:
    """A character's, setup's or place's chain (a place's has its key, saved only when set)."""
    json_chain = {
        "character_id": chain.character_id,
        "setup_id": chain.setup_id,
        "plugins": _plugins_to_json(chain.plugins),
    }
    if chain.place_key:
        json_chain["place_key"] = chain.place_key
    return json_chain


def _plugins_to_json(plugins: tuple[ReaperPlugin, ...]) -> list[dict]:
    return [
        {
            "kind": plugin.kind.value,
            "name": plugin.name,
            "developer": plugin.developer,
            "key": plugin.key,
            "uid": plugin.uid,
            "preset": plugin.preset_name,
            "chunk": list(plugin.chunk_lines),
        }
        for plugin in plugins
    ]


def _plugins_from_json(json_plugins: list) -> tuple[ReaperPlugin, ...]:
    """The plugins of a chain as saved (an older project has none; an older chain no preset)."""
    return tuple(
        ReaperPlugin(
            PluginKind(str(json_plugin["kind"])),
            str(json_plugin["name"]),
            str(json_plugin.get("developer", "")),
            str(json_plugin.get("key", "")),
            str(json_plugin.get("uid", "")),
            str(json_plugin.get("preset", "")),
            tuple(str(line) for line in json_plugin.get("chunk", [])),
        )
        for json_plugin in json_plugins
    )


def _actor_to_json(actor: Actor) -> dict:
    return {
        "id": actor.actor_id,
        "name": actor.name,
        "contacts": [{"kind": contact.kind, "value": contact.value} for contact in actor.contacts],
        "notes": actor.notes,
    }


def _actor_from_json(json_actor: dict) -> Actor:
    return Actor(
        actor_id=str(json_actor["id"]),
        name=str(json_actor["name"]),
        contacts=tuple(
            ActorContact(str(json_contact.get("kind", "")), str(json_contact.get("value", "")))
            for json_contact in json_actor.get("contacts", [])
        ),
        notes=str(json_actor.get("notes", "")),
    )


# ----- JSON files ---------------------------------------------------------------


def _write_json_file(file_path: Path, json_content: dict) -> None:
    """Write next to the file, then rename: the old file stays whole until the new one is complete."""
    write_json_atomically(file_path, json_content, indent=1)


def _read_json_file(file_path: Path) -> dict:
    """Content of a project or episode file, checked for its format version.

    Raises:
        ProjectFileError: missing, unreadable, not a JSON object, or newer format.
    """
    try:
        json_content = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        raise ProjectFileError(f"Cannot read {file_path.name}: {error}") from error
    if not isinstance(json_content, dict):
        raise ProjectFileError(f"{file_path.name} is not a project file")
    _check_format_version(json_content)
    return json_content


def _check_format_version(json_content: dict) -> None:
    format_version = json_content.get("format_version")
    if not isinstance(format_version, int) or format_version > FORMAT_VERSION:
        raise ProjectFileError("This project was saved by a newer version of the app")
