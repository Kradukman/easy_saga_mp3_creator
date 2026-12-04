"""The plugins of a Reaper project's tracks, read back with their settings, and the character each track is for.

A track's effects are its `<FXCHAIN>` chunk: per plugin `BYPASS`, its chunk (`<VST …>`, `<AU …>`, `<JS …>`: its first
line, then its settings as Reaper saved them), then `PRESETNAME "…"` when a preset was chosen, `FLOATPOS`, `FXID`,
`WAK`. Each plugin is read as a `ReaperPlugin` whose `chunk_lines` keep its chunk as it was: written back unchanged
(`reaper_fx_chain.py`), every adjustment comes back. Other kinds (CLAP, DX…) are not read: they are counted.

A track is matched to a character of the project (`match_track`): a character's name or script name in the track's name
as a whole word (as the tidying finds characters' folders), and a setup's name or markers for one of its setups ("Joe
Phone", or a folder "Phone" inside Joe's). A track inside a character's folder without a match of its own is that
character's (or the setup its name says).
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin, split_developer
from easy_saga.core.common.reaper_text import split_reaper_line
from easy_saga.core.episode.montage.plugin_chains import CHARACTER_FOLDER_SETUP_ID
from easy_saga.core.episode.montage.reaper_project_reading import ReaperProject, TrackNode, build_track_tree
from easy_saga.core.episode.script.name_matching import build_whole_word_pattern
from easy_saga.core.project.project_model import ProjectCharacter

# The words of `<VST "VST: name" file 0 "" uid ""` (and of `<AU "AU: name" "Vendor: Name" …`).
_KEY_WORD = 2
_UID_WORD = 5
_NAME_PREFIXES = {"VST3": PluginKind.VST3, "VST3i": PluginKind.VST3, "VST": PluginKind.VST, "VSTi": PluginKind.VST}


@dataclass(frozen=True)
class TrackMatch:
    """The row a track's plugins go to: a character's own folder (`setup_id` "") or one of its setups."""

    character_id: str
    setup_id: str = CHARACTER_FOLDER_SETUP_ID


@dataclass(frozen=True)
class TrackPlugins:
    """A track (or folder) with plugins: where it is, its plugins, how many could not be read, the row proposed."""

    track_index: int
    name: str
    depth: int
    is_folder: bool
    plugins: tuple[ReaperPlugin, ...]
    skipped_count: int
    proposed_match: TrackMatch | None


def read_fx_chain(chain_lines: Sequence[str]) -> tuple[list[ReaperPlugin], int]:
    """The plugins of an `<FXCHAIN>` chunk's stripped lines, in order, and the number of plugins of another kind."""
    plugins: list[ReaperPlugin] = []
    skipped_count = 0
    is_last_read = False  # whether the chunk just closed was read (its PRESETNAME follows it)
    line_index = 1
    while line_index < len(chain_lines) - 1:
        line = chain_lines[line_index]
        if line.startswith("<"):
            end_index = _find_chunk_end(chain_lines, line_index)
            plugin = _read_plugin(chain_lines[line_index:end_index])
            is_last_read = plugin is not None
            if plugin is None:
                skipped_count += 1
            else:
                plugins.append(plugin)
            line_index = end_index + 1
            continue
        if line.startswith("PRESETNAME") and is_last_read:
            plugins[-1] = replace(plugins[-1], preset_name=split_reaper_line(line)[1])
        line_index += 1
    return plugins, skipped_count


def match_track(track_name: str, characters: Sequence[ProjectCharacter]) -> TrackMatch | None:
    """The character (and setup) a track's name is for, or None."""
    for character in characters:
        if build_whole_word_pattern([character.name, *character.script_names]).search(track_name):
            return TrackMatch(character.character_id, _match_setup(track_name, character))
    return None


def has_plugins(project: ReaperProject) -> bool:
    """Whether a track of the project has effects."""
    return any(track.list_fx_chain_lines() for track in project.tracks)


def list_tracks_with_plugins(project: ReaperProject, characters: Sequence[ProjectCharacter]) -> list[TrackPlugins]:
    """Every track or folder of the project with plugins, in order, each with the row proposed for it."""
    found: list[TrackPlugins] = []
    _walk(project, build_track_tree(project.tracks), characters, None, 0, found)
    return sorted(found, key=lambda track_plugins: track_plugins.track_index)


def _walk(
    project: ReaperProject,
    nodes: Sequence[TrackNode],
    characters: Sequence[ProjectCharacter],
    parent_match: TrackMatch | None,
    depth: int,
    found: list[TrackPlugins],
) -> None:
    for node in nodes:
        track = project.tracks[node.index]
        match = match_track(track.name, characters) or _inherit_match(track.name, parent_match, characters)
        plugins, skipped_count = read_fx_chain(track.list_fx_chain_lines())
        if plugins or skipped_count:
            found.append(
                TrackPlugins(node.index, track.name, depth, bool(node.children), tuple(plugins), skipped_count, match)
            )
        _walk(project, node.children, characters, match, depth + 1, found)


def _inherit_match(
    track_name: str, parent_match: TrackMatch | None, characters: Sequence[ProjectCharacter]
) -> TrackMatch | None:
    """Inside a character's folder: that character, and the setup the track's name says (else the folder's)."""
    if parent_match is None:
        return None
    character = next(character for character in characters if character.character_id == parent_match.character_id)
    setup_id = _match_setup(track_name, character)
    return TrackMatch(parent_match.character_id, setup_id or parent_match.setup_id)


def _match_setup(track_name: str, character: ProjectCharacter) -> str:
    for setup in character.recording_setups:
        if build_whole_word_pattern([setup.name, *setup.markers]).search(track_name):
            return setup.setup_id
    return CHARACTER_FOLDER_SETUP_ID


def _find_chunk_end(lines: Sequence[str], start_index: int) -> int:
    """The index of the `>` closing the chunk opened at `start_index`."""
    depth = 0
    for line_index in range(start_index, len(lines)):
        if lines[line_index].startswith("<"):
            depth += 1
        elif lines[line_index] == ">":
            depth -= 1
            if depth == 0:
                return line_index
    return len(lines) - 1


def _read_plugin(chunk_lines: Sequence[str]) -> ReaperPlugin | None:
    """A plugin chunk (its first line, then its settings) as a plugin, or None for a kind not read."""
    words = split_reaper_line(chunk_lines[0])
    tag = words[0].removeprefix("<")
    # A chunk without settings (written so by an older version of the app) is not kept: written again as it was,
    # Reaper could not load the plugin; without it the writer gives the plugin its defaults.
    kept_chunk = tuple(chunk_lines) if len(chunk_lines) > 1 else ()
    if tag == "JS" and len(words) > 1:
        return ReaperPlugin(PluginKind.JS, words[1], "", words[1], chunk_lines=kept_chunk)
    if tag not in ("VST", "AU") or len(words) <= _KEY_WORD:
        return None
    prefix, _separator, full_name = words[1].partition(": ")
    kind = PluginKind.AU if tag == "AU" else _NAME_PREFIXES.get(prefix, PluginKind.VST)
    name, developer = split_developer(full_name or words[1])
    uid = words[_UID_WORD] if tag == "VST" and len(words) > _UID_WORD else ""
    return ReaperPlugin(kind, name, developer, words[_KEY_WORD], uid, chunk_lines=kept_chunk)
