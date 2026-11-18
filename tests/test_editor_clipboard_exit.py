"""The app quits cleanly after a copy: the clipboard's data is made in Python (see editor_clipboard.py)."""

import os
import subprocess
import sys
from pathlib import Path

_COPY_THEN_QUIT = """
import sys
from PySide6.QtWidgets import QApplication
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor

app = QApplication(sys.argv)
editor = ScriptEditor()
editor.set_elements(
    [ScriptElement(ScriptElementType.CHARACTER, "JOE"), ScriptElement(ScriptElementType.DIALOG, "Salut.")]
)
editor.selectAll()
editor.copy()
"""


def test_quitting_after_a_copy_does_not_crash():
    source_folder = Path(__file__).resolve().parents[1] / "src"
    environment = {**os.environ, "QT_QPA_PLATFORM": "offscreen", "PYTHONPATH": str(source_folder)}

    copy_run = subprocess.run([sys.executable, "-c", _COPY_THEN_QUIT], env=environment, capture_output=True, timeout=60)

    assert copy_run.returncode == 0, copy_run.stderr.decode(errors="replace")
