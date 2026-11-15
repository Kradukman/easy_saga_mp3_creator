"""Application ▸ Settings…: what belongs to the app, not to a project.

Tabs: General (language, light/dark theme, AI analysis), Shortcuts, Highlight (the colors of the
characters selected in a Script tab), and Analysis word lists
(the words the analysis relies on: sound and music keywords, group names, setup words…;
editable in a later version). The dialog only emits the choices: the main window applies them.
"""

from PySide6.QtCore import QEvent, Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from easy_saga.i18n import LANGUAGES
from easy_saga.ui.application.highlight_colors_page import HighlightColorsPage
from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.application.shortcuts_page import ShortcutsPage
from easy_saga.ui.common.color_theme import COLOR_THEMES

GENERAL_TAB_INDEX, SHORTCUTS_TAB_INDEX, HIGHLIGHT_TAB_INDEX, WORD_LISTS_TAB_INDEX = range(4)


class SettingsDialog(QDialog):
    """Non-modal settings window: changes apply at once."""

    language_chosen = Signal(str)  # language code
    color_theme_chosen = Signal(str)  # theme code
    ai_analysis_requested = Signal()

    def __init__(self, shortcut_registry: ShortcutRegistry, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.language_combo = QComboBox()
        for language_code, language_name in LANGUAGES.items():
            self.language_combo.addItem(language_name, language_code)
        self.language_combo.activated.connect(lambda _index: self.language_chosen.emit(self.language_combo.currentData()))
        self.color_theme_combo = QComboBox()
        for theme_code in COLOR_THEMES:
            self.color_theme_combo.addItem("", theme_code)
        self.color_theme_combo.activated.connect(
            lambda _index: self.color_theme_chosen.emit(self.color_theme_combo.currentData())
        )
        self.ai_analysis_button = QPushButton()
        self.ai_analysis_button.clicked.connect(self.ai_analysis_requested)
        self.shortcuts_page = ShortcutsPage(shortcut_registry)
        self.highlight_colors_page = HighlightColorsPage()
        self.word_lists_label = QLabel()
        self.word_lists_label.setWordWrap(True)
        self.settings_tabs = QTabWidget()
        self.settings_tabs.addTab(self._build_general_tab(), "")
        self.settings_tabs.addTab(self.shortcuts_page, "")
        self.settings_tabs.addTab(self.highlight_colors_page, "")
        self.settings_tabs.addTab(self.word_lists_label, "")
        close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_buttons.rejected.connect(self.close)
        dialog_layout = QVBoxLayout(self)
        dialog_layout.addWidget(self.settings_tabs)
        dialog_layout.addWidget(close_buttons)
        self.resize(700, 550)
        self.retranslate()

    def show_choices(self, language_code: str, theme_code: str) -> None:
        """Show the current language and theme (without emitting)."""
        self.language_combo.setCurrentIndex(max(self.language_combo.findData(language_code), 0))
        self.color_theme_combo.setCurrentIndex(max(self.color_theme_combo.findData(theme_code), 0))

    def show_tab(self, tab_index: int) -> None:
        self.settings_tabs.setCurrentIndex(tab_index)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Settings"))
        self.language_label.setText(self.tr("Language:"))
        self.color_theme_label.setText(self.tr("Theme:"))
        theme_names = {"system": self.tr("System"), "light": self.tr("Light"), "dark": self.tr("Dark")}
        for theme_index in range(self.color_theme_combo.count()):
            theme_code = self.color_theme_combo.itemData(theme_index)
            self.color_theme_combo.setItemText(theme_index, theme_names.get(theme_code, theme_code))
        self.ai_analysis_label.setText(self.tr("AI analysis:"))
        self.ai_analysis_button.setText(self.tr("AI analysis settings…"))
        tab_titles = (self.tr("General"), self.tr("Shortcuts"), self.tr("Highlight"), self.tr("Analysis word lists"))
        for tab_index, tab_title in enumerate(tab_titles):
            self.settings_tabs.setTabText(tab_index, tab_title)
        self.word_lists_label.setText(
            self.tr(
                "Coming soon: edit the words the analysis relies on, per language — sound design and music "
                "keywords, group names (“Tous”, “Everyone”), recording setup words (VO, téléphone…) and "
                "voice-over markers."
            )
        )

    def _build_general_tab(self) -> QWidget:
        self.language_label, self.color_theme_label, self.ai_analysis_label = QLabel(), QLabel(), QLabel()
        general_tab = QWidget()
        general_layout = QFormLayout(general_tab)
        general_layout.addRow(self.language_label, self.language_combo)
        general_layout.addRow(self.color_theme_label, self.color_theme_combo)
        general_layout.addRow(self.ai_analysis_label, self.ai_analysis_button)
        return general_tab
