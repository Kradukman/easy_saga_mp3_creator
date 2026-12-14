"""Whether the SRT groups its quick lines, and how: a check box and its two thresholds.

Shown in Finish ▸ SRT Analysis and in Settings ▸ Finish (one value, shown in both: `finish_settings.py`), like
`montage_places_choices.py`: each change is saved at once; each place shows the saved choices again when shown.
"""

from PySide6.QtCore import QSignalBlocker, Signal
from PySide6.QtWidgets import QCheckBox, QDoubleSpinBox, QFormLayout, QLabel, QSpinBox, QWidget

from easy_saga.core.common.configuration.sections import TimingRules, get_field_limits
from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.finish_settings import (
    read_group_largest_lines,
    read_group_largest_seconds,
    read_is_grouping_quick_lines,
    save_group_largest_lines,
    save_group_largest_seconds,
    save_is_grouping_quick_lines,
)
from easy_saga.ui.common.retranslation import follow_changes

_SECONDS_STEP = 0.5


class SubtitleGroupingChoices(QWidget):
    """Group quick lines, at most N lines, within N seconds."""

    choices_changed = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.group_check_box = QCheckBox()
        self.group_check_box.toggled.connect(self._on_group_toggled)
        self.lines_spin_box = QSpinBox()
        self.lines_spin_box.setRange(*(int(limit) for limit in get_field_limits(TimingRules, "group_largest_lines")))
        self.lines_spin_box.valueChanged.connect(self._on_lines_changed)
        self.seconds_spin_box = QDoubleSpinBox()
        self.seconds_spin_box.setRange(*get_field_limits(TimingRules, "group_largest_seconds"))
        self.seconds_spin_box.setSingleStep(_SECONDS_STEP)
        self.seconds_spin_box.setDecimals(1)
        self.seconds_spin_box.valueChanged.connect(self._on_seconds_changed)
        self.lines_label, self.seconds_label = QLabel(), QLabel()
        form = QFormLayout(self)
        form.setContentsMargins(0, 0, 0, 0)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.FieldsStayAtSizeHint)  # small numbers: small fields
        form.addRow(self.group_check_box)
        form.addRow(self.lines_label, self.lines_spin_box)
        form.addRow(self.seconds_label, self.seconds_spin_box)
        link_form_labels(form)
        self.show_saved_choices()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_saved_choices(self) -> None:
        """The choices as saved (they may have changed in the other place)."""
        for control, value in (
            (self.group_check_box, read_is_grouping_quick_lines()),
            (self.lines_spin_box, read_group_largest_lines()),
            (self.seconds_spin_box, read_group_largest_seconds()),
        ):
            with QSignalBlocker(control):
                if isinstance(control, QCheckBox):
                    control.setChecked(value)
                else:
                    control.setValue(value)
        self._enable_thresholds()

    def retranslate(self) -> None:
        self.group_check_box.setText(self.tr("Group quick lines"))
        self.group_check_box.setToolTip(
            self.tr("Lines too quick to be read alone are shown together, one per line with a dash")
        )
        self.lines_label.setText(self.tr("At most, lines per subtitle:"))
        self.seconds_label.setText(self.tr("Within, seconds after the first line:"))

    def _enable_thresholds(self) -> None:
        for spin_box in (self.lines_spin_box, self.seconds_spin_box):
            spin_box.setEnabled(self.group_check_box.isChecked())

    def _on_group_toggled(self, is_checked: bool) -> None:
        save_is_grouping_quick_lines(is_checked)
        self._enable_thresholds()
        self.choices_changed.emit()

    def _on_lines_changed(self, line_count: int) -> None:
        save_group_largest_lines(line_count)
        self.choices_changed.emit()

    def _on_seconds_changed(self, seconds: float) -> None:
        save_group_largest_seconds(seconds)
        self.choices_changed.emit()
