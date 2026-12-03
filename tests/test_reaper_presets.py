"""A plugin's presets as Reaper saved them (presets/vst-<plugin>.ini), found again by name."""

from dataclasses import replace

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.common.reaper_presets import find_preset, list_presets
from reaper_plugins_fixtures import MUD_FREE_HEX, write_reaeq_presets

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")


def test_a_vsts_presets_are_read_with_their_data_continued_and_cut_at_their_length(tmp_path):
    presets = list_presets(write_reaeq_presets(tmp_path), REAEQ)

    assert [preset.name for preset in presets] == ["Tiny", "stock - Mud Free"]
    assert presets[1].data == bytes.fromhex(MUD_FREE_HEX)[:212]  # the byte after Len is not part of it


def test_the_chosen_preset_is_found_by_name_and_a_missing_one_is_not(tmp_path):
    resource_folder = write_reaeq_presets(tmp_path)

    assert find_preset(resource_folder, replace(REAEQ, preset_name="stock - Mud Free")).name
    assert find_preset(resource_folder, replace(REAEQ, preset_name="Gone")) is None
    assert find_preset(resource_folder, REAEQ) is None  # no preset chosen


def test_other_kinds_and_missing_files_have_no_preset(tmp_path):
    delay = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")

    assert list_presets(write_reaeq_presets(tmp_path), delay) == []
    assert list_presets(tmp_path / "nowhere", REAEQ) == []
