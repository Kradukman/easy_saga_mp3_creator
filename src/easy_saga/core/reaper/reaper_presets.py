"""The presets Reaper saved for a plugin, read from its resource folder, as a plugin chain can use them.

A VST plugin's presets are in `presets/vst-<plugin file name without its extensions>.ini` (`vst-reaeq.ini` for
`reaeq.vst.dylib`): one `[PresetN]` section per preset, with its `Name=`, its `Len=` (in bytes) and its `Data=` (hex,
continued in `Data_1=`, `Data_2=`… when long; a byte after `Len` is not part of it). The data is what Reaper writes in a
project for the plugin with that preset (`reaper_fx_chain.py`): a header (the plugin's pins, then the size of its
settings) followed by the settings. Only VST presets are read: the other kinds keep theirs elsewhere, in other forms.
"""

import configparser
import re
from dataclasses import dataclass
from pathlib import Path

from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin

_PRESET_SECTION = re.compile(r"Preset\d+")
_DATA_CONTINUATION = re.compile(r"Data_(\d+)")


@dataclass(frozen=True)
class ReaperPreset:
    """A preset of a plugin: its name and its data (the header and the plugin's settings)."""

    name: str
    data: bytes


def list_presets(resource_folder: Path, plugin: ReaperPlugin) -> list[ReaperPreset]:
    """The presets Reaper saved for the plugin, in the file's order; none for a kind other than VST or without a
    preset file."""
    if plugin.kind != PluginKind.VST:
        return []
    preset_file = resource_folder / "presets" / f"vst-{plugin.key.split('.')[0]}.ini"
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


def find_preset(resource_folder: Path, plugin: ReaperPlugin) -> ReaperPreset | None:
    """The preset chosen for the plugin (`preset_name`), or None (none chosen, or no longer there)."""
    if not plugin.preset_name:
        return None
    return next((preset for preset in list_presets(resource_folder, plugin) if preset.name == plugin.preset_name), None)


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
