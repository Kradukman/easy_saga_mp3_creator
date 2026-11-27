"""Tools ▸ Sound analysis… (also the "Analysis settings…" button of the sound library): the sound models and their
download, how the tags are chosen, and the Reaper database the tags are written to.

Not modal: a download goes on while the user works. The Reaper part tells where the tags are: written and listed in
Reaper's Media Explorer ("Easy Saga sound library"), written but waiting for Reaper to be closed, or no Reaper found.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QDialog,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.application.sound_library.reaper_export import ReaperExportState
from easy_saga.ui.application.sound_library.sound_models_box import SoundModelsBox
from easy_saga.ui.application.sound_library.tag_settings_box import TagSettingsBox
from easy_saga.ui.application.sound_library.unknown_words_box import UnknownWordsBox
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.common.window_display import show_in_front

_MINIMUM_WIDTH = 560
_BUTTON_ROW_HEIGHT = 80  # the Close row and the margins
_LARGEST_SCREEN_SHARE = 0.9


class SoundAnalysisDialog(QDialog):
    reaper_export_requested = Signal()  # "Write Reaper database now"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._reaper_state: ReaperExportState | None = None
        self.models_box = SoundModelsBox()
        self.tag_settings_box = TagSettingsBox()
        self.unknown_words_box = UnknownWordsBox()
        self.unknown_words_box.words_added.connect(self.tag_settings_box.add_glossary_lines)
        self.reaper_box = QGroupBox()
        self.reaper_state_label = QLabel()
        self.reaper_state_label.setWordWrap(True)
        set_text_role(self.reaper_state_label, "muted")
        self.write_reaper_button = QPushButton()
        self.write_reaper_button.clicked.connect(self.reaper_export_requested)
        self.close_button = QPushButton()
        self.close_button.clicked.connect(self.close)
        self._build_layout()
        self.setMinimumWidth(_MINIMUM_WIDTH)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_dialog(self) -> None:
        self.models_box.show_state()
        if not self.isVisible():  # the height its boxes need, within the screen
            content_height = self.scroll_area.widget().sizeHint().height() + _BUTTON_ROW_HEIGHT
            screen_height = self.screen().availableGeometry().height() if self.screen() else content_height
            self.resize(self.sizeHint().width(), min(content_height, round(screen_height * _LARGEST_SCREEN_SHARE)))
        show_in_front(self)

    def show_reaper_state(self, reaper_state: ReaperExportState | None) -> None:
        """Where the tags are in Reaper after the last export (None: not written yet)."""
        self._reaper_state = reaper_state
        state_texts = {
            None: self.tr("The tags are written to Reaper after each analysis."),
            ReaperExportState.NOT_INSTALLED: self.tr("Reaper was not found on this computer."),
            ReaperExportState.READY: self.tr(
                "Written: in Reaper, Media Explorer ▸ Databases ▸ “Easy Saga sound library”. "
                "Search a tag in the Media Explorer's search field."
            ),
            ReaperExportState.CLOSE_REAPER: self.tr(
                "Written, but Reaper is open: close Reaper, then write again, to add the database to its Media "
                "Explorer (Reaper would forget it otherwise)."
            ),
        }
        self.reaper_state_label.setText(state_texts[reaper_state])

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Sound analysis"))
        self.reaper_box.setTitle(self.tr("Reaper"))
        self.write_reaper_button.setText(self.tr("Write Reaper database now"))
        self.close_button.setText(self.tr("Close"))
        self.show_reaper_state(self._reaper_state)

    def _build_layout(self) -> None:
        reaper_layout = QVBoxLayout(self.reaper_box)
        reaper_layout.addWidget(self.reaper_state_label)
        reaper_layout.addWidget(self.write_reaper_button)
        button_row = QHBoxLayout()
        button_row.addStretch()
        button_row.addWidget(self.close_button)
        boxes = QWidget()
        boxes_layout = QVBoxLayout(boxes)
        boxes_layout.setContentsMargins(0, 0, 0, 0)
        for box in (self.models_box, self.tag_settings_box, self.unknown_words_box, self.reaper_box):
            boxes_layout.addWidget(box)
        self.scroll_area = QScrollArea()  # taller than a small screen: it scrolls
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll_area.setWidget(boxes)
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.scroll_area, stretch=1)
        dialog_layout.addLayout(button_row)
