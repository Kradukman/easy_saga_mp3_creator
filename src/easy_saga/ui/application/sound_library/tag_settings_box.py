"""How the tags are chosen, in Tools ▸ Sound analysis…: the way both models' answers are combined (cascade, weighted,
union), CED's weight (weighted only), the most tags per sound, the user's own words for CLAP, and the user's glossary
(their file names' words in English, "couvercle = lid", one per line; saved a moment after typing stops).

A change is saved at once and announced (`tags_changed`, or `words_changed` once the words field is left), so the
library shows the new tags without a new analysis; new words need the sounds to be analysed again.
"""

from PySide6.QtCore import Qt, QTimer, Signal
from PySide6.QtWidgets import (
    QButtonGroup,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QRadioButton,
    QSlider,
    QSpinBox,
    QVBoxLayout,
)

from easy_saga.core.application.sound_library.sound_tag_fusion import FusionMode
from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.sound_analysis_settings import (
    get_fusion_settings,
    get_glossary_text,
    get_own_words,
    set_fusion_settings,
    set_glossary_text,
    set_own_words,
)
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.style_state import set_text_role

_PERCENT = 100
_LARGEST_TAG_COUNT = 20
_GLOSSARY_FIELD_HEIGHT = 90
_GLOSSARY_SAVE_DELAY_MS = 800


class TagSettingsBox(QGroupBox):
    """How the tags are chosen: the fusion of both models, CED's weight, the most tags, the user's words."""

    tags_changed = Signal()  # the mode, the weight or the number of tags changed: show the tags again
    words_changed = Signal()  # the user's words changed: the sounds are to be analysed again

    def __init__(self) -> None:
        super().__init__()
        fusion_settings = get_fusion_settings()
        self.mode_buttons = {
            mode: QRadioButton() for mode in (FusionMode.CASCADE, FusionMode.WEIGHTED, FusionMode.UNION)
        }
        self.mode_explanations = {mode: QLabel() for mode in self.mode_buttons}
        self._mode_group = QButtonGroup(self)
        for mode_button in self.mode_buttons.values():
            self._mode_group.addButton(mode_button)
        self.mode_buttons[fusion_settings.mode].setChecked(True)
        self.weight_slider = QSlider(Qt.Orientation.Horizontal)
        self.weight_slider.setRange(0, _PERCENT)
        self.weight_slider.setValue(round(fusion_settings.tagger_weight * _PERCENT))
        self.weight_value_label = QLabel()
        self.max_tags_spin_box = QSpinBox()
        self.max_tags_spin_box.setRange(1, _LARGEST_TAG_COUNT)
        self.max_tags_spin_box.setValue(fusion_settings.max_tags)
        self.own_words_field = QLineEdit(", ".join(get_own_words()))
        self.glossary_field = QPlainTextEdit(get_glossary_text())
        self.glossary_field.setMaximumHeight(_GLOSSARY_FIELD_HEIGHT)
        self.glossary_label = QLabel()
        self.glossary_hint_label = build_hint_label()
        self._glossary_save_timer = QTimer(self, singleShot=True, interval=_GLOSSARY_SAVE_DELAY_MS)
        self._glossary_save_timer.timeout.connect(self._save_glossary)
        self.own_words_hint_label = build_hint_label()
        self._build_layout()
        self._connect_signals()
        self._show_weight()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.setTitle(self.tr("Tags"))
        mode_texts = {
            FusionMode.CASCADE: (
                self.tr("Cascade (recommended)"),
                self.tr("CED proposes, CLAP confirms; your words are added when CLAP hears them."),
            ),
            FusionMode.WEIGHTED: (
                self.tr("Weighted"),
                self.tr("Both models score every word; their mix, weighted below, decides."),
            ),
            FusionMode.UNION: (self.tr("Union"), self.tr("What either model finds: more tags, more mistakes.")),
        }
        for mode, (mode_name, mode_explanation) in mode_texts.items():
            self.mode_buttons[mode].setText(mode_name)
            self.mode_explanations[mode].setText(mode_explanation)
        self.weight_row_label.setText(self.tr("CED's weight:"))
        self.max_tags_row_label.setText(self.tr("Tags per sound, at most:"))
        self.own_words_row_label.setText(self.tr("Your words:"))
        self.own_words_field.setPlaceholderText(self.tr("e.g. sword, creaky door, horse hooves"))
        self.glossary_label.setText(self.tr("Your glossary:"))
        self.glossary_field.setPlaceholderText(self.tr("e.g. couvercle = lid\ngrincement = creak"))
        self.glossary_hint_label.setText(
            self.tr(
                "The words of your file names, in English, one per line. Many French words are known already "
                "(pas, neige, porte, couloir…). A change: analyse the sounds again."
            )
        )
        self.own_words_hint_label.setText(
            self.tr("Separated by commas, in English (CLAP knows English). New words: analyse the sounds again.")
        )
        self._show_weight()

    def _build_layout(self) -> None:
        box_layout = QVBoxLayout(self)
        for mode, mode_button in self.mode_buttons.items():
            box_layout.addWidget(mode_button)
            set_text_role(self.mode_explanations[mode], "muted")
            self.mode_explanations[mode].setIndent(spacing.SPACING_XL)
            box_layout.addWidget(self.mode_explanations[mode])
        form_layout = QFormLayout()
        spacing.apply_form_spacing(form_layout)
        weight_row = QHBoxLayout()
        weight_row.addWidget(self.weight_slider, stretch=1)
        weight_row.addWidget(self.weight_value_label)
        self.weight_row_label = QLabel()
        self.max_tags_row_label = QLabel()
        self.own_words_row_label = QLabel()
        form_layout.addRow(self.weight_row_label, weight_row)
        form_layout.addRow(self.max_tags_row_label, self.max_tags_spin_box)
        form_layout.addRow(self.own_words_row_label, self.own_words_field)
        link_form_labels(form_layout)
        box_layout.addLayout(form_layout)
        box_layout.addWidget(self.own_words_hint_label)  # outside the form: a wrapped label there overlaps the rows
        box_layout.addWidget(self.glossary_label)
        box_layout.addWidget(self.glossary_field)
        box_layout.addWidget(self.glossary_hint_label)

    def _connect_signals(self) -> None:
        self._mode_group.buttonToggled.connect(self._on_mode_toggled)
        self.weight_slider.valueChanged.connect(self._on_tag_setting_changed)
        self.max_tags_spin_box.valueChanged.connect(self._on_tag_setting_changed)
        self.own_words_field.editingFinished.connect(self._on_own_words_edited)
        self.glossary_field.textChanged.connect(self._glossary_save_timer.start)

    def _on_mode_toggled(self, _mode_button: QRadioButton, is_checked: bool) -> None:
        if is_checked:  # the button left unchecked also toggles: one change, not two
            self._on_tag_setting_changed()

    def _on_tag_setting_changed(self) -> None:
        checked_mode = next(mode for mode, button in self.mode_buttons.items() if button.isChecked())
        set_fusion_settings(checked_mode, self.weight_slider.value() / _PERCENT, self.max_tags_spin_box.value())
        self._show_weight()
        self.tags_changed.emit()

    def _on_own_words_edited(self) -> None:
        if tuple(word.strip() for word in self.own_words_field.text().split(",") if word.strip()) == get_own_words():
            return
        set_own_words(self.own_words_field.text())
        self.words_changed.emit()

    def add_glossary_lines(self, word_pairs: list[tuple[str, str]]) -> None:
        """Append "word = english" lines to "Your glossary" (saved a moment later, as if typed)."""
        current_text = self.glossary_field.toPlainText().rstrip("\n")
        added_lines = [f"{word} = {english}" for word, english in word_pairs]
        self.glossary_field.setPlainText("\n".join(line for line in (current_text, *added_lines) if line))

    def _save_glossary(self) -> None:
        if self.glossary_field.toPlainText() != get_glossary_text():
            set_glossary_text(self.glossary_field.toPlainText())
            self.words_changed.emit()

    def _show_weight(self) -> None:
        self.weight_value_label.setText(self.tr("{0} %").format(self.weight_slider.value()))
        self.weight_slider.setEnabled(self.mode_buttons[FusionMode.WEIGHTED].isChecked())
