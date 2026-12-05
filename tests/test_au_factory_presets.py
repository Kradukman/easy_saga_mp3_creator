"""An AU's factory presets, read from the plugin (macOS): each a plist with its settings, framed as Reaper writes it."""

import plistlib
import subprocess
import sys

import pytest

from easy_saga.core.reaper import au_factory_presets
from easy_saga.core.reaper.au_factory_presets import list_au_factory_presets
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin

MATRIX_REVERB = ReaperPlugin(PluginKind.AU, "AUMatrixReverb", "Apple", "Apple: AUMatrixReverb")
on_mac_only = pytest.mark.skipif(sys.platform != "darwin", reason="AU plugins are macOS's")


@pytest.fixture(autouse=True)
def fresh_presets():
    """Each test reads the plugins again (they are remembered for the session)."""
    au_factory_presets._list_presets_by_name.cache_clear()
    yield
    au_factory_presets._list_presets_by_name.cache_clear()


@on_mac_only
def test_an_apple_aus_factory_presets_are_read_with_their_settings():
    presets = list_au_factory_presets(MATRIX_REVERB)

    assert len(presets) == 13 and all(preset.is_factory for preset in presets)
    large_hall = next(preset for preset in presets if preset.name == "Large Hall")
    plist_bytes = large_hall.data[large_hall.data.index(b"<?xml") : large_hall.data.index(b"</plist>\n") + 9]
    plist = plistlib.loads(plist_bytes)
    assert plist["data"] and plist["subtype"] == int.from_bytes(b"mrev", "big")  # every setting of the preset
    assert large_hall.data.endswith(b"\x0b\0\0\0Large Hall\0" + bytes(5))  # as Reaper frames it when it is chosen
    assert plist["name"] == "Large Hall"


@on_mac_only
def test_an_aus_codes_are_read_from_the_macs_list_of_plugins():
    assert au_factory_presets.find_au_codes("Apple: AUMatrixReverb") == "1635083896 1836213622 1634758764"
    assert au_factory_presets.find_au_codes("Nobody: Nothing") == ""


@on_mac_only
def test_another_makers_au_is_read_in_a_child_process_and_an_unknown_one_has_none():
    unknown = ReaperPlugin(PluginKind.AU, "Nothing", "Nobody", "Nobody: Nothing")

    assert list_au_factory_presets(unknown) == []
    assert [name for name, _plist in au_factory_presets._read_in_child("Apple: AUMatrixReverb")][:2] == [
        "Small Room",
        "Medium Room",
    ]


def test_a_child_process_that_fails_or_hangs_gives_none(monkeypatch):
    def hang(*_arguments, **_options):
        raise subprocess.TimeoutExpired("python", 10)

    monkeypatch.setattr(au_factory_presets.subprocess, "run", hang)

    assert au_factory_presets._read_in_child("Some Maker: Some Plugin") == []


def test_other_kinds_have_no_factory_presets_from_a_plugin():
    reaeq = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")

    assert list_au_factory_presets(reaeq) == []
