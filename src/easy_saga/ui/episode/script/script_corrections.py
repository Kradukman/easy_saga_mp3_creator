"""The user's corrections of the analysis, undoable: line types (right-click), characters, structure.

`ScriptCorrections` owns the undo stack of the corrections and its Undo / Redo actions. Each change goes
through the stack and into `EpisodeScriptState.set_corrections`; `corrections_applied` then asks the tab to
show the corrected script.
"""

from PySide6.QtCore import QObject, Qt, Signal
from PySide6.QtGui import QAction, QKeySequence, QUndoCommand, QUndoStack
from PySide6.QtWidgets import QWidget

from easy_saga.core.episode.script.analysis.type_corrections import TypeCorrection
from easy_saga.core.episode.script.character_identity import CharacterDecisions
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.core.episode.script.script_structure import StructureDecisions
from easy_saga.core.project.episode_state import EpisodeScriptState, LineRange

_Corrections = tuple[list[TypeCorrection], CharacterDecisions, StructureDecisions]


class ScriptCorrections(QObject):
    """Change type, Reset to automatic type, the Characters view's choices, the structure menu (Cmd+Z undoes)."""

    corrections_applied = Signal()  # the state has new corrections: show them, save the episode

    def __init__(self, parent_widget: QWidget, state: EpisodeScriptState) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._state = state
        self.undo_stack = QUndoStack(self)

    def build_undo_actions(self) -> list[QAction]:
        """Undo / Redo actions of the corrections, with the standard shortcuts (in the parent widget)."""
        undo_action = self.undo_stack.createUndoAction(self)
        undo_action.setShortcut(QKeySequence.StandardKey.Undo)
        redo_action = self.undo_stack.createRedoAction(self)
        redo_action.setShortcut(QKeySequence.StandardKey.Redo)
        for undo_redo_action in (undo_action, redo_action):
            undo_redo_action.setShortcutContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
            self._parent_widget.addAction(undo_redo_action)
        return [undo_action, redo_action]

    def change_types(self, line_ranges: list[LineRange], element_type: ScriptElementType) -> None:
        """Give the user's type to the chosen ranges."""
        self._push(
            self._state.with_types_changed(line_ranges, element_type),
            self._state.character_decisions,
            self.tr("Change type"),
        )

    def reset_types(self, line_ranges: list[LineRange]) -> None:
        """Give back the automatic type to the chosen ranges."""
        self._push(
            self._state.with_types_reset(line_ranges),
            self._state.character_decisions,
            self.tr("Reset to automatic type"),
        )

    def change_character_decisions(self, character_decisions: CharacterDecisions) -> None:
        """A merge, split or group choice from the Characters view."""
        self._push(self._state.type_corrections, character_decisions, self.tr("Change characters"))

    def change_structure(self, structure_decisions: StructureDecisions) -> None:
        """A speech relation, indication target or cue span from the right-click menu."""
        self._push(
            self._state.type_corrections,
            self._state.character_decisions,
            self.tr("Change structure"),
            structure_decisions,
        )

    def _push(
        self,
        type_corrections: list[TypeCorrection],
        character_decisions: CharacterDecisions,
        command_text: str,
        structure_decisions: StructureDecisions | None = None,
    ) -> None:
        state = self._state
        corrections_before = (state.type_corrections, state.character_decisions, state.structure_decisions)
        corrections_after = (type_corrections, character_decisions, structure_decisions or state.structure_decisions)
        self.undo_stack.push(_CorrectionsCommand(self, corrections_before, corrections_after, command_text))

    def apply_corrections(self, corrections: _Corrections) -> None:
        """Used by the undo commands: the state takes these corrections."""
        self._state.set_corrections(*corrections)
        self.corrections_applied.emit()


class _CorrectionsCommand(QUndoCommand):
    """Undoable change of the user's corrections (before -> after)."""

    def __init__(
        self, corrections: ScriptCorrections, before: _Corrections, after: _Corrections, command_text: str
    ) -> None:
        super().__init__(command_text)
        self._corrections = corrections
        self._before = (list(before[0]), *before[1:])
        self._after = (list(after[0]), *after[1:])

    def redo(self) -> None:
        """Apply the corrections after the change."""
        self._corrections.apply_corrections(self._after)

    def undo(self) -> None:
        """Apply the corrections before the change."""
        self._corrections.apply_corrections(self._before)
