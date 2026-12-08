"""The Rushes section of the tests of Rushes ▸ Characters and Rushes ▸ Takes: a short script, one rush of silence
whose transcript says its dialogs, linked (not tests)."""

from pathlib import Path

import numpy
import soundfile

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import build_rush_transcript
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common import model_download
from easy_saga.ui.episode.rushes.rushes_section import CHARACTERS_TAB_INDEX, RushesSection

SAMPLE_RATE = 16000
SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 1"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.CHARACTER, "NELI"),
    ScriptElement(ScriptElementType.DIALOG, "Par ici, vite ! La porte est fermée."),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Attends-moi, je ne vois rien."),
]
CLIPS = (
    SubtitleSegment(0.5, 1.5, "Hello all."),
    SubtitleSegment(2.0, 4.0, "Par ici, vite ! La porte est fermée."),
    SubtitleSegment(4.5, 5.5, "Par ici, vite ! La"),  # a bad take of the same dialog (stopped in a sentence)
    SubtitleSegment(6.0, 7.5, "Attends-moi, je ne vois rien."),
)


def _build_section(qtbot, tmp_path, monkeypatch, script=SCRIPT, clips=CLIPS, tab_index=CHARACTERS_TAB_INDEX):
    monkeypatch.setattr(model_download, "is_speech_model_downloaded", lambda: True)
    rush_path = tmp_path / "take.wav"
    rush_seconds = int(clips[-1].end_seconds) + 2
    soundfile.write(str(rush_path), numpy.zeros(SAMPLE_RATE * rush_seconds, dtype="float32"), SAMPLE_RATE)
    section = RushesSection((str(rush_path),), (build_rush_transcript(rush_path, "fr", clips),))
    qtbot.addWidget(section)
    section.resize(1200, 800)
    section.show()
    rushes_tab = section.rushes_tab
    qtbot.waitUntil(lambda: rushes_tab.blocks and rushes_tab.blocks[0].is_loaded(), timeout=10000)
    rushes_tab.set_script(analyze_script_elements(script, Path("episode.fountain")))
    rushes_tab.dialog_linking.link_now()
    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].clip_marks[0].link is not None, timeout=5000)
    section.show_tab(tab_index)
    return section
