"""Export the script of an episode: the export dialog (whole script, scenes, a character's lines), in a format.

Formats: PDF (like the editor), Fountain, Word, LibreOffice, RTF, Final Draft, text, Markdown; the dialog and the save
dialog open on the format of the imported file when it can be written ("export as the same format as the input").
`ScriptExportActions` asks where to write, writes the file and remembers the episode's Fountain export
(`export_path`, saved in the project). It reads the script through `ExportedScript` (the Script tab).
"""

from pathlib import Path
from typing import Protocol

from PySide6.QtCore import QObject, QSettings, Signal
from PySide6.QtGui import QFont
from PySide6.QtWidgets import QFileDialog, QMessageBox, QWidget

from easy_saga.core.common.file_writing import make_safe_file_stem, with_extension
from easy_saga.core.episode.script.editing.docx_writer import save_docx_file
from easy_saga.core.episode.script.editing.fdx_writer import save_fdx_file
from easy_saga.core.episode.script.editing.fountain_writer import save_fountain_file
from easy_saga.core.episode.script.editing.odt_writer import save_odt_file
from easy_saga.core.episode.script.editing.rtf_writer import save_rtf_file
from easy_saga.core.episode.script.editing.plain_text_writer import save_markdown_file, save_plain_text_file
from easy_saga.core.episode.script.editing.page_layouts import ScriptPageLayout
from easy_saga.core.episode.script.editing.script_elements import ScriptElement
from easy_saga.core.episode.script.editing.script_export import (
    list_scene_titles,
    select_character_elements,
    select_scene_elements,
)
from easy_saga.core.episode.script.text_format import TextFormat
from easy_saga.ui.episode.script.editor.pdf_export import save_pdf_file
from easy_saga.ui.episode.script.script_export_dialog import (
    CHARACTER,
    DOCX_FORMAT,
    EXPORT_FORMATS,
    FDX_FORMAT,
    FOUNTAIN_FORMAT,
    MARKDOWN_FORMAT,
    ODT_FORMAT,
    PDF_FORMAT,
    RTF_FORMAT,
    SCENES,
    TEXT_FORMAT,
    WHOLE_SCRIPT,
    ExportChoice,
    ScriptExportDialog,
)

LAST_SCRIPT_FOLDER_SETTING = "script/last_folder"  # where scripts were last opened or exported
FOUNTAIN_EXTENSION = ".fountain"
# The writers of the formats laid out from the elements alone (the PDF also needs the editor's look).
_WRITERS_BY_FORMAT = {
    FOUNTAIN_FORMAT: save_fountain_file,
    DOCX_FORMAT: save_docx_file,
    ODT_FORMAT: save_odt_file,
    RTF_FORMAT: save_rtf_file,
    FDX_FORMAT: save_fdx_file,
    TEXT_FORMAT: save_plain_text_file,
    MARKDOWN_FORMAT: save_markdown_file,
}


class ExportedScript(Protocol):
    """What the export reads from the Script tab."""

    def flush_pending_edits(self) -> None:
        """Analyse the edits not analysed yet."""

    def get_title(self) -> str:
        """The episode's title."""

    def get_source_format(self) -> str:
        """The imported file's extension ("" for a script typed in the app)."""

    def get_character_names(self) -> tuple[str, ...]:
        """The script's character names."""

    def list_current_elements(self) -> list[ScriptElement]:
        """The script's elements as they are now."""

    def list_speakers_of_element(self, element_index: int) -> list[str]:
        """The speakers of an element."""

    def get_pdf_look(self) -> tuple[ScriptPageLayout, QFont, dict[str, TextFormat], dict[str, TextFormat]]:
        """The page layout, font and formats of the PDF."""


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
        script_elements = self._exported_script.list_current_elements()
        export_dialog = ScriptExportDialog(
            list_scene_titles(script_elements),
            self._exported_script.get_character_names(),
            self._parent_widget,
            self._get_default_format(),
        )
        if scene_numbers:
            export_dialog.preselect_scenes(scene_numbers)
        if character_name:
            export_dialog.preselect_character(character_name)
        if not export_dialog.exec():
            return False
        return self._export(export_dialog.get_choice(), script_elements)

    def export_scenes(self, scene_numbers: list[int]) -> bool:
        """Right-click ▸ Export these scenes…: nothing left to choose but the file, so no export popup; the save
        dialog's file type gives the format (the imported file's first)."""
        self._exported_script.flush_pending_edits()
        scenes_choice = ExportChoice(SCENES, self._get_default_format(), scene_numbers=scene_numbers)
        return self._export(scenes_choice, self._exported_script.list_current_elements(), is_format_asked=True)

    def export_character(self, character_name: str) -> None:
        """Open the export dialog on a character's lines."""
        self.open_export_dialog(character_name=character_name)

    def export_fountain(self) -> bool:
        """The whole script as a .fountain file (the imported file is never overwritten)."""
        self._exported_script.flush_pending_edits()
        chosen_path, _selected_filter = QFileDialog.getSaveFileName(
            self._parent_widget,
            self.tr("Export script"),
            str(self._get_default_export_path()),
            self.tr("Fountain scripts (*.fountain)"),
        )
        if not chosen_path:
            return False
        script_path = with_extension(Path(chosen_path), FOUNTAIN_EXTENSION)
        if not self._write_file(script_path, FOUNTAIN_FORMAT, self._exported_script.list_current_elements()):
            return False
        self.export_path = str(script_path)
        self.export_path_changed.emit()
        return True

    def _export(
        self, export_choice: ExportChoice, script_elements: list[ScriptElement], is_format_asked: bool = False
    ) -> bool:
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
        export_target = self._ask_export_path(export_choice, is_format_asked)
        return export_target is not None and self._write_file(*export_target, script_elements)

    def _write_file(self, export_path: Path, file_format: str, script_elements: list[ScriptElement]) -> bool:
        """The file in its format (a PDF laid out and formatted like the editor); tell the user if it fails."""
        try:
            if file_format == PDF_FORMAT:
                save_pdf_file(export_path, script_elements, *self._exported_script.get_pdf_look())
            else:
                _WRITERS_BY_FORMAT[file_format](export_path, script_elements)
        except OSError as error:
            QMessageBox.warning(
                self._parent_widget,
                self.tr("Cannot export script"),
                self.tr("{0} could not be written:\n{1}").format(export_path.name, error),
            )
            return False
        QSettings().setValue(LAST_SCRIPT_FOLDER_SETTING, str(export_path.parent))
        return True

    def _ask_export_path(self, export_choice: ExportChoice, is_format_asked: bool) -> tuple[Path, str] | None:
        """The file to write and its format; the proposed name says what is in it ("Episode 1 - Joe.pdf").

        With `is_format_asked`, the save dialog offers every format, the choice's first; the extension typed, else
        the file type chosen, gives the format.
        """
        file_formats = (export_choice.file_format,)
        if is_format_asked:
            file_formats += tuple(other for other in EXPORT_FORMATS if other != export_choice.file_format)
        file_filters = [self._get_file_filter(file_format) for file_format in file_formats]
        name_parts = [self._get_title_stem()]
        if export_choice.kind == CHARACTER:
            name_parts.append(export_choice.character_name)
        elif export_choice.kind == SCENES:
            name_parts.append(self.tr("scenes"))
        last_folder = Path(QSettings().value(LAST_SCRIPT_FOLDER_SETTING, str(Path.home())))
        proposed_path = last_folder / (make_safe_file_stem(" - ".join(name_parts)) + _get_extension(file_formats[0]))
        chosen_path, selected_filter = QFileDialog.getSaveFileName(
            self._parent_widget, self.tr("Export"), str(proposed_path), ";;".join(file_filters)
        )
        if not chosen_path:
            return None
        export_path = Path(chosen_path)
        typed_formats = [
            file_format for file_format in file_formats if export_path.suffix.lower() == _get_extension(file_format)
        ]
        filter_format = file_formats[file_filters.index(selected_filter)] if selected_filter in file_filters else None
        file_format = (typed_formats or [filter_format or file_formats[0]])[0]
        return with_extension(export_path, _get_extension(file_format)), file_format

    def _get_file_filter(self, file_format: str) -> str:
        return {
            PDF_FORMAT: self.tr("PDF files (*.pdf)"),
            FOUNTAIN_FORMAT: self.tr("Fountain scripts (*.fountain)"),
            DOCX_FORMAT: self.tr("Word documents (*.docx)"),
            ODT_FORMAT: self.tr("LibreOffice documents (*.odt)"),
            RTF_FORMAT: self.tr("Rich Text documents (*.rtf)"),
            FDX_FORMAT: self.tr("Final Draft scripts (*.fdx)"),
            TEXT_FORMAT: self.tr("Text files (*.txt)"),
            MARKDOWN_FORMAT: self.tr("Markdown files (*.md)"),
        }[file_format]

    def _get_default_format(self) -> str:
        """The imported file's format when it can be written ("export as the input"), else Fountain."""
        source_format = self._exported_script.get_source_format()
        return source_format if source_format in EXPORT_FORMATS else FOUNTAIN_FORMAT

    def _get_default_export_path(self) -> Path:
        """Proposed file: the last export, else the episode title as .fountain in the last folder."""
        if self.export_path:
            return Path(self.export_path)
        last_folder = Path(QSettings().value(LAST_SCRIPT_FOLDER_SETTING, str(Path.home())))
        return last_folder / (self._get_title_stem() + FOUNTAIN_EXTENSION)

    def _get_title_stem(self) -> str:
        """The episode title as a file name valid on every system ("Untitled" when it has none)."""
        return make_safe_file_stem(self._exported_script.get_title()) or self.tr("Untitled")


def _get_extension(file_format: str) -> str:
    """The format keys are the file extensions: "docx" → ".docx"."""
    return f".{file_format}"
