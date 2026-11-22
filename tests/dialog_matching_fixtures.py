"""Fixtures of test_dialog_matching.py, shared with the test files its tests moved to (not tests)."""

from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import (
    RushTranscript,
)
from easy_saga.core.episode.rushes.script_dialogs import DialogLine, list_dialog_lines
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType

SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 1"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.CHARACTER, "NELI"),
    ScriptElement(ScriptElementType.DIALOG, "Par ici, vite ! La porte est fermée."),
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 2"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.CHARACTER, "NELI"),
    ScriptElement(ScriptElementType.DIALOG, "Attends-moi, je ne vois rien du tout."),
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 3"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.DIALOG, "On y va maintenant."),
]


def _dialog_lines():
    return list_dialog_lines(analyze_script_elements(SCRIPT, Path("episode.fountain")))


def _transcript(*clip_texts, clip_marks=()):
    segments = tuple(SubtitleSegment(index * 3.0, index * 3.0 + 2.0, text) for index, text in enumerate(clip_texts))
    return RushTranscript("/rushes/take.wav", "fr", 1, 1, segments, clip_marks)


# Luc's rush: Leia's whole dialog "Et maintenant ?" is the start of one of Luc's.
EXCLUSION_DIALOGS = (
    DialogLine(2, "LUC", "SCÈNE 1", "Tu viens avec moi sur la planète rouge ?"),
    DialogLine(4, "LEIA", "SCÈNE 1", "Et maintenant ?"),
    DialogLine(6, "LUC", "SCÈNE 1", "Et maintenant ? Où va-t'on ce soir ?"),
    DialogLine(8, "LUC", "SCÈNE 1", "Il faut réparer le vaisseau avant demain."),
    DialogLine(10, "LEIA", "SCÈNE 1", "Je pilote, tu tires sur les chasseurs."),
)


LUCS_TAKES = ("Tu viens avec moi sur la planète rouge ?", "Il faut réparer le vaisseau avant demain.")
