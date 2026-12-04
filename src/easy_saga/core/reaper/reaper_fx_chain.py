"""A track's effects as Reaper writes them in a project: its `<FXCHAIN>` chunk.

Each plugin is written as Reaper names and finds it (`core/common/reaper_plugins.py`). Per plugin: `BYPASS 0 0 0`, its
chunk (`<VST "VST: ReaEQ (Cockos)" reaeq.vst.dylib 0 "" 1919247729 "">`, `<AU "AU: AUDelay (Apple)" "Apple: AUDelay"
"">`, `<JS path "">`), then `FLOATPOS 0 0 0 0`, its `FXID {guid}` and `WAK 0 0`.

A plugin read from a Reaper project (`reaper_fx_reading.py`) is written with its chunk as Reaper saved it
(`ReaperPlugin.chunk_lines`: every adjustment), then its `PRESETNAME`.

A VST always needs a settings block: written without one, Reaper says it is "not available". Without a preset (or a
preset no longer there) it gets an empty block (`write_empty_state_lines`): a header with 2 inputs, 2 outputs and no
settings, then Reaper's "no preset" line. The plugin keeps its own defaults: checked in Reaper with ReaComp, ReaPitch
and ReaEQ (the user's test project, 2026-12-04).

A VST with a preset (`core/common/reaper_presets.py`) carries the preset's data inside its chunk, as Reaper writes it
(seen in a project saved by Reaper with ReaEQ's "stock - Mud Free"): one base64 line for the header (the plugin's pins
and the size of its settings), the settings in base64 lines of 96 bytes, a line for the preset's name ("\\0name\\0" and
4 zero bytes); then `PRESETNAME "name"` after the chunk.
"""

import base64
import struct
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from easy_saga.core.reaper.reaper_envelopes import CONTAINER_PARAMETER_COUNT, EnvelopePoint, write_bypass_envelope
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_presets import ReaperPreset
from easy_saga.core.reaper.reaper_text import quote_for_reaper

FindPreset = Callable[[ReaperPlugin], ReaperPreset | None]  # the data of a plugin's chosen preset, or None
_SETTINGS_LINE_BYTES = 96  # Reaper's base64 lines of a plugin's settings hold 96 bytes (128 characters)
_INT_BYTES = 4
_PIN_MASK_BYTES = 8  # each input or output pin's channel mask
_HEADER_MAGIC_BYTES = 8  # the plugin's id in the header
_HEADER_TAIL_BYTES = 8  # after the settings' size
_NAME_PADDING = bytes(4)  # after the preset's name in its line
_HEADER_VERSION = bytes.fromhex("ef5eedfe")  # after the plugin's id, as Reaper writes it
_STEREO_PIN_MASKS = (1, 2)  # left, right: Reaper adapts the pins when the plugin has more
_EMPTY_HEADER_TAIL = bytes.fromhex("0000000000001000")  # after a settings size of 0
_NO_PRESET_LINE = bytes.fromhex("000010000000")  # no preset name, then Reaper's flag


@dataclass(frozen=True)
class ReaperContainer:
    """A Reaper 7 container in a chain: its name (Reaper shows it in the chain and its automation lanes), its plugins,
    and its bypass automation (no points: never automated)."""

    name: str
    plugins: tuple[ReaperPlugin, ...] = ()
    bypass_points: tuple[EnvelopePoint, ...] = ()


def write_fx_chain(
    plugins: tuple[ReaperPlugin, ...],
    indent: str,
    indent_step: str,
    find_preset: FindPreset | None = None,
    containers: tuple[ReaperContainer, ...] = (),
) -> list[str]:
    """The `<FXCHAIN>` chunk of a track whose settings are indented by `indent` (nothing without plugins nor
    containers): its plugins, then its containers; a VST's chosen preset is written with it when `find_preset` finds
    its data."""
    if not plugins and not containers:
        return []
    inner_indent = indent + indent_step
    lines = [f"{indent}<FXCHAIN", f"{inner_indent}SHOW 0", f"{inner_indent}LASTSEL 0", f"{inner_indent}DOCKED 0"]
    lines.extend(_write_plugins(plugins, inner_indent, indent_step, find_preset))
    for container in containers:
        lines.extend(_write_container(container, inner_indent, indent_step, find_preset))
    lines.append(f"{indent}>")
    return lines


def _write_container(
    container: ReaperContainer, indent: str, indent_step: str, find_preset: FindPreset | None
) -> list[str]:
    """A container as Reaper writes it (`<CONTAINER Container <name>`, its pins, its plugins), then its bypass
    automation (a container's bypass is parameter 0) before `WAK`."""
    inner_indent = indent + indent_step
    bypass_lines = (
        write_bypass_envelope(CONTAINER_PARAMETER_COUNT, container.name, container.bypass_points, indent, indent_step)
        if container.bypass_points
        else []
    )
    return [
        f"{indent}BYPASS 0 0 0",
        f"{indent}<CONTAINER Container {quote_for_reaper(container.name)}",
        f"{inner_indent}CONTAINER_CFG 2 2 2 0",
        f"{inner_indent}<IN_PINS",
        f"{inner_indent}>",
        f"{inner_indent}<OUT_PINS",
        f"{inner_indent}>",
        f"{inner_indent}SHOW 0",
        f"{inner_indent}LASTSEL 0",
        f"{inner_indent}DOCKED 0",
        *_write_plugins(container.plugins, inner_indent, indent_step, find_preset),
        f"{indent}>",
        f"{indent}FLOATPOS 0 0 0 0",
        f"{indent}FXID {{{str(uuid.uuid4()).upper()}}}",
        *bypass_lines,
        f"{indent}WAK 0 0",
    ]


def _write_plugins(
    plugins: tuple[ReaperPlugin, ...], inner_indent: str, indent_step: str, find_preset: FindPreset | None
) -> list[str]:
    """Each plugin of a chain or a container: `BYPASS`, its chunk, its preset's name, `FLOATPOS`, `FXID`, `WAK`."""
    lines: list[str] = []
    for plugin in plugins:
        if plugin.chunk_lines:
            lines.extend(_write_saved_chunk(plugin, inner_indent, indent_step))
            continue
        preset = find_preset(plugin) if find_preset is not None and plugin.kind == PluginKind.VST else None
        if preset is not None:
            state_lines = write_preset_lines(preset)
        elif plugin.kind == PluginKind.VST:
            state_lines = write_empty_state_lines(plugin)
        else:
            state_lines = []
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
    return lines


def _write_saved_chunk(plugin: ReaperPlugin, inner_indent: str, indent_step: str) -> list[str]:
    """A plugin read from a Reaper project: its chunk as Reaper saved it (every adjustment), then its preset's name."""
    opening, *settings_lines = plugin.chunk_lines
    return [
        f"{inner_indent}BYPASS 0 0 0",
        f"{inner_indent}{opening}",
        *(f"{inner_indent}{indent_step}{settings_line}" for settings_line in settings_lines),
        f"{inner_indent}>",
        *([f"{inner_indent}PRESETNAME {quote_for_reaper(plugin.preset_name)}"] if plugin.preset_name else []),
        f"{inner_indent}FLOATPOS 0 0 0 0",
        f"{inner_indent}FXID {{{str(uuid.uuid4()).upper()}}}",
        f"{inner_indent}WAK 0 0",
    ]


def write_empty_state_lines(plugin: ReaperPlugin) -> list[str]:
    """A VST without a preset: a header for 2 inputs and 2 outputs with no settings, then the "no preset" line; the
    plugin keeps its defaults."""
    pins = struct.pack("<I", len(_STEREO_PIN_MASKS)) + b"".join(struct.pack("<Q", mask) for mask in _STEREO_PIN_MASKS)
    header = (
        struct.pack("<I", int(plugin.uid)) + _HEADER_VERSION + pins + pins + struct.pack("<I", 0) + _EMPTY_HEADER_TAIL
    )
    return [_encode(header), _encode(_NO_PRESET_LINE)]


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
