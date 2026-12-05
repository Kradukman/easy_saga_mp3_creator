"""An AU's factory presets, read from the plugin itself (macOS): their settings are inside it, not in a file.

The plugin is found by the name Reaper gives it ("Apple: AUMatrixReverb": its maker, then its name) among the Mac's
effects (`AudioComponentFindNext`, `AudioComponentCopyName`), opened (`AudioComponentInstanceNew`), asked for its
factory presets (`kAudioUnitProperty_FactoryPresets`); for each, the preset is chosen
(`kAudioUnitProperty_PresentPreset`) and the plugin's state read (`kAudioUnitProperty_ClassInfo`) as an XML plist
(`CFPropertyListCreateData`), the same plist Reaper writes in a project (`reaper_presets.frame_au_state`). Then the
plugin is closed. `ctypes` only: no dependency.

Fast (measured 2026-12-05: AUMatrixReverb's 13 presets in 0.003 s, the Mac's 23 Apple effects in 0.07 s): read when
needed, remembered for the session. Apple's plugins (part of macOS) are read in the app; another maker's in a child
process (`python -m easy_saga.core.reaper.au_factory_presets "<Maker: Plugin>"`, its presets as JSON), so a plugin that
crashes or hangs cannot take the app with it. On another system, or when anything fails, a plugin has none.
"""

import base64
import ctypes
import functools
import json
import subprocess
import sys

from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_presets import ReaperPreset, frame_au_state

_APPLE_MAKER_PREFIX = "Apple: "  # the Mac's own plugins: read in the app
_EFFECT_TYPES = ("aufx", "aumf", "aufc")  # effects, music effects, format converters (instruments are left out)
_FACTORY_PRESETS_PROPERTY = 24
_PRESENT_PRESET_PROPERTY = 36
_CLASS_INFO_PROPERTY = 0
_GLOBAL_SCOPE = 0
_XML_PLIST_FORMAT = 100  # kCFPropertyListXMLFormat_v1_0
_UTF8_ENCODING = 0x08000100  # kCFStringEncodingUTF8
_NAME_BUFFER_BYTES = 1024
_CHILD_TIMEOUT_SECONDS = 10
_AUDIO_TOOLBOX = "/System/Library/Frameworks/AudioToolbox.framework/AudioToolbox"
_CORE_FOUNDATION = "/System/Library/Frameworks/CoreFoundation.framework/CoreFoundation"


def list_au_factory_presets(plugin: ReaperPlugin) -> list[ReaperPreset]:
    """The factory presets of an AU (none for another kind, on another system, or when they cannot be read)."""
    if plugin.kind != PluginKind.AU or sys.platform != "darwin":
        return []
    return list(_list_presets_by_name(plugin.key))


@functools.lru_cache(maxsize=None)
def _list_presets_by_name(au_name: str) -> tuple[ReaperPreset, ...]:
    named_plists = _read_in_app(au_name) if au_name.startswith(_APPLE_MAKER_PREFIX) else _read_in_child(au_name)
    # Framed as Reaper does when the user chooses a factory preset (presets_check_2.rpp saved by Reaper, 2026-12-05):
    # its name after the plist, then PRESETNAME after the chunk, as for the user's presets.
    return tuple(ReaperPreset(name, frame_au_state(plist, name), is_factory=True) for name, plist in named_plists)


@functools.lru_cache(maxsize=None)
def find_au_codes(au_name: str) -> str:
    """The AU's type, subtype and maker, as Reaper writes them after its name ("1635083896 1836213622 1634758764");
    "" on another system or for an AU not found. Read from the Mac's list of plugins: the plugin is not opened."""
    if sys.platform != "darwin":
        return ""
    try:
        frameworks = _Frameworks()
    except OSError:
        return ""
    component = frameworks.find_component(au_name)
    return frameworks.read_codes(component) if component else ""


def _read_in_child(au_name: str) -> list[tuple[str, bytes]]:
    """Another maker's plugin, read in a child process: nothing when it fails, crashes or takes too long."""
    try:
        completed = subprocess.run(
            [sys.executable, "-m", __name__, au_name],
            capture_output=True,
            timeout=_CHILD_TIMEOUT_SECONDS,
            check=True,
        )
        return [(entry["name"], base64.b64decode(entry["plist"])) for entry in json.loads(completed.stdout)]
    except (OSError, subprocess.SubprocessError, ValueError, KeyError, TypeError):
        return []


def _read_in_app(au_name: str) -> list[tuple[str, bytes]]:
    """Each factory preset's name and plist, read from the plugin; nothing when anything fails."""
    try:
        frameworks = _Frameworks()
    except OSError:
        return []
    component = frameworks.find_component(au_name)
    return frameworks.read_factory_presets(component) if component else []


class _ComponentDescription(ctypes.Structure):
    _fields_ = [
        ("component_type", ctypes.c_uint32),
        ("component_subtype", ctypes.c_uint32),
        ("component_manufacturer", ctypes.c_uint32),
        ("component_flags", ctypes.c_uint32),
        ("component_flags_mask", ctypes.c_uint32),
    ]


class _Preset(ctypes.Structure):
    """`AUPreset`: a factory preset's number and name (a CFString)."""

    _fields_ = [("number", ctypes.c_int32), ("name", ctypes.c_void_p)]


class _Frameworks:
    """AudioToolbox and CoreFoundation, with the signatures of the functions used."""

    def __init__(self) -> None:
        pointer, unsigned = ctypes.c_void_p, ctypes.c_uint32
        self.audio = ctypes.cdll.LoadLibrary(_AUDIO_TOOLBOX)
        self.core = ctypes.cdll.LoadLibrary(_CORE_FOUNDATION)
        audio, core = self.audio, self.core
        audio.AudioComponentFindNext.restype = pointer
        audio.AudioComponentFindNext.argtypes = [pointer, ctypes.POINTER(_ComponentDescription)]
        audio.AudioComponentCopyName.argtypes = [pointer, ctypes.POINTER(pointer)]
        audio.AudioComponentInstanceNew.argtypes = [pointer, ctypes.POINTER(pointer)]
        audio.AudioComponentGetDescription.argtypes = [pointer, ctypes.POINTER(_ComponentDescription)]
        audio.AudioComponentInstanceDispose.argtypes = [pointer]
        audio.AudioUnitGetProperty.argtypes = [pointer, unsigned, unsigned, unsigned, pointer, ctypes.POINTER(unsigned)]
        audio.AudioUnitSetProperty.argtypes = [pointer, unsigned, unsigned, unsigned, pointer, unsigned]
        core.CFStringGetCString.argtypes = [pointer, ctypes.c_char_p, ctypes.c_long, unsigned]
        core.CFArrayGetCount.restype = ctypes.c_long
        core.CFArrayGetCount.argtypes = [pointer]
        core.CFArrayGetValueAtIndex.restype = pointer
        core.CFArrayGetValueAtIndex.argtypes = [pointer, ctypes.c_long]
        core.CFPropertyListCreateData.restype = pointer
        core.CFPropertyListCreateData.argtypes = [pointer, pointer, ctypes.c_long, ctypes.c_ulong, pointer]
        core.CFDataGetLength.restype = ctypes.c_long
        core.CFDataGetLength.argtypes = [pointer]
        core.CFDataGetBytePtr.restype = ctypes.POINTER(ctypes.c_char)
        core.CFDataGetBytePtr.argtypes = [pointer]
        core.CFRelease.argtypes = [pointer]

    def find_component(self, au_name: str) -> int | None:
        """The effect named so on this Mac ("Apple: AUMatrixReverb"), or None."""
        for effect_type in _EFFECT_TYPES:
            description = _ComponentDescription(int.from_bytes(effect_type.encode("ascii"), "big"), 0, 0, 0, 0)
            component = None
            while True:
                component = self.audio.AudioComponentFindNext(component, ctypes.byref(description))
                if not component:
                    break
                name_reference = ctypes.c_void_p()
                if self.audio.AudioComponentCopyName(component, ctypes.byref(name_reference)) == 0:
                    name = self._read_string(name_reference)
                    self.core.CFRelease(name_reference)
                    if name == au_name:
                        return component
        return None

    def read_codes(self, component: int) -> str:
        """The component's type, subtype and maker, as decimal numbers."""
        description = _ComponentDescription()
        if self.audio.AudioComponentGetDescription(component, ctypes.byref(description)) != 0:
            return ""
        codes = (description.component_type, description.component_subtype, description.component_manufacturer)
        return " ".join(str(code) for code in codes)

    def read_factory_presets(self, component: int) -> list[tuple[str, bytes]]:
        """Open the plugin, read each factory preset's name and plist, close it."""
        instance = ctypes.c_void_p()
        if self.audio.AudioComponentInstanceNew(component, ctypes.byref(instance)) != 0:
            return []
        try:
            return self._read_presets(instance)
        finally:
            self.audio.AudioComponentInstanceDispose(instance)

    def _read_presets(self, instance: ctypes.c_void_p) -> list[tuple[str, bytes]]:
        presets_array = ctypes.c_void_p()
        size = ctypes.c_uint32(ctypes.sizeof(ctypes.c_void_p))
        status = self.audio.AudioUnitGetProperty(
            instance, _FACTORY_PRESETS_PROPERTY, _GLOBAL_SCOPE, 0, ctypes.byref(presets_array), ctypes.byref(size)
        )
        if status != 0 or not presets_array.value:
            return []
        named_plists = []
        try:
            for index in range(self.core.CFArrayGetCount(presets_array)):
                preset_pointer = self.core.CFArrayGetValueAtIndex(presets_array, index)
                preset = ctypes.cast(preset_pointer, ctypes.POINTER(_Preset)).contents
                plist = self._read_preset_plist(instance, preset)
                if plist:
                    named_plists.append((self._read_string(ctypes.c_void_p(preset.name)), plist))
        finally:
            self.core.CFRelease(presets_array)
        return named_plists

    def _read_preset_plist(self, instance: ctypes.c_void_p, preset: _Preset) -> bytes:
        """The plugin's state with this preset chosen, as XML plist bytes (empty when it cannot be read)."""
        status = self.audio.AudioUnitSetProperty(
            instance, _PRESENT_PRESET_PROPERTY, _GLOBAL_SCOPE, 0, ctypes.byref(preset), ctypes.sizeof(_Preset)
        )
        class_info = ctypes.c_void_p()
        size = ctypes.c_uint32(ctypes.sizeof(ctypes.c_void_p))
        if status != 0 or self.audio.AudioUnitGetProperty(
            instance, _CLASS_INFO_PROPERTY, _GLOBAL_SCOPE, 0, ctypes.byref(class_info), ctypes.byref(size)
        ):
            return b""
        plist_data = self.core.CFPropertyListCreateData(None, class_info, _XML_PLIST_FORMAT, 0, None)
        self.core.CFRelease(class_info)
        if not plist_data:
            return b""
        plist = ctypes.string_at(self.core.CFDataGetBytePtr(plist_data), self.core.CFDataGetLength(plist_data))
        self.core.CFRelease(plist_data)
        return plist

    def _read_string(self, string_reference: ctypes.c_void_p) -> str:
        buffer = ctypes.create_string_buffer(_NAME_BUFFER_BYTES)
        self.core.CFStringGetCString(string_reference, buffer, _NAME_BUFFER_BYTES, _UTF8_ENCODING)
        return buffer.value.decode("utf-8", errors="replace")


def _print_presets_as_json(au_name: str) -> None:
    """The child process's answer: the plugin's factory presets, each with its plist in base64."""
    entries = [
        {"name": name, "plist": base64.b64encode(plist).decode("ascii")} for name, plist in _read_in_app(au_name)
    ]
    print(json.dumps(entries))


if __name__ == "__main__":
    _print_presets_as_json(sys.argv[1])
