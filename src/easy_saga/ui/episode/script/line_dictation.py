"""Dictating one line of the script (a dialog or an indication): the user types the character, then dictates its words.

Three ways, each starting and stopping it: Cmd+D (Ctrl+D elsewhere), the editor's right-click entry "🎤 Dictate this
line" / "⏹ Stop dictating", and the 🎤 / ⏹ beside the line's tag (`element_type_gutter.py`). The dictation itself is
`script_dictation.py` (shared with Livetyping).
"""

from PySide6.QtCore import QObject, Qt
from PySide6.QtGui import QAction, QKeySequence

from easy_saga.ui.common.dictation_settings import LINE_DICTATION_SHORTCUT
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.episode.script.editor.script_editor import ScriptEditor
from easy_saga.ui.episode.script.script_dictation import ScriptDictation


class LineDictation(QObject):
    """The shortcut, the menu entry and the gutter's mark of the dictation of one line."""

    def __init__(self, script_dictation: ScriptDictation, script_editor: ScriptEditor) -> None:
        super().__init__(script_editor)
        self._dictation = script_dictation
        self._script_editor = script_editor
        self.toggle_action = QAction(script_editor)  # the shortcut, wherever the cursor is in the editor
        self.toggle_action.setShortcut(QKeySequence(LINE_DICTATION_SHORTCUT))
        self.toggle_action.setShortcutContext(Qt.ShortcutContext.WidgetShortcut)
        self.toggle_action.triggered.connect(script_dictation.toggle_line)
        script_editor.addAction(self.toggle_action)
        # The right-click entry: shown only where it applies (a hidden action's shortcut would not work, so it has its
        # own action; its shortcut is only shown, active only while the menu is open).
        self.menu_action = QAction(script_editor)
        self.menu_action.setShortcut(QKeySequence(LINE_DICTATION_SHORTCUT))
        self.menu_action.triggered.connect(script_dictation.toggle_line)
        script_editor.set_edit_menu_actions([self.menu_action])
        script_editor.gutter.dictation_clicked.connect(script_dictation.toggle_line)
        script_dictation.state_changed.connect(self._show_state)
        script_editor.cursorPositionChanged.connect(self._show_state)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.toggle_action.setText(self.tr("Dictate this line"))
        self._show_state()

    def _show_state(self) -> None:
        dictated_block_number = self._dictation.get_dictated_block_number()
        self._script_editor.gutter.set_dictated_block_number(dictated_block_number)
        is_dictating = dictated_block_number is not None
        self.menu_action.setText(self.tr("⏹ Stop dictating") if is_dictating else self.tr("🎤 Dictate this line"))
        self.menu_action.setVisible(is_dictating or self._dictation.can_dictate_line())
