"""A Reaper resource folder with a few plugins of each kind, written as Reaper writes its lists."""

from pathlib import Path

VST_LIST = """[vstcache]
reaeq.vst.dylib=80E66AF14195DC01,1919247729,ReaEQ (Cockos)
reafir.vst.dylib=80E66AF14195DC01,1919247986,ReaFir (FFT EQ+Dynamics Processor) (Cockos)
reasynth.vst.dylib=80E66AF14195DC01,1919251321,ReaSynth (Cockos)!!!VSTi
broken.vst.dylib=80E66AF14195DC01
Pro-Q 3.vst3=00AB,1234{ABCDEF0123456789ABCDEF0123456789},Pro-Q 3 (FabFilter)
"""
AU_LIST = """[auplugins]
Apple: AUDelay=<!inst>
Apple: AUSampler=<inst>
"""
JS_LIST = """VERSION 1
NAME analysis/loudness_meter "JS: Loudness Meter Peak/RMS/LUFS (Cockos)"
NAME delay/delay_lowres "JS: Delay (Lo-Fi)"
"""
TAGS = """[category]
reaeq.vst.dylib=EQ
reafir.vst.dylib=Tools|EQ
[developer]
Apple: AUDelay=Apple
"""


def write_resource_folder(folder: Path) -> Path:
    folder.mkdir()
    (folder / "reaper-vstplugins_arm64.ini").write_text(VST_LIST, encoding="utf-8")
    (folder / "reaper-auplugins_arm64.ini").write_text(AU_LIST, encoding="utf-8")
    (folder / "reaper-auplugins_arm64-bc.ini").write_text("[auplugins]\nOld: Thing=<!inst>\n", encoding="utf-8")
    (folder / "reaper-jsfx.ini").write_text(JS_LIST, encoding="utf-8")
    (folder / "reaper-fxtags.ini").write_text(TAGS, encoding="utf-8")
    return folder


# ReaEQ's "stock - Mud Free" as Reaper saves it (presets/vst-reaeq.ini), its data split in Data and Data_1 here to
# also read a long preset's continuation.
MUD_FREE_HEX = (
    "71656572EE5EEDFE02000000010000000000000002000000000000000200000001000000000000000200000000000000980000000100000000"
    "000000200000000400000004000000010000000000000000C06240000000000000F03F000000000000004002000000010000000000000000B0"
    "7340524233CFB909E03F7F6ABC749318E03F0200000001000000000000000000844020B8B4929E97E63F000000000000F03F02000000010000"
    "00171C00ED47EEB740D90A61E91A04F33F00000000000000400100000001000000000000000000F03FEC"
)
REAEQ_PRESETS = f"""[General]
NbPresets=2

[Preset0]
Data=00
Len=1
Name=Tiny

[Preset1]
Data={MUD_FREE_HEX[:200]}
Data_1={MUD_FREE_HEX[200:]}
Len=212
Name=stock - Mud Free
"""


def write_reaeq_presets(resource_folder: Path) -> Path:
    presets_folder = resource_folder / "presets"
    presets_folder.mkdir(parents=True, exist_ok=True)
    (presets_folder / "vst-reaeq.ini").write_text(REAEQ_PRESETS, encoding="utf-8")
    return resource_folder
