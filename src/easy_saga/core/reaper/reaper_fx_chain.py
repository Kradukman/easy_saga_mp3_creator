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

An AU or a JS effect with a preset too (the user's Reaper, Tasheman08_v5, 2026-12-05): an AU's preset data (header,
plist, name: `reaper_presets.frame_au_state`) in base64 lines of 96 bytes; a JS effect's slider line (ending with the
preset's name) as it is. Both are followed by `PRESETNAME` (an AU's factory preset too), its name quoted only when it
must be, as Reaper does. An AU's first line ends with its type, subtype and maker (`au_factory_presets.find_au_codes`),
and a JS effect's path is bare: Reaper writes them so (presets_check_2.rpp, saved by Reaper on 2026-12-05).
Without a preset, they are written without settings (they load with their defaults). A VST3's preset is written as a
VST's (the same header, settings and name line; Tasheman08_v5, 2026-12-05).
"""

import base64
import struct
import uuid
from collections.abc import Callable
from dataclasses import dataclass

from easy_saga.core.reaper.au_factory_presets import find_au_codes
from easy_saga.core.reaper.reaper_envelopes import CONTAINER_PARAMETER_COUNT, EnvelopePoint, write_bypass_envelope
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_presets import STEREO_PIN_MASKS, ReaperPreset
from easy_saga.core.reaper.reaper_text import quote_for_reaper, quote_when_needed

FindPreset = Callable[[ReaperPlugin], ReaperPreset | None]  # the data of a plugin's chosen preset, or None
_SETTINGS_LINE_BYTES = 96  # Reaper's base64 lines of a plugin's settings hold 96 bytes (128 characters)
_INT_BYTES = 4
_PIN_MASK_BYTES = 8  # each input or output pin's channel mask
_HEADER_MAGIC_BYTES = 8  # the plugin's id in the header
_HEADER_TAIL_BYTES = 8  # after the settings' size
_NAME_PADDING = bytes(4)  # after the preset's name in its line
_HEADER_VERSION = bytes.fromhex("ef5eedfe")  # after the plugin's id, as Reaper writes it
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
    containers): its plugins, then its containers; a plugin's chosen preset is written with it when `find_preset` finds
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
        has_presets = find_preset is not None
        preset = find_preset(plugin) if has_presets else None
        if preset is not None:
            state_lines = write_preset_lines(preset, plugin.kind)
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
                *([f"{inner_indent}PRESETNAME {quote_when_needed(preset.name)}"] if preset is not None else []),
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
    pins = struct.pack("<I", len(STEREO_PIN_MASKS)) + b"".join(struct.pack("<Q", mask) for mask in STEREO_PIN_MASKS)
    header = (
        struct.pack("<I", int(plugin.uid)) + _HEADER_VERSION + pins + pins + struct.pack("<I", 0) + _EMPTY_HEADER_TAIL
    )
    return [_encode(header), _encode(_NO_PRESET_LINE)]


def write_preset_lines(preset: ReaperPreset, kind: PluginKind = PluginKind.VST) -> list[str]:
    """A preset as the lines inside its plugin's chunk: a VST's (or VST3's) header, settings by 96 bytes and name; an
    AU's data by 96 bytes; a JS effect's slider line.

    A VST's settings are as long as its header says; what follows them in the preset is its name line, kept (a VST3
    preset saved by Reaper holds it: Tasheman08_v5, 2026-12-05); a preset without one gets it."""
    if kind == PluginKind.JS:
        return [_write_js_preset_line(preset)]
    if kind == PluginKind.AU:
        return _split_in_lines(preset.data)
    header_length = _measure_header(preset.data)
    settings_end = header_length + _read_settings_size(preset.data, header_length)
    header, settings = preset.data[:header_length], preset.data[header_length:settings_end]
    name_bytes = preset.data[settings_end:] or b"\0" + preset.name.encode("utf-8") + b"\0" + _NAME_PADDING
    return [_encode(header), *_split_in_lines(settings), _encode(name_bytes)]


def _measure_header(data: bytes) -> int:
    """The header's length: the id, the input pins (count, then a mask each), the output pins, the settings' size and
    8 more bytes (60 bytes for a stereo plugin)."""
    input_count = int.from_bytes(data[_HEADER_MAGIC_BYTES : _HEADER_MAGIC_BYTES + _INT_BYTES], "little")
    outputs_offset = _HEADER_MAGIC_BYTES + _INT_BYTES + input_count * _PIN_MASK_BYTES
    output_count = int.from_bytes(data[outputs_offset : outputs_offset + _INT_BYTES], "little")
    size_offset = outputs_offset + _INT_BYTES + output_count * _PIN_MASK_BYTES
    return min(len(data), size_offset + _INT_BYTES + _HEADER_TAIL_BYTES)


def _read_settings_size(data: bytes, header_length: int) -> int:
    """The settings' size the header gives (its last 4 bytes before its 8-byte tail); all the rest when unreadable."""
    size_offset = header_length - _HEADER_TAIL_BYTES - _INT_BYTES
    if size_offset < 0:
        return len(data) - header_length
    return min(int.from_bytes(data[size_offset : size_offset + _INT_BYTES], "little"), len(data) - header_length)


def _write_js_preset_line(preset: ReaperPreset) -> str:
    """A JS effect's slider line as Reaper writes it with a preset chosen (presets_check_2.rpp, 2026-12-05): its values
    in short form ("8", "0.01", "-"), then the preset's name (quoted only when it must be)."""
    name_word = quote_when_needed(preset.name)
    text = preset.data.decode("utf-8", errors="replace").strip().rstrip(":").strip()
    if text.endswith(f" {name_word}"):
        text = text.removesuffix(f" {name_word}")
    values = " ".join(_shorten_number(word) for word in text.split())
    return f"{values} {name_word}"


def _shorten_number(word: str) -> str:
    """A slider value as Reaper writes it: "22050.000000" → "22050", "0.010000" → "0.01"; "-" stays."""
    try:
        float(word)
    except ValueError:
        return word
    return word.rstrip("0").rstrip(".") if "." in word else word


def _split_in_lines(data: bytes) -> list[str]:
    """Data as Reaper writes it in a chunk: base64 lines of 96 bytes each."""
    return [_encode(data[start : start + _SETTINGS_LINE_BYTES]) for start in range(0, len(data), _SETTINGS_LINE_BYTES)]


def _encode(data: bytes) -> str:
    return base64.b64encode(data).decode("ascii")


def _write_plugin_opening(plugin: ReaperPlugin) -> str:
    """The first line of a plugin's chunk: what Reaper needs to find and load it."""
    display_name = quote_for_reaper(plugin.display_name)
    key = quote_for_reaper(plugin.key)
    if plugin.kind in (PluginKind.VST, PluginKind.VST3):
        # As a project writes them: the file's own name (Reaper's plugin list writes its spaces as "_"), and a VST3's
        # {GUID} closed (the list leaves out its "}").
        file_name = quote_for_reaper(plugin.key.replace("_", " ") if plugin.kind == PluginKind.VST3 else plugin.key)
        uid = plugin.uid + "}" if "{" in plugin.uid and not plugin.uid.endswith("}") else plugin.uid
        return f'<VST {display_name} {file_name} 0 "" {uid} ""'
    if plugin.kind == PluginKind.AU:
        codes = plugin.uid or find_au_codes(plugin.key)
        return f'<AU {display_name} {key} ""' + (f" {codes}" if codes else "")
    return f'<JS {quote_when_needed(plugin.key)} ""'
