"""The presets of a plugin, as a plugin chain can use them: the user's (saved in Reaper), then the factory ones.

The user's presets are in Reaper's resource folder, `presets/`, one file per plugin, the same format for every kind
(the user's Reaper, 2026-12-04/05):
- VST: `vst-<plugin file name without its extensions>.ini` (`vst-reaeq.ini` for `reaeq.vst.dylib`);
- VST3: `vst3-<plugin file name without .vst3>.ini` (`vst3-Tempo Delay.ini` for `Tempo Delay.vst3`, which Reaper's
  plugin list writes `Tempo_Delay.vst3`);
- AU: `au-<Maker: Plugin>.ini` (`au-Apple: AULowpass.ini`);
- JS: `js-<effect path, "/" as "_">.ini` (`js-loser_4BandEQ.ini`).
One `[PresetN]` section per preset, with its `Name=`, its `Len=` (in bytes) and its `Data=` (hex, continued in
`Data_1=`, `Data_2=`… when long; a byte after `Len` is not part of it). The data is what Reaper writes in a project for
the plugin with that preset (`reaper_fx_chain.py`):
- VST, VST3: a header (the plugin's pins, then the size of its settings) followed by the settings (and a VST3's, by its
  name line);
- AU: a header, Apple's preset plist (its settings), then the preset's name (`frame_au_state`);
- JS: the effect's slider values as one text line, ending with the preset's name.

The factory presets:
- a JS effect's are in its preset library beside it, `Effects/<effect path>.rpl` (`<PRESET `name`` then base64 lines,
  each padded on its own: the slider values, without the name). Once the effect is opened, Reaper copies them into the
  user's `js-….ini` (its slider lines without the name too): a preset of that file named as one of the library's is
  a factory one. The writer ends a JS preset's line with its name (`reaper_fx_chain.py`);
- an AU's are inside the plugin: read by loading it (`au_factory_presets.py`), given as `find_factory_presets`;
- a VST3's are inside the plugin too (Reaper keeps only their names, `vst3-<name>-builtin.ini`): not read.
A factory preset with the name of one of the user's is left out.
"""

import base64
import binascii
import configparser
import re
import struct
from collections.abc import Callable
from dataclasses import dataclass, replace
from pathlib import Path

from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_text import find_chunk_end, split_reaper_line

_PRESET_SECTION = re.compile(r"Preset\d+")
_DATA_CONTINUATION = re.compile(r"Data_(\d+)")
_PRESET_LIBRARY_EXTENSION = ".rpl"
_LIBRARY_PRESET_OPENING = "<PRESET"
# The header of an AU's state in a project (a stereo plugin): Reaper's id for an AU, 0, then the inputs and the
# outputs (a count, then a 64-bit channel mask each), then the size of the plist that follows.
_AU_STATE_ID = bytes.fromhex("e903000000000000")
STEREO_PIN_MASKS = (1, 2)  # left, right: a stereo plugin's pins (Reaper adapts them when it has more)
_AU_NAME_PADDING = bytes(5)  # after the preset's name and its 0 byte


@dataclass(frozen=True)
class ReaperPreset:
    """A preset of a plugin: its name, its data (as Reaper writes it in a project), and whether it comes with the
    plugin (a factory preset) rather than from the user."""

    name: str
    data: bytes
    is_factory: bool = False


FindFactoryPresets = Callable[[ReaperPlugin], list[ReaperPreset]]  # an AU's factory presets, read from the plugin


def list_presets(
    resource_folder: Path, plugin: ReaperPlugin, find_factory_presets: FindFactoryPresets | None = None
) -> list[ReaperPreset]:
    """The user's presets for the plugin (in their file's order), then its factory presets."""
    preset_file = _get_preset_file(resource_folder, plugin)
    if preset_file is None:
        return []
    user_presets = _read_preset_file(preset_file)
    if plugin.kind == PluginKind.JS:
        factory_presets = _read_preset_library(resource_folder / "Effects" / f"{plugin.key}{_PRESET_LIBRARY_EXTENSION}")
        factory_names = {preset.name for preset in factory_presets}
        user_presets = [replace(preset, is_factory=preset.name in factory_names) for preset in user_presets]
    elif plugin.kind == PluginKind.AU and find_factory_presets is not None:
        factory_presets = find_factory_presets(plugin)
    else:
        factory_presets = []
    user_names = {preset.name for preset in user_presets}
    return [*user_presets, *(preset for preset in factory_presets if preset.name not in user_names)]


def find_preset(
    resource_folder: Path, plugin: ReaperPlugin, find_factory_presets: FindFactoryPresets | None = None
) -> ReaperPreset | None:
    """The preset chosen for the plugin (`preset_name`), or None (none chosen, or no longer there)."""
    if not plugin.preset_name:
        return None
    presets = list_presets(resource_folder, plugin, find_factory_presets)
    return next((preset for preset in presets if preset.name == plugin.preset_name), None)


def frame_au_state(plist: bytes, name: str) -> bytes:
    """An AU's state as Reaper writes it in a project: the header, Apple's preset plist, then the preset's name."""
    pins = struct.pack("<I", len(STEREO_PIN_MASKS)) + b"".join(struct.pack("<Q", mask) for mask in STEREO_PIN_MASKS)
    encoded_name = name.encode("utf-8")
    header = _AU_STATE_ID + pins + pins + struct.pack("<I", len(plist))
    return header + plist + struct.pack("<I", len(encoded_name) + 1) + encoded_name + b"\0" + _AU_NAME_PADDING


def _get_preset_file(resource_folder: Path, plugin: ReaperPlugin) -> Path | None:
    presets_folder = resource_folder / "presets"
    if plugin.kind == PluginKind.VST:
        return presets_folder / f"vst-{plugin.key.split('.')[0]}.ini"
    if plugin.kind == PluginKind.VST3:
        return presets_folder / f"vst3-{plugin.key.replace('_', ' ').removesuffix('.vst3')}.ini"
    if plugin.kind == PluginKind.AU:
        return presets_folder / f"au-{plugin.key}.ini"
    if plugin.kind == PluginKind.JS:
        return presets_folder / f"js-{plugin.key.replace('/', '_')}.ini"
    return None


def _read_preset_file(preset_file: Path) -> list[ReaperPreset]:
    parser = configparser.RawConfigParser(strict=False)
    parser.optionxform = str  # keep the keys' case (Data, Len, Name)
    try:
        parser.read_string(preset_file.read_text(encoding="utf-8", errors="replace"))
    except (OSError, configparser.Error):
        return []
    sections = sorted(
        (section for section in parser.sections() if _PRESET_SECTION.fullmatch(section)),
        key=lambda section: int(section.removeprefix("Preset")),
    )
    presets = [_read_preset(parser[section]) for section in sections]
    return [preset for preset in presets if preset is not None]


def _read_preset(section: configparser.SectionProxy) -> ReaperPreset | None:
    continuations = sorted(
        (int(match[1]), value) for key, value in section.items() if (match := _DATA_CONTINUATION.fullmatch(key))
    )
    hex_data = section.get("Data", "") + "".join(value for _number, value in continuations)
    try:
        data = bytes.fromhex(hex_data)
        length = int(section.get("Len", str(len(data))))
    except ValueError:
        return None
    name = section.get("Name", "")
    return ReaperPreset(name, data[:length]) if name and data else None


def _read_preset_library(library_file: Path) -> list[ReaperPreset]:
    """A JS effect's preset library: each preset's slider line, its name added as the user's presets end with it."""
    try:
        lines = library_file.read_text(encoding="utf-8", errors="replace").splitlines()
    except OSError:
        return []
    presets = []
    line_index = 0
    while line_index < len(lines):
        stripped = lines[line_index].strip()
        if not stripped.startswith(_LIBRARY_PRESET_OPENING):
            line_index += 1
            continue
        end_index = find_chunk_end(lines, line_index)
        words = split_reaper_line(stripped)
        try:
            values = b"".join(base64.b64decode(line.strip()) for line in lines[line_index + 1 : end_index])
        except (binascii.Error, ValueError):
            values = b""
        if len(words) > 1 and values:
            presets.append(ReaperPreset(words[1], values.rstrip(b"\0 "), is_factory=True))
        line_index = end_index + 1
    return presets
