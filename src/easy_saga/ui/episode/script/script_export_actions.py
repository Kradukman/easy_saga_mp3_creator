"""Export the script of an episode: the export dialog (whole script, scenes, a character's lines), Fountain or PDF.

`ScriptExportActions` asks where to write, writes the file and remembers the episode's Fountain export
(`export_path`, saved in the project). It reads the script through `ExportedScript` (the Script tab).
"""

from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from easy_saga.core.episode.script.editing.fountain_writer import save_fountain_file
from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.editing.script_export import (
    list_scene_titles, select_character_elements, select_scene_elements
)
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.episode.script.editor.pdf_export import save_pdf_file
from easy_saga.ui.episode.script.script_export_dialog import (
    CHARACTER,
    FOUNTAIN_FORMAT,
    SCENES,
    WHOLE_SCRIPT,
    ExportChoice,
    ScriptExportDialog,
)

LAST_SCRIPT_FOLDER_SETTING = "script/last_folder"  # where scripts were last opened or exported
FOUNTAIN_EXTENSION = ".fountain"
_PDF_EXTENSION = ".pdf"


class ExportedScript(Protocol):
    """What the export reads from the Script tab."""

    def flush_pending_edits(self) -> None: ...
    def has_analysis(self) -> bool: ...
    def get_title(self) -> str: ...
    def get_character_names(self) -> tuple[str, ...]: ...
    def list_current_elements(self) -> list[ScriptElement]: ...
    def list_speakers_of_element(self, element_index: int) -> list[str]: ...
    def get_pdf_look(self) -> tuple[ScriptPageLayout, QFont, dict[str, TextFormat], dict[str, TextFormat]]: ...


class ScriptExportActions(QObject):
    """File ▸ Export… and the "Export…" right-clicks of the scenes and characters."""

    export_path_changed = Signal()  # the episode's Fountain export moved (saved in the project)

    def __init__(self, parent_widget: QWidget, exported_script: ExportedScript) -> None:
        super().__init__(parent_widget)
        self._parent_widget = parent_widget
        self._exported_script = exported_script
        self.export_path = ""

    def open_export_dialog(self, scene_numbers: list[int] | None = None, character_name: str = "") -> bool:
        """The whole script, some scenes or a character's lines, as Fountain or PDF (True if written)."""
        self._exported_script.flush_pending_edits()
        if not self._exported_script.has_analysis():
            return False
        script_elements = self._exported_script.list_current_elements()
        export_dialog = ScriptExportDialog(
            list_scene_titles(script_elements), self._exported_script.get_character_names(), self._parent_widget
        )
        if scene_numbers:
            export_dialog.preselect_scenes(scene_numbers)
        if character_name:
            export_dialog.preselect_character(character_name)
        if not export_dialog.exec():
            return False
        return self._export(export_dialog.get_choice(), script_elements)

    def export_scenes(self, scene_numbers: list[int]) -> None:
        self.open_export_dialog(scene_numbers=scene_numbers)

    def export_character(self, character_name: str) -> None:
        self.open_export_dialog(character_name=character_name)

    def export_fountain(self) -> bool:
        """The whole script as a .fountain file (the imported file is never overwritten)."""
        self._exported_script.flush_pending_edits()
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self._parent_widget, self.tr("Export script"), str(self._get_default_export_path()),
            self.tr("Fountain scripts (*.fountain)"),
        )
        if not chosen_path:
            return False
        script_path = Path(chosen_path)
        if script_path.suffix.lower() != FOUNTAIN_EXTENSION:
            script_path = script_path.with_suffix(FOUNTAIN_EXTENSION)
        if not self._write_file(script_path, self._exported_script.list_current_elements(), FOUNTAIN_FORMAT):
            return False
        self.export_path = str(script_path)
        self.export_path_changed.emit()
        return True

    def _export(self, export_choice: ExportChoice, script_elements: list[ScriptElement]) -> bool:
        if export_choice.kind == WHOLE_SCRIPT and export_choice.file_format == FOUNTAIN_FORMAT:
            return self.export_fountain()  # remembered as the episode's export
        if export_choice.kind == SCENES:
            script_elements = select_scene_elements(script_elements, export_choice.scene_numbers)
        elif export_choice.kind == CHARACTER:
            speakers_by_element = [
                tuple(self._exported_script.list_speakers_of_element(element_index))
                for element_index in range(len(script_elements))
            ]
            script_elements = select_character_elements(
                script_elements, speakers_by_element, export_choice.character_name, export_choice.character_mode
            )
        export_path = self._ask_export_path(export_choice)
        return export_path is not None and self._write_file(export_path, script_elements, export_choice.file_format)

    def _write_file(self, export_path: Path, script_elements: list[ScriptElement], file_format: str) -> bool:
        """Fountain, or a PDF laid out and formatted like the editor; tell the user if it fails."""
        try:
            if file_format == FOUNTAIN_FORMAT:
                save_fountain_file(export_path, script_elements)
            else:
                save_pdf_file(export_path, script_elements, *self._exported_script.get_pdf_look())
        except OSError as error:
            QMessageBox.warning(
                self._parent_widget, self.tr("Cannot export script"),
                self.tr("{0} could not be written:\n{1}").format(export_path.name, error),
            )
            return False
        QSettings().setValue(LAST_SCRIPT_FOLDER_SETTING, str(export_path.parent))
        return True

    def _ask_export_path(self, export_choice: ExportChoice) -> Path | None:
        """The file to write; the proposed name says what is in it ("Episode 1 - Joe.pdf")."""
        extension = FOUNTAIN_EXTENSION if export_choice.file_format == FOUNTAIN_FORMAT else _PDF_EXTENSION
        name_parts = [self._exported_script.get_title() or self.tr("Untitled")]
        if export_choice.kind == CHARACTER:
            name_parts.append(export_choice.character_name)
        elif export_choice.kind == SCENES:
            name_parts.append(self.tr("scenes"))
        last_folder = Path(QSettings().value(LAST_SCRIPT_FOLDER_SETTING, str(Path.home())))
        file_filter = self.tr("Fountain scripts (*.fountain)") if extension == FOUNTAIN_EXTENSION else self.tr("PDF files (*.pdf)")
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self._parent_widget, self.tr("Export"), str(last_folder / (" - ".join(name_parts) + extension)), file_filter
        )
        if not chosen_path:
            return None
        export_path = Path(chosen_path)
        return export_path if export_path.suffix.lower() == extension else export_path.with_suffix(extension)

    def _get_default_export_path(self) -> Path:
        """Proposed file: the last export, else the episode title as .fountain in the last folder."""
        if self.export_path:
            return Path(self.export_path)
        last_folder = Path(QSettings().value(LAST_SCRIPT_FOLDER_SETTING, str(Path.home())))
        return last_folder / ((self._exported_script.get_title() or self.tr("Untitled")) + FOUNTAIN_EXTENSION)
