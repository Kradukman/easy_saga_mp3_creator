"""File ▸ Export…: what to export (the whole script, some scenes, a character's lines) and in which format.

A character's export holds their speeches with the scene headings, the same with the line said
just before each speech, or only their dialog. The format: a PDF laid out and formatted like the editor (to read
or send), or a file to edit elsewhere (Fountain, Word, LibreOffice, RTF, Final Draft, text,
Markdown); the list opens
on the format of the imported file when it can be written.
"""

from dataclasses import dataclass, field

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QButtonGroup,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QGroupBox,
    QHBoxLayout,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QRadioButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.theme import style_state
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.editing.script_export import CharacterExportMode

WHOLE_SCRIPT, SCENES, CHARACTER = "whole_script", "scenes", "character"
# The export formats: their key is the file extension (without the dot).
PDF_FORMAT, FOUNTAIN_FORMAT, DOCX_FORMAT, ODT_FORMAT, RTF_FORMAT, FDX_FORMAT, TEXT_FORMAT, MARKDOWN_FORMAT = (
    "pdf", "fountain", "docx", "odt", "rtf", "fdx", "txt", "md",
)  # fmt: skip
EXPORT_FORMATS = (
    PDF_FORMAT, FOUNTAIN_FORMAT, DOCX_FORMAT, ODT_FORMAT, RTF_FORMAT, FDX_FORMAT, TEXT_FORMAT, MARKDOWN_FORMAT,
)  # fmt: skip


@dataclass(frozen=True)
class ExportChoice:
    """What the user chose to export."""

    kind: str  # WHOLE_SCRIPT, SCENES or CHARACTER
    file_format: str  # one of EXPORT_FORMATS
    scene_numbers: list[int] = field(default_factory=list)
    character_name: str = ""
    character_mode: CharacterExportMode = CharacterExportMode.SPEECHES_WITH_SCENES


class ScriptExportDialog(QDialog):
    """The choices of an export; `get_choice()` after `exec()`."""

    def __init__(
        self,
        scene_titles: list[str],
        character_names: tuple[str, ...],
        parent: QWidget | None = None,
        default_format: str = FOUNTAIN_FORMAT,
    ) -> None:
        """`default_format`: the format the list opens on (the imported file's, when it can be written)."""
        super().__init__(parent)
        self.whole_script_radio, self.scenes_radio, self.character_radio = (
            QRadioButton(),
            QRadioButton(),
            QRadioButton(),
        )
        self.whole_script_radio.setChecked(True)
        self.scene_list = QListWidget()
        for scene_title in scene_titles:
            scene_item = QListWidgetItem(scene_title)
            scene_item.setFlags(scene_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            scene_item.setCheckState(Qt.CheckState.Unchecked)
            self.scene_list.addItem(scene_item)
        self.scene_list.itemChanged.connect(lambda _item: self.scenes_radio.setChecked(True))
        self.all_scenes_button, self.no_scene_button = QPushButton(), QPushButton()
        self.all_scenes_button.clicked.connect(lambda: self._check_all_scenes(True))
        self.no_scene_button.clicked.connect(lambda: self._check_all_scenes(False))
        self.character_combo = QComboBox()
        self.character_combo.addItems(list(character_names))
        self.character_combo.activated.connect(lambda _index: self.character_radio.setChecked(True))
        self.mode_radios = {mode: QRadioButton() for mode in CharacterExportMode}
        self.mode_radios[CharacterExportMode.SPEECHES_WITH_SCENES].setChecked(True)
        self.format_combo = QComboBox()
        for export_format in EXPORT_FORMATS:
            self.format_combo.addItem("", export_format)
        self.format_combo.setCurrentIndex(max(self.format_combo.findData(default_format), 0))
        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        self._build_layout(has_scenes=bool(scene_titles), has_characters=bool(character_names))
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def preselect_scenes(self, scene_numbers: list[int]) -> None:
        """Open on these scenes (a right-click on scenes)."""
        for scene_number in scene_numbers:
            if 0 <= scene_number < self.scene_list.count():
                self.scene_list.item(scene_number).setCheckState(Qt.CheckState.Checked)
        self.scenes_radio.setChecked(True)

    def preselect_character(self, character_name: str) -> None:
        """Open on this character's lines (a right-click on a character)."""
        character_index = self.character_combo.findText(character_name)
        if character_index >= 0:
            self.character_combo.setCurrentIndex(character_index)
            self.character_radio.setChecked(True)

    def get_choice(self) -> ExportChoice:
        """What the user chose to export, and in which format."""
        file_format = self.format_combo.currentData()
        if self.scenes_radio.isChecked():
            checked_numbers = [
                row
                for row in range(self.scene_list.count())
                if self.scene_list.item(row).checkState() == Qt.CheckState.Checked
            ]
            return ExportChoice(SCENES, file_format, scene_numbers=checked_numbers)
        if self.character_radio.isChecked():
            chosen_mode = next(mode for mode, mode_radio in self.mode_radios.items() if mode_radio.isChecked())
            return ExportChoice(
                CHARACTER, file_format, character_name=self.character_combo.currentText(), character_mode=chosen_mode
            )
        return ExportChoice(WHOLE_SCRIPT, file_format)

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.setWindowTitle(self.tr("Export"))
        self.what_group.setTitle(self.tr("What"))
        self.format_group.setTitle(self.tr("Format"))
        self.whole_script_radio.setText(self.tr("The whole script"))
        self.scenes_radio.setText(self.tr("Some scenes"))
        self.character_radio.setText(self.tr("The lines of a character"))
        self.all_scenes_button.setText(self.tr("All"))
        self.no_scene_button.setText(self.tr("None"))
        self.mode_radios[CharacterExportMode.SPEECHES_WITH_SCENES].setText(
            self.tr("Their speeches, with the scene headings")
        )
        self.mode_radios[CharacterExportMode.WITH_LINE_BEFORE].setText(
            self.tr("Their speeches, with the line said just before each one")
        )
        self.mode_radios[CharacterExportMode.DIALOG_ONLY].setText(self.tr("Only their dialog"))
        format_texts = {
            PDF_FORMAT: self.tr("PDF, laid out and formatted like the editor"),
            FOUNTAIN_FORMAT: self.tr("Fountain (to edit in another script app)"),
            DOCX_FORMAT: self.tr("Word (.docx)"),
            ODT_FORMAT: self.tr("LibreOffice (.odt)"),
            RTF_FORMAT: self.tr("Rich Text (.rtf)"),
            FDX_FORMAT: self.tr("Final Draft (.fdx)"),
            TEXT_FORMAT: self.tr("Text (.txt)"),
            MARKDOWN_FORMAT: self.tr("Markdown (.md)"),
        }
        for format_index in range(self.format_combo.count()):
            self.format_combo.setItemText(format_index, format_texts[self.format_combo.itemData(format_index)])

    def _build_layout(self, has_scenes: bool, has_characters: bool) -> None:
        self.what_group, self.format_group = QGroupBox(), QGroupBox()
        what_layout = QVBoxLayout(self.what_group)
        what_layout.addWidget(self.whole_script_radio)
        what_layout.addWidget(self.scenes_radio)
        scene_buttons_layout = QHBoxLayout()
        scene_buttons_layout.addWidget(self.all_scenes_button)
        scene_buttons_layout.addWidget(self.no_scene_button)
        scene_buttons_layout.addStretch()
        what_layout.addWidget(self.scene_list)
        what_layout.addLayout(scene_buttons_layout)
        what_layout.addWidget(self.character_radio)
        what_layout.addWidget(self.character_combo)
        for mode_radio in self.mode_radios.values():
            what_layout.addWidget(mode_radio)
        self._group_radios([self.whole_script_radio, self.scenes_radio, self.character_radio])
        self._group_radios(list(self.mode_radios.values()))
        for scene_widget in (self.scenes_radio, self.scene_list, self.all_scenes_button, self.no_scene_button):
            scene_widget.setEnabled(has_scenes)
        for character_widget in (self.character_radio, self.character_combo, *self.mode_radios.values()):
            character_widget.setEnabled(has_characters)
        format_layout = QVBoxLayout(self.format_group)
        format_layout.addWidget(self.format_combo)
        what_layout.setSpacing(spacing.SPACING_S)
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        style_state.set_primary_buttons(self.button_box)
        dialog_layout.addWidget(self.what_group, stretch=1)
        dialog_layout.addWidget(self.format_group)
        dialog_layout.addWidget(self.button_box)
        self.resize(520, 620)

    def _group_radios(self, radios: list[QRadioButton]) -> None:
        """Radios of one choice exclude each other (each choice has its own group)."""
        radio_group = QButtonGroup(self)
        for radio in radios:
            radio_group.addButton(radio)

    def _check_all_scenes(self, is_checked: bool) -> None:
        check_state = Qt.CheckState.Checked if is_checked else Qt.CheckState.Unchecked
        for row in range(self.scene_list.count()):
            self.scene_list.item(row).setCheckState(check_state)
        self.scenes_radio.setChecked(True)
