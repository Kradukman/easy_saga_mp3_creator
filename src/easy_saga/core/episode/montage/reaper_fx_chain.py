"""A track's effects as Reaper writes them in a project: its `<FXCHAIN>` chunk.

Each plugin is written as Reaper names and finds it (`core/common/reaper_plugins.py`). Per plugin: `BYPASS 0 0 0`, its
chunk (`<VST "VST: ReaEQ (Cockos)" reaeq.vst.dylib 0 "" 1919247729 "">`, `<AU "AU: AUDelay (Apple)" "Apple: AUDelay"
"">`, `<JS path "">`), then `FLOATPOS 0 0 0 0`, its `FXID {guid}` and `WAK 0 0`. A plugin without a preset has no
saved settings: Reaper loads it with its defaults.

A VST with a preset (`core/common/reaper_presets.py`) carries the preset's data inside its chunk, as Reaper writes it
(seen in a project saved by Reaper with ReaEQ's "stock - Mud Free"): one base64 line for the header (the plugin's pins
and the size of its settings), the settings in base64 lines of 96 bytes, a line for the preset's name ("\\0name\\0" and
4 zero bytes); then `PRESETNAME "name"` after the chunk.
"""

import base64
import uuid
from collections.abc import Callable

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.common.reaper_presets import ReaperPreset
from easy_saga.core.common.reaper_text import quote_for_reaper

FindPreset = Callable[[ReaperPlugin], ReaperPreset | None]  # the data of a plugin's chosen preset, or None
_SETTINGS_LINE_BYTES = 96  # Reaper's base64 lines of a plugin's settings hold 96 bytes (128 characters)
_INT_BYTES = 4
_PIN_MASK_BYTES = 8  # each input or output pin's channel mask
_HEADER_MAGIC_BYTES = 8  # the plugin's id in the header
_HEADER_TAIL_BYTES = 8  # after the settings' size
_NAME_PADDING = bytes(4)  # after the preset's name in its line


def write_fx_chain(
    plugins: tuple[ReaperPlugin, ...], indent: str, indent_step: str, find_preset: FindPreset | None = None
) -> list[str]:
    """The `<FXCHAIN>` chunk of a track whose settings are indented by `indent` (nothing without plugins); a VST's
    chosen preset is written with it when `find_preset` finds its data."""
    if not plugins:
        return []
    inner_indent = indent + indent_step
    lines = [f"{indent}<FXCHAIN", f"{inner_indent}SHOW 0", f"{inner_indent}LASTSEL 0", f"{inner_indent}DOCKED 0"]
    for plugin in plugins:
        preset = find_preset(plugin) if find_preset is not None and plugin.kind == PluginKind.VST else None
        state_lines = write_preset_lines(preset) if preset is not None else []
        lines.extend(
            [
                f"{inner_indent}BYPASS 0 0 0",
                f"{inner_indent}{_write_plugin_opening(plugin)}",
                *(f"{inner_indent}{indent_step}{state_line}" for state_line in state_lines),
                f"{inner_indent}>",
                *([f"{inner_indent}PRESETNAME {quote_for_reaper(preset.name)}"] if preset is not None else []),
                f"{inner_indent}FLOATPOS 0 0 0 0",
                f"{inner_indent}FXID {{{str(uuid.uuid4()).upper()}}}",
                f"{inner_indent}WAK 0 0",
            ]
        )
    lines.append(f"{indent}>")
    return lines


def write_preset_lines(preset: ReaperPreset) -> list[str]:
    """A VST's preset as the base64 lines inside its chunk: the header, its settings by 96 bytes, its name."""
    header_length = _measure_header(preset.data)
    header, settings = preset.data[:header_length], preset.data[header_length:]
    settings_lines = [
        _encode(settings[start : start + _SETTINGS_LINE_BYTES])
        for start in range(0, len(settings), _SETTINGS_LINE_BYTES)
    ]
    name_line = _encode(b"\0" + preset.name.encode("utf-8") + b"\0" + _NAME_PADDING)
    return [_encode(header), *settings_lines, name_line]


def _measure_header(data: bytes) -> int:
    """The header's length: the id, the input pins (count, then a mask each), the output pins, the settings' size and
    8 more bytes (60 bytes for a stereo plugin)."""
    input_count = int.from_bytes(data[_HEADER_MAGIC_BYTES : _HEADER_MAGIC_BYTES + _INT_BYTES], "little")
    outputs_offset = _HEADER_MAGIC_BYTES + _INT_BYTES + input_count * _PIN_MASK_BYTES
    output_count = int.from_bytes(data[outputs_offset : outputs_offset + _INT_BYTES], "little")
    size_offset = outputs_offset + _INT_BYTES + output_count * _PIN_MASK_BYTES
    return min(len(data), size_offset + _INT_BYTES + _HEADER_TAIL_BYTES)


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _write_plugin_opening(plugin: ReaperPlugin) -> str:
    """The first line of a plugin's chunk: what Reaper needs to find and load it."""
    display_name = quote_for_reaper(plugin.display_name)
    key = quote_for_reaper(plugin.key)
    if plugin.kind in (PluginKind.VST, PluginKind.VST3):
        return f'<VST {display_name} {key} 0 "" {plugin.uid} ""'
    if plugin.kind == PluginKind.AU:
        return f'<AU {display_name} {key} ""'
    return f'<JS {key} ""'
