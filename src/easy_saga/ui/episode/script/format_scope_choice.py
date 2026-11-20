"""The "Apply to" list next to the formatting toolbar: where a format chosen for the selection goes.

It follows the cursor, like the type list follows the line: on a cue, "This line only", "All lines of TYFUS",
"All lines of JEREFA VO" (a setup) or "All Character lines"; on a whole line of another type, "This line only" or
"All Dialog lines"; elsewhere "Selected text only" (disabled). The user's choice is kept while they move
around, so formatting never asks a question.
Which targets exist, and what each one does, is decided by `ScriptFormatting`.
"""

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QComboBox

from easy_saga.ui.common.retranslation import follow_changes


class FormatScopeChoice(QComboBox):
    """The targets possible for the selection, the effective one selected."""

    target_chosen = Signal(str)  # the key of the target the user picked (THIS_LINE, ALL_CHARACTER_LINES…)

    def __init__(self) -> None:
        super().__init__()
        self.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToContents)
        self.activated.connect(self._on_activated)
        self.set_targets([], "")
        follow_changes(self, on_language_change=self.retranslate)

    def set_targets(self, targets: list[tuple[str, str]], effective_key: str) -> None:
        """Show these (key, text) targets with `effective_key` selected; none: only the selected letters."""
        with QSignalBlocker(self):
            self.clear()
            for target_key, target_text in targets:
                self.addItem(target_text, target_key)
            if not targets:
                self.addItem(self.tr("Selected text only"), "")
            self.setCurrentIndex(max(self.findData(effective_key), 0))
        self.setEnabled(bool(targets))

    def retranslate(self) -> None:
        self.setToolTip(self.tr("Where the formatting goes: this line only, or every line of a character or type"))
        if self.currentData() == "":
            self.setItemText(0, self.tr("Selected text only"))

    def _on_activated(self, item_index: int) -> None:
        self.target_chosen.emit(self.itemData(item_index))
