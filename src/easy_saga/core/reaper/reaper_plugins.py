"""The effect plugins installed in Reaper, read from the lists Reaper keeps in its resource folder.

Reaper's resource folder (`find_reaper_resource_folder`: macOS `~/Library/Application Support/REAPER`, Windows
`%APPDATA%\\REAPER`, Linux `~/.config/REAPER`) holds what it found when it scanned the plugins:
- `reaper-vstplugins*.ini`, `[vstcache]`: `file=hash,uid,Name (Vendor)`; a `.vst3` file is a VST3; a name ending in
  "!!!VSTi" is an instrument (left out: the montage puts effects on voices). Reaper's own Rea plugins are VSTs of
  Cockos.
- `reaper-auplugins*.ini` (macOS), `[auplugins]`: `Vendor: Name=<!inst>` (`<inst>`: an instrument, left out); the
  `-bc` files are older copies, not read.
- `reaper-jsfx.ini`: `NAME path "JS: Name"`; a name's last brackets are its developer only when that developer is known
  from the other lists ("Delay (Lo-Fi)" stays a name, "Loudness Meter (Cockos)" is Cockos').
- `reaper-fxtags.ini`: `[category]` and `[developer]`, `plugin key=tag` ("|" between several tags).
A missing or unreadable file counts as empty. `PluginCatalog` lists the plugins (by name) and the categories Reaper's
"Add FX" window shows: all, each kind, each developer, each category.
"""

import re
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path

from easy_saga.core.reaper.reaper_text import split_reaper_line
from easy_saga.core.common.text_folding import fold_text

_TRAILING_DEVELOPER = re.compile(r"^(?P<name>.*\S)\s*\((?P<developer>[^()]*)\)$")
_INSTRUMENT_SUFFIX = "!!!VSTi"
_AU_INSTRUMENT_VALUE = "<inst>"
_TAG_SEPARATOR = "|"
_VST_FIELD_COUNT = 3  # hash, uid, name
_JS_WORD_COUNT = 3  # NAME, path, name


class PluginKind(Enum):
    """The plugin formats Reaper loads, with the prefix of their names in Reaper ("VST: ReaEQ (Cockos)")."""

    VST = "VST"
    VST3 = "VST3"
    AU = "AU"
    JS = "JS"


@dataclass(frozen=True)
class ReaperPlugin:
    """An effect plugin, as Reaper names and finds it.

    Attributes:
        kind: Its format.
        name: Its name without the developer ("ReaEQ").
        developer: Who makes it ("Cockos"), "" when unknown.
        key: How Reaper finds it: the file (VST, VST3), "Vendor: Name" (AU), the effect's path (JS).
        uid: The VST's unique id ("1919247729"; a VST3's ends in its {GUID}), "" for the other kinds.
        preset_name: In a chain, the preset chosen for it ("" for its default settings); "" in the catalog.
        chunk_lines: A plugin read from a Reaper project: its chunk as Reaper saved it (its first line, then its
            settings: every adjustment), written back unchanged; empty otherwise.
    """

    kind: PluginKind
    name: str
    developer: str = ""
    key: str = ""
    uid: str = ""
    preset_name: str = ""
    chunk_lines: tuple[str, ...] = ()

    @property
    def display_name(self) -> str:
        """The name Reaper shows and writes: "VST: ReaEQ (Cockos)"."""
        developer_part = f" ({self.developer})" if self.developer else ""
        return f"{self.kind.value}: {self.name}{developer_part}"


class CategoryGroup(Enum):
    """The groups of Reaper's "Add FX" list."""

    ALL = "all"
    KIND = "kind"
    DEVELOPER = "developer"
    CATEGORY = "category"


@dataclass(frozen=True)
class PluginCategory:
    """One entry of the categories' list: everything, a kind ("VST"), a developer or a category ("EQ")."""

    group: CategoryGroup
    value: str = ""


ALL_PLUGINS = PluginCategory(CategoryGroup.ALL)


@dataclass(frozen=True)
class PluginCatalog:
    """The plugins Reaper found (sorted by name) and their tags (key → categories, key → developer)."""

    plugins: tuple[ReaperPlugin, ...] = ()
    categories_by_key: dict[str, tuple[str, ...]] = field(default_factory=dict)

    def list_categories(self) -> list[PluginCategory]:
        """All plugins, the kinds present, then the developers and the categories (each sorted)."""
        kinds = [kind for kind in PluginKind if any(plugin.kind == kind for plugin in self.plugins)]
        developers = sorted({plugin.developer for plugin in self.plugins if plugin.developer}, key=fold_text)
        tags = sorted(
            {tag for plugin in self.plugins for tag in self.categories_by_key.get(plugin.key, ())}, key=fold_text
        )
        return [
            ALL_PLUGINS,
            *(PluginCategory(CategoryGroup.KIND, kind.value) for kind in kinds),
            *(PluginCategory(CategoryGroup.DEVELOPER, developer) for developer in developers),
            *(PluginCategory(CategoryGroup.CATEGORY, tag) for tag in tags),
        ]

    def filter_plugins(self, category: PluginCategory, search_text: str = "") -> list[ReaperPlugin]:
        """The plugins of the category whose name or developer holds the text (case and accents ignored)."""
        folded_search = fold_text(search_text.strip())
        return [
            plugin
            for plugin in self.plugins
            if self._is_in_category(plugin, category) and folded_search in fold_text(plugin.display_name)
        ]

    def _is_in_category(self, plugin: ReaperPlugin, category: PluginCategory) -> bool:
        if category.group == CategoryGroup.KIND:
            return plugin.kind.value == category.value
        if category.group == CategoryGroup.DEVELOPER:
            return plugin.developer == category.value
        if category.group == CategoryGroup.CATEGORY:
            return category.value in self.categories_by_key.get(plugin.key, ())
        return True


def find_reaper_resource_folder(platform: str, home: Path, environment: dict[str, str]) -> Path:
    """Where Reaper keeps its settings and plugin lists on this system (`sys.platform`, the home folder, the
    environment variables)."""
    if platform == "darwin":
        return home / "Library" / "Application Support" / "REAPER"
    if platform == "win32":
        return Path(environment.get("APPDATA", str(home / "AppData" / "Roaming"))) / "REAPER"
    return Path(environment.get("XDG_CONFIG_HOME", str(home / ".config"))) / "REAPER"


def read_plugin_catalog(resource_folder: Path) -> PluginCatalog:
    """Every effect plugin Reaper lists in `resource_folder` (no instruments), with their tags."""
    plugins: dict[tuple[PluginKind, str, str], ReaperPlugin] = {}
    for vst_list in sorted(resource_folder.glob("reaper-vstplugins*.ini")):
        _add_plugins(plugins, _read_vst_plugins(vst_list))
    for au_list in sorted(resource_folder.glob("reaper-auplugins*.ini")):
        if not au_list.stem.endswith("-bc"):
            _add_plugins(plugins, _read_au_plugins(au_list))
    tags = _read_sections(resource_folder / "reaper-fxtags.ini")
    developer_tags = tags.get("developer", {})
    known_developers = {plugin.developer for plugin in plugins.values()} | set(developer_tags.values())
    _add_plugins(plugins, _read_js_plugins(resource_folder / "reaper-jsfx.ini", known_developers - {""}))
    named_plugins = [
        plugin if plugin.developer else _with_developer(plugin, developer_tags.get(plugin.key, ""))
        for plugin in plugins.values()
    ]
    categories_by_key = {
        key: tuple(tag.strip() for tag in value.split(_TAG_SEPARATOR) if tag.strip())
        for key, value in tags.get("category", {}).items()
    }
    sorted_plugins = tuple(sorted(named_plugins, key=lambda plugin: (fold_text(plugin.name), plugin.kind.value)))
    return PluginCatalog(sorted_plugins, categories_by_key)


def _add_plugins(plugins: dict[tuple[PluginKind, str, str], ReaperPlugin], new_plugins: list[ReaperPlugin]) -> None:
    for plugin in new_plugins:
        plugins.setdefault((plugin.kind, plugin.key, plugin.uid), plugin)  # the same plugin in two lists: once


def _read_vst_plugins(vst_list: Path) -> list[ReaperPlugin]:
    plugins = []
    for file_name, value in _read_sections(vst_list).get("vstcache", {}).items():
        fields = value.split(",", _VST_FIELD_COUNT - 1)
        if len(fields) < _VST_FIELD_COUNT:
            continue  # not a plugin (the scan failed)
        _hash, uid, full_name = fields
        if not full_name or full_name.endswith(_INSTRUMENT_SUFFIX):
            continue
        name, developer = split_developer(full_name)
        kind = PluginKind.VST3 if file_name.lower().endswith(".vst3") else PluginKind.VST
        plugins.append(ReaperPlugin(kind, name, developer, file_name, uid))
    return plugins


def _read_au_plugins(au_list: Path) -> list[ReaperPlugin]:
    plugins = []
    for key, value in _read_sections(au_list).get("auplugins", {}).items():
        if value.strip() == _AU_INSTRUMENT_VALUE:
            continue
        developer, _separator, name = key.partition(": ")
        plugins.append(ReaperPlugin(PluginKind.AU, name or key, developer if name else "", key))
    return plugins


def _read_js_plugins(js_list: Path, known_developers: set[str]) -> list[ReaperPlugin]:
    plugins = []
    for line in _read_lines(js_list):
        words = split_reaper_line(line)
        if len(words) < _JS_WORD_COUNT or words[0] != "NAME":
            continue
        full_name = words[2].removeprefix(f"{PluginKind.JS.value}: ")
        name, developer = split_developer(full_name)
        if developer not in known_developers:  # a description in brackets, not who made it
            name, developer = full_name, ""
        plugins.append(ReaperPlugin(PluginKind.JS, name, developer, words[1]))
    return plugins


def _read_sections(ini_path: Path) -> dict[str, dict[str, str]]:
    """An .ini file as {section: {key: value}}; keys are split at their first "=" (Reaper's keys may hold ": ")."""
    sections: dict[str, dict[str, str]] = {}
    section: dict[str, str] = {}
    for line in _read_lines(ini_path):
        stripped_line = line.strip()
        if stripped_line.startswith("[") and stripped_line.endswith("]"):
            section = sections.setdefault(stripped_line[1:-1].lower(), {})
        elif "=" in stripped_line:
            key, _separator, value = stripped_line.partition("=")
            section[key] = value
    return sections


def _read_lines(text_path: Path) -> list[str]:
    try:
        return text_path.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []


def split_developer(full_name: str) -> tuple[str, str]:  # also used to read a plugin's name in a project
    """ "ReaFir (FFT EQ+Dynamics Processor) (Cockos)" gives ("ReaFir (FFT EQ+Dynamics Processor)", "Cockos")."""
    match = _TRAILING_DEVELOPER.match(full_name.strip())
    if match is None:
        return full_name.strip(), ""
    return match["name"], match["developer"].strip()


def _with_developer(plugin: ReaperPlugin, developer: str) -> ReaperPlugin:
    return ReaperPlugin(plugin.kind, plugin.name, developer, plugin.key, plugin.uid)
