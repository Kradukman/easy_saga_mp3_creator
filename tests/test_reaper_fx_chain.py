"""A folder track's effects written as Reaper's <FXCHAIN> chunk, one plugin of each kind."""

import re

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.episode.montage.montage_model import MontageFolder, MontagePlan, MontageTrack
from easy_saga.core.episode.montage.reaper_fx_chain import write_fx_chain
from easy_saga.core.episode.montage.reaper_project import write_reaper_project
from easy_saga.core.episode.montage.reaper_project_reading import read_reaper_project, write_reaper_project_text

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
