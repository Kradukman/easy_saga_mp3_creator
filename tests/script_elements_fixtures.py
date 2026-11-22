"""Fixtures of test_script_elements.py, shared with the test files its tests moved to (not tests)."""

from pathlib import Path

from easy_saga.core.episode.script.editing.script_elements import (
    InlineSegment,
    ScriptElement,
)
from easy_saga.core.episode.script.script_element_type import ScriptElementType as Type


def _write_script(tmp_path: Path, file_name: str, text: str) -> Path:
    script_path = tmp_path / file_name
    script_path.write_text(text, encoding="utf-8")
    return script_path


EDITED_ELEMENTS = [
    ScriptElement(Type.SCENE, "Scène 1 - Le hangar"),
    ScriptElement(Type.SOUND_DESIGN, "Explosions en fond"),
    ScriptElement(Type.CHARACTER, "Neli"),
    ScriptElement(Type.INDICATION, "essoufflée", is_in_speech=True),
    ScriptElement(Type.DIALOG, "Par ici ! (hurlant) Vite !", inline_segments=(InlineSegment(10, 19, Type.INDICATION),)),
    ScriptElement(Type.SOUND_DESIGN, "une porte claque", is_in_speech=True),
    ScriptElement(Type.DIALOG, "On y va."),
    ScriptElement(Type.INDICATION, "Ils courent vers la navette"),
    ScriptElement(Type.MUSIC, "Thème de l'évasion"),
    ScriptElement(Type.CHARACTER, "Kergan"),
    ScriptElement(Type.DIALOG, "Attends-moi !"),
    ScriptElement(Type.NOTE, "à réécrire"),
]
