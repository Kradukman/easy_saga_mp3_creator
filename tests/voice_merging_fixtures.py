"""Fixtures of test_voice_merging.py, shared with the test files its tests moved to (not tests)."""

from pathlib import Path

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_transcript import (
    ClipLink,
    ClipMarks,
    RushTranscript,
)
from easy_saga.core.episode.rushes.script_dialogs import list_dialog_lines
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType

SCRIPT = [
    ScriptElement(ScriptElementType.CHARACTER, "C3PO"),
    ScriptElement(ScriptElementType.DIALOG, "Oh non."),
    ScriptElement(ScriptElementType.CHARACTER, "LUKE"),
    ScriptElement(ScriptElementType.DIALOG, "Vite !"),
]


DIALOG_LINES = list_dialog_lines(analyze_script_elements(SCRIPT, Path("episode.fountain")))


C3PO, LUKE = (ClipLink(dialog_line.line_index, dialog_line.text) for dialog_line in DIALOG_LINES)


def _transcript(*clips, outtake_voices=frozenset()):
    """`clips`: (voice, linked dialog or None) per clip."""
    segments = tuple(SubtitleSegment(row, row + 0.5, "…") for row in range(len(clips)))
    clip_marks = tuple(ClipMarks(link=link, voice=voice) for voice, link in clips)
    return RushTranscript("/rushes/take.wav", "fr", 1, 1, segments, clip_marks, outtake_voices)
