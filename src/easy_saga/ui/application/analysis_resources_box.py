"""The resources the rush analyses may use, in Tools > Rush analysis…: processor cores, and whether rushes are
analysed as soon as they are added. Saved for this computer (QSettings), not in the project."""

from PySide6.QtCore import Qt, Signal
from PySide6.QtWidgets import QCheckBox, QGroupBox, QHBoxLayout, QLabel, QSlider, QVBoxLayout

from easy_saga.ui.common.ai_models import (
    count_processor_cores,
    get_cpu_thread_count,
    is_automatic_analysis_enabled,
    set_automatic_analysis_enabled,
    set_cpu_thread_count,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.style_state import set_text_role


class AnalysisResourcesBox(QGroupBox):
    """A cores slider (fewer: the computer stays usable; more: the analysis ends sooner) and the automatic switch."""

    automatic_analysis_toggled = Signal(bool)

    def __init__(self) -> None:
        super().__init__()
        self.cores_label = QLabel()
        self.cores_slider = QSlider(Qt.Orientation.Horizontal)
        self.cores_slider.setRange(1, count_processor_cores())
        self.cores_slider.setValue(get_cpu_thread_count())
        self.cores_slider.valueChanged.connect(self._on_cores_changed)
        self.cores_hint_label = QLabel()
        self.cores_hint_label.setWordWrap(True)
        set_text_role(self.cores_hint_label, "muted")
        self.automatic_checkbox = QCheckBox()
        self.automatic_checkbox.setChecked(is_automatic_analysis_enabled())
        self.automatic_checkbox.toggled.connect(self._on_automatic_toggled)
        cores_row = QHBoxLayout()
        cores_row.addWidget(self.cores_label)
        cores_row.addWidget(self.cores_slider, stretch=1)
        box_layout = QVBoxLayout(self)
        box_layout.setSpacing(spacing.SPACING_S)
        box_layout.addLayout(cores_row)
        box_layout.addWidget(self.cores_hint_label)
        box_layout.addWidget(self.automatic_checkbox)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.setTitle(self.tr("Resources of this computer"))
        self.cores_label.setText(
            self.tr("Processor cores to use: {0} of {1}").format(self.cores_slider.value(), count_processor_cores())
        )
        self.cores_hint_label.setText(
            self.tr("Fewer cores keep the computer usable while a rush is analysed; more cores finish sooner.")
        )
        self.automatic_checkbox.setText(self.tr("Analyse rushes automatically when they are added"))
        self.automatic_checkbox.setToolTip(self.tr("Off: a rush is analysed only when you click its Transcribe button"))

    def _on_cores_changed(self, core_count: int) -> None:
        set_cpu_thread_count(core_count)
        self.retranslate()

    def _on_automatic_toggled(self, is_enabled: bool) -> None:
        set_automatic_analysis_enabled(is_enabled)
        self.automatic_analysis_toggled.emit(is_enabled)
