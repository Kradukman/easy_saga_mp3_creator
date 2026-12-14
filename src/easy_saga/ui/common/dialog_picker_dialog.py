"""Choose the script dialog a clip is a take of: a search over the episode's dialogs (character, scene, text).

It opens on the dialog closest to the clip's words, so the usual choice is just OK.
"""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QVBoxLayout, QWidget

from easy_saga.core.common.text_folding import split_words
from easy_saga.core.episode.rushes.dialog_matching import measure_similarity
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.ai_models import get_matching_settings
from easy_saga.ui.common.dialogs_table import build_dialogs_table
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.search_field import SearchField
from easy_saga.ui.common.theme.spacing import apply_dialog_margins
from easy_saga.ui.common.theme.style_state import set_primary_buttons


class DialogPickerDialog(QDialog):
    """The dialogs of the script; the search keeps those whose character, scene or text has the typed words."""

    def __init__(self, dialog_lines: tuple[DialogLine, ...], clip_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._dialog_lines = dialog_lines
        self.search_field = SearchField()
        self.search_field.textChanged.connect(self._filter_rows)
        self.dialogs_table = build_dialogs_table(dialog_lines)
        self.dialogs_table.row_activated.connect(lambda _dialog_line: self.accept())
        self.button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        set_primary_buttons(self.button_box)
        self.button_box.accepted.connect(self.accept)
        self.button_box.rejected.connect(self.reject)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.search_field)
        dialog_layout.addWidget(self.dialogs_table)
        dialog_layout.addWidget(self.button_box)
        self.resize(720, 480)
        self._select_closest_dialog(clip_text)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_chosen_dialog(self) -> DialogLine | None:
        """The selected dialog (after OK), or None."""
        return self.dialogs_table.chosen_row

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Link to a dialog"))
        self.search_field.setPlaceholderText(self.tr("Search a character, a scene or words of the dialog"))

    def _filter_rows(self, search_text: str) -> None:
        """Keep the dialogs having every searched word; choose the first one kept."""
        searched_words = set(split_words(search_text))

        def has_searched_words(dialog_line: DialogLine) -> bool:
            dialog_words = split_words(f"{dialog_line.speaker} {dialog_line.scene_title} {dialog_line.text}")
            return searched_words <= set(dialog_words)

        self.dialogs_table.set_row_filter(has_searched_words)
        first_kept = next((dialog_line for dialog_line in self._dialog_lines if has_searched_words(dialog_line)), None)
        self._choose(first_kept)

    def _select_closest_dialog(self, clip_text: str) -> None:
        """Select (and show) the dialog most like the clip, as the linking measures it (`measure_similarity`)."""
        if not self._dialog_lines:
            return
        matching_settings = get_matching_settings()
        closest_dialog = max(
            self._dialog_lines,
            key=lambda dialog_line: measure_similarity(clip_text, dialog_line.text, matching_settings),
        )
        self._choose(closest_dialog)

    def _choose(self, dialog_line: DialogLine | None) -> None:
        """Choose (and show) this dialog; None: none."""
        self.dialogs_table.choose_row_by_key(dialog_line.line_index if dialog_line is not None else None)
        self.dialogs_table.view.scrollTo(self.dialogs_table.view.currentIndex())
