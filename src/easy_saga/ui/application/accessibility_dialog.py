"""Help > Accessibility…: the accessibility statement (EN 301 549 clause 12: the documentation says how to use the
accessibility features), in the app's language. Its text is `easy_saga/help/accessibility.<language>.md`."""

from collections.abc import Callable

from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QDialog, QDialogButtonBox, QTextBrowser, QVBoxLayout, QWidget

from easy_saga.help import read_help_text
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing

_STATEMENT_NAME = "accessibility"
# Its first size, in characters and lines of the app's font (a page to read; the user may resize it).
_WIDTH_IN_CHARACTERS = 90
_HEIGHT_IN_LINES = 40


class AccessibilityDialog(QDialog):
    """The statement, readable and selectable (its link opens in the browser), and Close."""

    def __init__(self, get_language: Callable[[], str], parent: QWidget | None = None) -> None:
        """`get_language`: the app's language code now (the text follows a change of language)."""
        super().__init__(parent)
        self._get_language = get_language
        self.statement_view = QTextBrowser()
        self.statement_view.setOpenExternalLinks(True)
        self.close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)  # as every dialog
        self.close_buttons.rejected.connect(self.close)
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.statement_view)
        dialog_layout.addWidget(self.close_buttons)
        self.resize(
            self.fontMetrics().averageCharWidth() * _WIDTH_IN_CHARACTERS, self.fontMetrics().height() * _HEIGHT_IN_LINES
        )
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Accessibility"))
        self.statement_view.setAccessibleName(self.tr("Accessibility statement"))
        self._show_statement()

    def showEvent(self, event: QShowEvent) -> None:
        """Read the statement again: the language may have changed while it was hidden."""
        self._show_statement()
        super().showEvent(event)

    def _show_statement(self) -> None:
        self.statement_view.setMarkdown(read_help_text(_STATEMENT_NAME, self._get_language()))
