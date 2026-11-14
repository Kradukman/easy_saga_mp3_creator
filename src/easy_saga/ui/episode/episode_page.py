"""One episode's page: tabs Script | Rushes | Montage (rushes and montage come later)."""

from PySide6.QtCore import QEvent
from PySide6.QtWidgets import QLabel, QTabWidget, QVBoxLayout, QWidget

from easy_saga.core.project.project_model import Episode
from easy_saga.ui.episode.script.script_tab import ScriptTab

SCRIPT_TAB_INDEX, RUSHES_TAB_INDEX, MONTAGE_TAB_INDEX = range(3)


class EpisodePage(QWidget):
    """The Script tab of the episode, and the placeholders of its Rushes and Montage tabs."""

    def __init__(self, episode: Episode) -> None:
        super().__init__()
        self.script_tab = ScriptTab(episode)
        # Title as last listed in the sidebar: a different one means the list must be refreshed.
        self.listed_title = episode.title
        self.rushes_placeholder = QLabel()
        self.montage_placeholder = QLabel()
        self.episode_tab_widget = QTabWidget()
        self.episode_tab_widget.setDocumentMode(True)
        for tab_widget in (self.script_tab, self.rushes_placeholder, self.montage_placeholder):
            self.episode_tab_widget.addTab(tab_widget, "")
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(0, 0, 0, 0)
        page_layout.addWidget(self.episode_tab_widget)
        self.retranslate()

    def show_tab(self, tab_index: int) -> None:
        """Show Script, Rushes or Montage (SCRIPT_TAB_INDEX…)."""
        self.episode_tab_widget.setCurrentIndex(tab_index)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        tab_titles = (self.tr("Script"), self.tr("Rushes"), self.tr("Montage"))
        for tab_index, tab_title in enumerate(tab_titles):
            self.episode_tab_widget.setTabText(tab_index, tab_title)
        self.rushes_placeholder.setText(self.tr("Coming soon: the rushes of this episode"))
        self.montage_placeholder.setText(self.tr("Coming soon: the montage of this episode"))
