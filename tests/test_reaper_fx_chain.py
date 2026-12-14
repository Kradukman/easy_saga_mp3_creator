"""A folder track's effects written as Reaper's <FXCHAIN> chunk, one plugin of each kind, and a VST's preset."""

import base64
import re
from dataclasses import replace

from easy_saga.core.episode.montage.montage_model import MontageFolder, MontagePlan, MontageTrack
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.reaper.reaper_fx_chain import write_fx_chain
from easy_saga.core.reaper.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.reaper.reaper_presets import ReaperPreset, find_preset
from easy_saga.core.reaper.reaper_project_reading import read_reaper_project, write_reaper_project_text
from reaper_plugins_fixtures import (
    MUD_FREE_HEX,
    TEMPO_DELAY_OPENING,
    TEMPO_DELAY_PRESET_LINES,
    write_au_and_js_presets,
    write_reaeq_presets,
    write_vst3_presets,
)

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
PRO_Q = ReaperPlugin(PluginKind.VST3, "Pro-Q 3", "FabFilter", "Pro-Q 3.vst3", "1234{ABCDEF0123456789ABCDEF0123456789}")
DELAY = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay", "1635083896 1684368505 1634758764")
LOUDNESS = ReaperPlugin(PluginKind.JS, "Loudness Meter", "Cockos", "analysis/loudness_meter")


def test_each_plugin_is_written_as_reaper_finds_it_in_chain_order():
    lines = write_fx_chain((REAEQ, PRO_Q, DELAY, LOUDNESS), "    ", "  ")

    assert lines[0] == "    <FXCHAIN" and lines[-1] == "    >"
    openings = [line.strip() for line in lines if line.strip().startswith(("<VST", "<AU", "<JS"))]
    assert openings == [
        '<VST "VST: ReaEQ (Cockos)" "reaeq.vst.dylib" 0 "" 1919247729 ""',
        '<VST "VST3: Pro-Q 3 (FabFilter)" "Pro-Q 3.vst3" 0 "" 1234{ABCDEF0123456789ABCDEF0123456789} ""',
        '<AU "AU: AUDelay (Apple)" "Apple: AUDelay" "" 1635083896 1684368505 1634758764',  # its type, subtype, maker
        '<JS analysis/loudness_meter ""',  # bare, as Reaper writes it
    ]
    assert sum(line.strip() == "BYPASS 0 0 0" for line in lines) == 4
    assert len({line for line in lines if re.fullmatch(r"\s*FXID \{[0-9A-F-]{36}\}", line)}) == 4


def test_no_plugin_no_chain():
    assert write_fx_chain((), "    ", "  ") == []


def test_a_folder_with_plugins_carries_them_and_the_project_reads_back_the_same():
    joe = MontageFolder("Joe", tracks=(MontageTrack("Joe 1", ()),), plugins=(REAEQ,))
    project_text = write_reaper_project(MontagePlan(MontageFolder("Characters", (joe,))))

    assert project_text.count("<FXCHAIN") == 1
    assert re.search(r'NAME "Joe"\n\s*ISBUS 1 1\n\s*<FXCHAIN\n', project_text)
    assert write_reaper_project_text(read_reaper_project(project_text)) == project_text


def test_a_vst_preset_is_written_in_its_chunk_as_reaper_writes_it(tmp_path):
    mud_free = replace(REAEQ, preset_name="stock - Mud Free")
    resource_folder = write_reaeq_presets(tmp_path)

    lines = [
        line.strip()
        for line in write_fx_chain((mud_free,), "", "  ", lambda plugin: find_preset(resource_folder, plugin))
    ]

    opening = lines.index('<VST "VST: ReaEQ (Cockos)" "reaeq.vst.dylib" 0 "" 1919247729 ""')
    closing = lines.index(">", opening)
    header_line, *settings_lines, name_line = lines[opening + 1 : closing]
    data = bytes.fromhex(MUD_FREE_HEX)[:212]
    assert base64.b64decode(header_line) == data[:60]  # 2 inputs and 2 outputs: a 60-byte header, as in Reaper's
    assert b"".join(base64.b64decode(line) for line in settings_lines) == data[60:]
    assert all(len(base64.b64decode(line)) == 96 for line in settings_lines[:-1])
    assert name_line == "AHN0b2NrIC0gTXVkIEZyZWUAAAAAAA=="  # the very line Reaper wrote for this preset
    assert lines[closing + 1] == 'PRESETNAME "stock - Mud Free"'


def test_a_preset_no_longer_there_leaves_the_plugin_with_its_defaults(tmp_path):
    gone = replace(REAEQ, preset_name="Gone")

    lines = write_fx_chain((gone,), "", "  ", lambda plugin: find_preset(write_reaeq_presets(tmp_path), plugin))

    assert not any("PRESETNAME" in line for line in lines)
    opening = next(index for index, line in enumerate(lines) if line.strip().startswith("<VST"))
    assert [line.strip() for line in lines[opening + 1 : opening + 4]] == [*REAEQ_EMPTY_BLOCK, ">"]


# The empty block that loaded in Reaper (the user's test project, folder 2 for ReaComp, 6 for ReaEQ): 2 inputs,
# 2 outputs, no settings, then the "no preset" line.
REACOMP_EMPTY_BLOCK = ["bWNlcu9e7f4CAAAAAQAAAAAAAAACAAAAAAAAAAIAAAABAAAAAAAAAAIAAAAAAAAAAAAAAAAAAAAAABAA", "AAAQAAAA"]
REAEQ_EMPTY_BLOCK = ["cWVlcu9e7f4CAAAAAQAAAAAAAAACAAAAAAAAAAIAAAABAAAAAAAAAAIAAAAAAAAAAAAAAAAAAAAAABAA", "AAAQAAAA"]


def test_a_vst_without_a_preset_gets_the_empty_block_reaper_loads_and_keeps_its_defaults():
    reacomp = ReaperPlugin(PluginKind.VST, "ReaComp", "Cockos", "reacomp.vst.dylib", "1919247213")

    lines = [line.strip() for line in write_fx_chain((reacomp,), "", "  ")]

    opening = lines.index('<VST "VST: ReaComp (Cockos)" "reacomp.vst.dylib" 0 "" 1919247213 ""')
    assert lines[opening + 1 : opening + 4] == [*REACOMP_EMPTY_BLOCK, ">"]
    assert not any(line.startswith("PRESETNAME") for line in lines)


def test_the_other_kinds_are_written_without_a_block():
    lines = [line.strip() for line in write_fx_chain((DELAY, LOUDNESS), "", "  ")]

    for opening in (
        '<AU "AU: AUDelay (Apple)" "Apple: AUDelay" "" 1635083896 1684368505 1634758764',
        '<JS analysis/loudness_meter ""',
    ):
        assert lines[lines.index(opening) + 1] == ">"


def test_an_aus_preset_is_written_as_reaper_wrote_it_in_the_users_project(tmp_path):
    resource_folder = write_au_and_js_presets(tmp_path)
    reverb = ReaperPlugin(
        PluginKind.AU, "AUMatrixReverb", "Apple", "Apple: AUMatrixReverb", preset_name="my preset for claude"
    )

    lines = [
        line.strip()
        for line in write_fx_chain((reverb,), "", "  ", lambda plugin: find_preset(resource_folder, plugin))
    ]

    opening = next(index for index, line in enumerate(lines) if line.startswith('<AU "AU: AUMatrixReverb (Apple)"'))
    state_lines = lines[opening + 1 : lines.index(">", opening)]
    assert [len(line) for line in state_lines] == [128] * 8 + [52]  # 807 bytes by 96, as in Tasheman08_v5
    assert lines[lines.index(">", opening) + 1] == 'PRESETNAME "my preset for claude"'


def test_a_js_effects_preset_is_its_slider_line_then_its_name(tmp_path):
    resource_folder = write_au_and_js_presets(tmp_path)
    equalizer = ReaperPlugin(PluginKind.JS, "loser/4BandEQ", "", "loser/4BandEQ", preset_name="js_preset_for_claude")

    lines = [
        line.strip()
        for line in write_fx_chain((equalizer,), "", "  ", lambda plugin: find_preset(resource_folder, plugin))
    ]

    opening = lines.index('<JS loser/4BandEQ ""')  # bare, as Reaper writes it
    assert lines[opening + 1].startswith("0 200 0 2000 0 5000 0 0 - -")
    assert lines[opening + 1].endswith(" js_preset_for_claude")
    assert lines[opening + 3] == "PRESETNAME js_preset_for_claude"  # quoted only when it has a space


def test_an_aus_factory_preset_is_written_like_the_users_with_its_name_after():
    factory = ReaperPreset("Large Hall", b"<?xml?>", is_factory=True)
    reverb = ReaperPlugin(PluginKind.AU, "AUMatrixReverb", "Apple", "Apple: AUMatrixReverb", "1 2 3", "Large Hall")

    lines = [line.strip() for line in write_fx_chain((reverb,), "", "  ", lambda plugin: factory)]

    assert lines[5] == '<AU "AU: AUMatrixReverb (Apple)" "Apple: AUMatrixReverb" "" 1 2 3'  # its type, subtype, maker
    assert lines[6:9] == [base64.b64encode(b"<?xml?>").decode("ascii"), ">", 'PRESETNAME "Large Hall"']


def test_a_js_factory_preset_ends_with_its_name_in_reapers_short_numbers():
    sampler = ReaperPreset("80's Sampler", b"8.000000 -60.000000 0.010000 22050.000000 - -:", is_factory=True)
    mangler = ReaperPlugin(PluginKind.JS, "paranoia", "", "remaincalm_org/paranoia_mangler", preset_name="80's Sampler")

    lines = [line.strip() for line in write_fx_chain((mangler,), "", "  ", lambda plugin: sampler)]

    # As Reaper saved it (presets_check_2.rpp, 2026-12-05).
    assert lines[5:9] == [
        '<JS remaincalm_org/paranoia_mangler ""',
        '8 -60 0.01 22050 - - "80\'s Sampler"',
        ">",
        'PRESETNAME "80\'s Sampler"',
    ]


def test_a_vst3_with_its_preset_is_written_exactly_as_reaper_wrote_it(tmp_path):
    resource_folder = write_vst3_presets(tmp_path)
    tempo_delay = ReaperPlugin(
        PluginKind.VST3,
        "Tempo Delay",
        "Voxengo",
        "Tempo_Delay.vst3",  # as Reaper's plugin list writes it
        "1791662028{BDD4C94550FF49BAA9C9D8F266CE8C8E",  # the list leaves out the "}"
        "vst3_for_claude",
    )

    lines = [
        line.strip()
        for line in write_fx_chain((tempo_delay,), "", "  ", lambda plugin: find_preset(resource_folder, plugin))
    ]

    opening = lines.index(TEMPO_DELAY_OPENING)
    assert lines[opening + 1 : opening + 13] == list(TEMPO_DELAY_PRESET_LINES)  # header, settings, name: as Reaper's
    assert lines[opening + 13 : opening + 15] == [">", "PRESETNAME vst3_for_claude"]
