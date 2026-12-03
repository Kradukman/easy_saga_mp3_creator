"""A folder track's effects written as Reaper's <FXCHAIN> chunk, one plugin of each kind, and a VST's preset."""

import base64
import re
from dataclasses import replace

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.common.reaper_presets import find_preset
from easy_saga.core.episode.montage.montage_model import MontageFolder, MontagePlan, MontageTrack
from easy_saga.core.episode.montage.reaper_fx_chain import write_fx_chain
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.episode.montage.reaper_project_reading import read_reaper_project, write_reaper_project_text
from reaper_plugins_fixtures import MUD_FREE_HEX, write_reaeq_presets

REAEQ = ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
PRO_Q = ReaperPlugin(PluginKind.VST3, "Pro-Q 3", "FabFilter", "Pro-Q 3.vst3", "1234{ABCDEF0123456789ABCDEF0123456789}")
DELAY = ReaperPlugin(PluginKind.AU, "AUDelay", "Apple", "Apple: AUDelay")
LOUDNESS = ReaperPlugin(PluginKind.JS, "Loudness Meter", "Cockos", "analysis/loudness_meter")


def test_each_plugin_is_written_as_reaper_finds_it_in_chain_order():
    lines = write_fx_chain((REAEQ, PRO_Q, DELAY, LOUDNESS), "    ", "  ")

    assert lines[0] == "    <FXCHAIN" and lines[-1] == "    >"
    openings = [line.strip() for line in lines if line.strip().startswith(("<VST", "<AU", "<JS"))]
    assert openings == [
        '<VST "VST: ReaEQ (Cockos)" "reaeq.vst.dylib" 0 "" 1919247729 ""',
        '<VST "VST3: Pro-Q 3 (FabFilter)" "Pro-Q 3.vst3" 0 "" 1234{ABCDEF0123456789ABCDEF0123456789} ""',
        '<AU "AU: AUDelay (Apple)" "Apple: AUDelay" ""',
        '<JS "analysis/loudness_meter" ""',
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

    for opening in ('<AU "AU: AUDelay (Apple)" "Apple: AUDelay" ""', '<JS "analysis/loudness_meter" ""'):
        assert lines[lines.index(opening) + 1] == ">"
