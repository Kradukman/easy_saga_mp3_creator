"""The plugins of a Reaper project's tracks, read back with their settings, and what each track is for.

A track's effects are its `<FXCHAIN>` chunk: per plugin `BYPASS`, its chunk (`<VST …>`, `<AU …>`, `<JS …>`: its first
line, then its settings as Reaper saved them), then `PRESETNAME "…"` when a preset was chosen, `FLOATPOS`, `FXID`,
an automation envelope or more (`<PARMENV …>`, not a plugin: left out), `WAK`. Each plugin is read as a
`ReaperPlugin` whose `chunk_lines` keep its chunk as it was: written back unchanged (`reaper_fx_chain.py`), every
adjustment comes back. Other kinds (CLAP, DX…) are not read: they are counted. A Reaper 7 container
(`<CONTAINER Container <name>`: its pins, then its own plugins) is a row of its own, under its track
(`TrackPlugins.container_name`).

Each row gets a proposed `ChainTarget`:
- a character of the project (`match_track`): a character's name or script name in the name as a whole word (as the
  tidying finds characters' folders), and a setup's name or markers for one of its setups ("Joe Phone", or a folder
  "Phone" inside Joe's). A track inside a character's folder without a match of its own is that character's (or the
  setup its name says);
- else a place of the script, by its name (`script_places.match_place`): a container the app named after a place;
- a container named after neither goes where its track goes, when the track has no plugins of its own.
"""

from collections.abc import Sequence
from dataclasses import dataclass, replace

from easy_saga.core.episode.montage.plugin_chains import CHARACTER_FOLDER_SETUP_ID, ChainTarget, build_place_target
from easy_saga.core.episode.montage.script_places import ScriptPlace, match_place
from easy_saga.core.episode.script.name_matching import build_whole_word_pattern
from easy_saga.core.project.project_model import ProjectCharacter
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin, split_developer
from easy_saga.core.reaper.reaper_project_reading import ReaperProject, ReaperTrack, TrackNode, build_track_tree
from easy_saga.core.reaper.reaper_text import find_chunk_end, split_reaper_line

# The words of `<VST "VST: name" file 0 "" uid ""` (and of `<AU "AU: name" "Vendor: Name" …`).
_KEY_WORD = 2
_UID_WORD = 5
_NAME_PREFIXES = {"VST3": PluginKind.VST3, "VST3i": PluginKind.VST3, "VST": PluginKind.VST, "VSTi": PluginKind.VST}
_CONTAINER_TAG = "CONTAINER"
_CONTAINER_NAME_WORD = 2  # `<CONTAINER Container Taverne`: Reaper's kind, then the name the user gave
_FX_CHAIN_OPENING = "<FXCHAIN"  # a track's effects (not its input effects, `<FXCHAIN_REC`)
_NOT_PLUGIN_TAGS = ("IN_PINS", "OUT_PINS")  # a container's pins; an envelope's tag ends with "ENV"
_PLUGIN_KIND = "plugin"


@dataclass(frozen=True)
class FxContainer:
    """A container of a chain: its name, its plugins, and how many of them could not be read."""

    name: str
    plugins: tuple[ReaperPlugin, ...]
    skipped_count: int


@dataclass(frozen=True)
class TrackPlugins:
    """A track (or folder) with plugins, or one of its containers (`container_name`): where it is, its plugins, how many
    could not be read, what they are proposed for."""

    track_index: int
    name: str
    depth: int
    is_folder: bool
    plugins: tuple[ReaperPlugin, ...]
    skipped_count: int
    proposed_match: ChainTarget | None
    container_name: str = ""

    @property
    def row_key(self) -> tuple[int, str]:
        """What tells the row apart in the plugins table: the track and its container."""
        return (self.track_index, self.container_name)


def read_fx_chain(
    chain_lines: Sequence[str], containers: list[FxContainer] | None = None
) -> tuple[list[ReaperPlugin], int]:
    """The plugins of an `<FXCHAIN>` chunk's stripped lines, in order, and the number of plugins of another kind.
    A container's plugins are among them, unless `containers` is given: each container is then added to it."""
    plugins: list[ReaperPlugin] = []
    skipped_count = 0
    is_last_read = False  # whether the chunk just closed was read (its PRESETNAME follows it)
    line_index = 1
    while line_index < len(chain_lines) - 1:
        line = chain_lines[line_index]
        if line.startswith("<"):
            end_index = find_chunk_end(chain_lines, line_index)
            chunk_lines = chain_lines[line_index : end_index + 1]
            chunk_kind = _get_chunk_kind(line)
            is_last_read = False
            if chunk_kind == _CONTAINER_TAG:
                container = _read_container(chunk_lines)
                if containers is None:
                    plugins.extend(container.plugins)
                    skipped_count += container.skipped_count
                else:
                    containers.append(container)
            elif chunk_kind == _PLUGIN_KIND:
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


def match_track(track_name: str, characters: Sequence[ProjectCharacter]) -> ChainTarget | None:
    """The character (and setup) a track's name is for, or None."""
    for character in characters:
        if build_whole_word_pattern([character.name, *character.script_names]).search(track_name):
            return ChainTarget(character.character_id, _match_setup(track_name, character))
    return None


def match_name(name: str, characters: Sequence[ProjectCharacter], places: Sequence[ScriptPlace]) -> ChainTarget | None:
    """The character (and setup) a track's or container's name is for, else the place, else None."""
    character_match = match_track(name, characters)
    if character_match is not None:
        return character_match
    place = match_place(name, places)
    return build_place_target(place.key) if place is not None else None


def has_plugins(project: ReaperProject) -> bool:
    """Whether a track of the project has effects."""
    return any(track.list_fx_chain_lines() for track in project.tracks)


def list_tracks_with_plugins(
    project: ReaperProject, characters: Sequence[ProjectCharacter], places: Sequence[ScriptPlace] = ()
) -> list[TrackPlugins]:
    """Every track or folder of the project with plugins, in order, each followed by its containers; each row with
    what it is proposed for. A track without plugins (nor containers) is not listed."""
    found: list[TrackPlugins] = []
    _walk(project, build_track_tree(project.tracks), _Names(tuple(characters), tuple(places)), None, 0, found)
    return sorted(found, key=lambda track_plugins: (track_plugins.track_index, bool(track_plugins.container_name)))


@dataclass(frozen=True)
class _Names:
    """What the tracks' and containers' names are matched to."""

    characters: tuple[ProjectCharacter, ...]
    places: tuple[ScriptPlace, ...]


def _walk(
    project: ReaperProject,
    nodes: Sequence[TrackNode],
    names: _Names,
    parent_match: ChainTarget | None,
    depth: int,
    found: list[TrackPlugins],
) -> None:
    for node in nodes:
        track = project.tracks[node.index]
        match = match_name(track.name, names.characters, names.places) or _inherit_match(
            track.name, parent_match, names.characters
        )
        containers: list[FxContainer] = []
        plugins, skipped_count = read_fx_chain(track.list_fx_chain_lines(), containers)
        is_folder = bool(node.children)
        if plugins or skipped_count:
            found.append(TrackPlugins(node.index, track.name, depth, is_folder, tuple(plugins), skipped_count, match))
        for container in containers:
            # A container named after nothing is for its track, when the track has no plugins of its own.
            container_match = match_name(container.name, names.characters, names.places)
            if container_match is None and not plugins:
                container_match = match
            found.append(
                TrackPlugins(
                    node.index,
                    container.name,
                    depth + 1,
                    is_folder,
                    container.plugins,
                    container.skipped_count,
                    container_match,
                    container.name,
                )
            )
        _walk(project, node.children, names, match if match is None or not match.is_place else None, depth + 1, found)


def _inherit_match(
    track_name: str, parent_match: ChainTarget | None, characters: Sequence[ProjectCharacter]
) -> ChainTarget | None:
    """Inside a character's folder: that character, and the setup the track's name says (else the folder's)."""
    if parent_match is None or parent_match.is_place:
        return None
    character = next(character for character in characters if character.character_id == parent_match.character_id)
    setup_id = _match_setup(track_name, character)
    return ChainTarget(parent_match.character_id, setup_id or parent_match.setup_id)


def _match_setup(track_name: str, character: ProjectCharacter) -> str:
    for setup in character.recording_setups:
        if build_whole_word_pattern([setup.name, *setup.markers]).search(track_name):
            return setup.setup_id
    return CHARACTER_FOLDER_SETUP_ID


@dataclass(frozen=True)
class EffectOpening:
    """An effect (or container) of a track's chain: the line it opens on in `ReaperTrack.lines`, its name."""

    line_index: int
    name: str
    is_container: bool


def list_effect_openings(track: ReaperTrack) -> list[EffectOpening]:
    """The effects and containers directly in the track's chain, in chain order (envelopes and pins left out, as
    `read_fx_chain` does)."""
    lines = track.lines
    chain_index = next(
        (index for index, line in enumerate(lines) if line.strip().split(" ")[0] == _FX_CHAIN_OPENING), None
    )
    if chain_index is None:
        return []
    chain_end = find_chunk_end(lines, chain_index)
    openings = []
    line_index = chain_index + 1
    while line_index < chain_end:
        stripped = lines[line_index].strip()
        if not stripped.startswith("<"):
            line_index += 1
            continue
        chunk_end = find_chunk_end(lines, line_index)
        chunk_kind = _get_chunk_kind(stripped)
        if chunk_kind == _CONTAINER_TAG:
            openings.append(EffectOpening(line_index, read_container_name(stripped), True))
        elif chunk_kind == _PLUGIN_KIND:
            plugin = _read_plugin([line.strip() for line in lines[line_index:chunk_end]])
            tag = stripped.split(maxsplit=1)[0].removeprefix("<")
            openings.append(EffectOpening(line_index, plugin.name if plugin is not None else tag, False))
        line_index = chunk_end + 1
    return openings


def read_container_name(opening_line: str) -> str:
    """The name of a container from its first line (`<CONTAINER Container Taverne`): the user's, else Reaper's kind
    ("Container"); "" for a line that opens no container."""
    words = split_reaper_line(opening_line)
    if not words or words[0] != f"<{_CONTAINER_TAG}":
        return ""
    given_name = words[_CONTAINER_NAME_WORD] if len(words) > _CONTAINER_NAME_WORD else ""
    kind_name = words[1] if len(words) > 1 else ""
    return given_name or kind_name


def _get_chunk_kind(opening_line: str) -> str:
    """What a chunk of a chain opening on this (stripped) line is: a container (`_CONTAINER_TAG`), a plugin
    (`_PLUGIN_KIND`), or "" for the rest (an envelope, a container's pins), which is not an effect."""
    tag = opening_line.split(maxsplit=1)[0].removeprefix("<")
    if tag == _CONTAINER_TAG:
        return _CONTAINER_TAG
    if tag.endswith("ENV") or tag in _NOT_PLUGIN_TAGS:
        return ""
    return _PLUGIN_KIND


def _read_container(chunk_lines: Sequence[str]) -> FxContainer:
    """A container's chunk: its name and its plugins."""
    plugins, skipped_count = read_fx_chain(chunk_lines)
    return FxContainer(read_container_name(chunk_lines[0]), tuple(plugins), skipped_count)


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
