"""A plugin's presets: the user's as Reaper saved them (presets/vst-, au-, js-….ini), then the factory ones (a JS
effect's .rpl library, an AU's from the plugin), found again by name; an AU's state framed as Reaper writes it."""

from dataclasses import replace

from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_presets import ReaperPreset, find_preset, frame_au_state, list_presets
from reaper_plugins_fixtures import MUD_FREE_HEX, write_au_and_js_presets, write_reaeq_presets, write_vst3_presets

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


MATRIX_REVERB = ReaperPlugin(PluginKind.AU, "AUMatrixReverb", "Apple", "Apple: AUMatrixReverb")
FOUR_BAND_EQ = ReaperPlugin(PluginKind.JS, "loser/4BandEQ", "", "loser/4BandEQ")
MANGLER = ReaperPlugin(PluginKind.JS, "remaincalm_org/paranoia_mangler", "", "remaincalm_org/paranoia_mangler")


def test_a_vst3s_presets_are_read_from_its_file_named_with_spaces_and_missing_files_give_none(tmp_path):
    tempo_delay = ReaperPlugin(PluginKind.VST3, "Tempo Delay", "Voxengo", "Tempo_Delay.vst3", "1791662028{BDD4")

    (preset,) = list_presets(write_vst3_presets(tmp_path), tempo_delay)  # vst3-Tempo Delay.ini

    assert (preset.name, len(preset.data), preset.is_factory) == ("vst3_for_claude", 952, False)
    assert list_presets(tmp_path / "nowhere", REAEQ) == []


def test_an_au_users_preset_is_its_whole_state_and_is_framed_back_from_its_plist_and_name(tmp_path):
    (preset,) = list_presets(write_au_and_js_presets(tmp_path), MATRIX_REVERB)

    assert (preset.name, len(preset.data), preset.is_factory) == ("my preset for claude", 807, False)
    plist = preset.data[preset.data.index(b"<?xml") : preset.data.index(b"</plist>\n") + len(b"</plist>\n")]
    assert frame_au_state(plist, "my preset for claude") == preset.data  # as Reaper writes it in a project


def test_a_js_effects_users_presets_are_their_slider_lines_ending_with_their_names(tmp_path):
    presets = list_presets(write_au_and_js_presets(tmp_path), FOUR_BAND_EQ)

    assert [preset.name for preset in presets] == ["js save", "js_preset_for_claude"]
    assert presets[0].data.decode().startswith("0 4558 0 2000 0 5000 0 0 - -")
    assert presets[0].data.decode().endswith(' "js save"') and presets[1].data.decode().endswith(
        " js_preset_for_claude"
    )


def test_a_js_effects_library_gives_factory_presets_after_the_users(tmp_path):
    resource_folder = write_au_and_js_presets(tmp_path)

    presets = list_presets(resource_folder, MANGLER)

    assert [(preset.name, preset.is_factory) for preset in presets] == [
        ("Full Reset", True),
        ("Full Reset (100% Wet)", True),
    ]
    assert presets[0].data.decode().startswith("0.000000 -3.000000 -3.000000 12000.000000 1.000000")
    assert presets[1].data.decode().endswith(" - -")  # without the name: the writer adds it


def test_the_librarys_presets_copied_by_reaper_into_the_users_file_stay_factory_presets(tmp_path):
    resource_folder = write_au_and_js_presets(tmp_path)
    copied_line = b"8.000000 -60.000000 - -:"  # how Reaper copies them: no name (seen 2026-12-05)
    (resource_folder / "presets" / "js-remaincalm_org_paranoia_mangler.ini").write_text(
        f"[General]\nNbPresets=1\n\n[Preset0]\nData={copied_line.hex().upper()}\nLen={len(copied_line) - 1}\n"
        "Name=Full Reset\n",
        encoding="utf-8",
    )

    presets = list_presets(resource_folder, MANGLER)

    assert [(preset.name, preset.is_factory) for preset in presets] == [
        ("Full Reset", True),  # the copy, read first, still a factory preset
        ("Full Reset (100% Wet)", True),
    ]


def test_an_aus_factory_presets_come_from_the_plugin_after_the_users_without_the_same_names(tmp_path):
    resource_folder = write_au_and_js_presets(tmp_path)
    factory = [ReaperPreset("Large Hall", b"hall", True), ReaperPreset("my preset for claude", b"other", True)]

    presets = list_presets(resource_folder, MATRIX_REVERB, lambda plugin: factory)

    assert [(preset.name, preset.is_factory) for preset in presets] == [
        ("my preset for claude", False),
        ("Large Hall", True),
    ]
    chosen = replace(MATRIX_REVERB, preset_name="Large Hall")
    assert find_preset(resource_folder, chosen, lambda plugin: factory).data == b"hall"
