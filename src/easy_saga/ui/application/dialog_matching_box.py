"""How the rushes' clips are linked to the script's dialogs, in Tools > Rush analysis…: the longest pause between two
partial takes joined into one, and how alike the letters of a clip said otherwise must be to make a good take.
Saved for this computer (QSettings), not in the project; a change links the open episodes' rushes again."""

from dataclasses import replace

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QDoubleSpinBox, QFormLayout, QGroupBox, QLabel, QVBoxLayout

from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.ai_models import get_matching_settings, set_matching_settings
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing

_PAUSE_RANGE_SECONDS = (1.5, 60.0)
_SAID_ALIKE_RANGE_PERCENT = (75, 100)


class DialogMatchingBox(QGroupBox):
    """Two spin boxes: the pause between partial takes (seconds) and the sound-alike threshold (percent)."""

    matching_settings_changed = Signal()  # saved: the rushes are to be linked again

    def __init__(self) -> None:
        super().__init__()
        matching_settings = get_matching_settings()
        self.pause_label = QLabel()
        self.pause_spin_box = QDoubleSpinBox()
        self.pause_spin_box.setRange(*_PAUSE_RANGE_SECONDS)
        self.pause_spin_box.setSingleStep(0.5)
        self.pause_spin_box.setDecimals(1)
        self.pause_spin_box.setValue(matching_settings.partial_take_largest_pause_seconds)
        self.said_alike_label = QLabel()
        self.said_alike_spin_box = QDoubleSpinBox()
        self.said_alike_spin_box.setRange(*_SAID_ALIKE_RANGE_PERCENT)
        self.said_alike_spin_box.setDecimals(0)
        self.said_alike_spin_box.setValue(round(matching_settings.said_alike_letter_similarity * 100))
        self.hint_label = build_hint_label()
        for spin_box in (self.pause_spin_box, self.said_alike_spin_box):
            spin_box.setKeyboardTracking(False)  # a typed value counts once finished, not at each key
        self.pause_spin_box.valueChanged.connect(self._on_pause_edited)
        self.said_alike_spin_box.valueChanged.connect(self._on_said_alike_edited)
        self._build_layout()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.setTitle(self.tr("Dialog matching"))
        self.pause_label.setText(self.tr("Longest pause between two parts of a take:"))
        self.pause_spin_box.setSuffix(self.tr(" s"))
        self.pause_spin_box.setToolTip(
            self.tr(
                "Two clips of the same voice that are each only part of a dialog are joined into one take when, "
                "together, they are the dialog and the pause between them is at most this long."
            )
        )
        self.said_alike_label.setText(self.tr("Letters alike for a take said otherwise:"))
        self.said_alike_spin_box.setSuffix(self.tr(" %"))
        self.said_alike_spin_box.setToolTip(
            self.tr(
                "A clip whose letters are this much like its dialog's is a good take, even if the speech to text "
                "wrote other words (“hyperspace” for “hyper espace”). Lower: more takes found; "
                "too low, short different words (“ouais” / “oui”, 86 %) are taken for each other."
            )
        )
        self.hint_label.setText(self.tr("A change links the clips of the open episodes' rushes again."))

    def _build_layout(self) -> None:
        form_layout = QFormLayout()
        form_layout.addRow(self.pause_label, self.pause_spin_box)
        form_layout.addRow(self.said_alike_label, self.said_alike_spin_box)
        link_form_labels(form_layout)
        box_layout = QVBoxLayout(self)
        box_layout.setSpacing(spacing.SPACING_S)
        box_layout.addLayout(form_layout)
        box_layout.addWidget(self.hint_label)

    def _on_pause_edited(self) -> None:
        self._save(partial_take_largest_pause_seconds=self.pause_spin_box.value())

    def _on_said_alike_edited(self) -> None:
        self._save(said_alike_letter_similarity=self.said_alike_spin_box.value() / 100)

    def _save(self, **changed_values: float) -> None:
        """Saved and announced only when the setting really changed."""
        matching_settings = get_matching_settings()
        new_settings = replace(matching_settings, **changed_values)
        if new_settings == matching_settings:
            return
        set_matching_settings(new_settings)
        self.matching_settings_changed.emit()
