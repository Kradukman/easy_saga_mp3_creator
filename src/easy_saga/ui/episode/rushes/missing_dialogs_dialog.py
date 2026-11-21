"""The dialogs of a character still to record: none of the episode's rushes has a take of them.

Not modal: the user can keep it open while working. A double-click on a dialog shows it in Script ▸ Script.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QTableWidget, QVBoxLayout, QWidget

from easy_saga.core.episode.rushes.character_completeness import CharacterCompleteness
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_dialog_margins
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.dialogs_table import SPEAKER_COLUMN, fill_dialogs_table


class MissingDialogsDialog(QDialog):
    """One character's missing dialogs (scene, text), in script order."""

    script_line_requested = Signal(int)  # a dialog double-clicked: show this analysis line in the script

    def __init__(self, completeness: CharacterCompleteness, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.completeness = completeness
        self.summary_label = QLabel()
        self.summary_label.setWordWrap(True)
        set_text_role(self.summary_label, "muted")
        self.dialogs_table = QTableWidget()
        fill_dialogs_table(self.dialogs_table, completeness.missing)
        self.dialogs_table.setColumnHidden(SPEAKER_COLUMN, True)  # always the same character
        self.dialogs_table.setVisible(bool(completeness.missing))
        self.dialogs_table.cellDoubleClicked.connect(
            lambda row, _column: self.script_line_requested.emit(completeness.missing[row].line_index)
        )
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        button_box.rejected.connect(self.close)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.summary_label)
        dialog_layout.addWidget(self.dialogs_table)
        dialog_layout.addWidget(button_box)
        self.resize(720, 420)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        completeness = self.completeness
        self.setWindowTitle(
            self.tr("{0}: {1} of {2} dialogs recorded ({3} %)").format(
                completeness.speaker, completeness.recorded_count, completeness.total, completeness.percent
            )
        )
        if completeness.missing:
            summary_text = self.tr(
                "Dialogs of {0} without a take in any rush of the episode. Double-click one to see it in the script."
            )
            self.summary_label.setText(summary_text.format(completeness.speaker))
        else:
            self.summary_label.setText(self.tr("Every dialog of {0} has a take.").format(completeness.speaker))
        self.dialogs_table.setHorizontalHeaderLabels([self.tr("Character"), self.tr("Scene"), self.tr("Dialog")])
