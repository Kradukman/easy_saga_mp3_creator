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
