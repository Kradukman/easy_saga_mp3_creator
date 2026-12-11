"""Prepare an episode the first time it is opened, so its tabs switch at once afterwards.

The heavy work of an episode is its rushes: a block per rush (waveform, transcript, voices), each file read in the
background, then the clips linked to the script's dialogs (`dialog_linking.py`). Done when a tab was first shown, it
made the clicks slow (the background work shares the processor with the window). It now starts when the episode is
opened; a thin bar at the top of the episode says how far it is ("Preparing the episode: reading the rushes 4 / 11…",
then "linking the clips to the dialogs…") and goes away at the end, when the Characters, Takes and Montage tabs
are made ready too. The tabs can be used meanwhile; they show what is ready. An episode without rushes shows no bar.
"""

from PySide6.QtCore import QObject, QTimer
from PySide6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QWidget

from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_toolbar_margins
from easy_saga.ui.common.theme.style_state import set_style_role, set_text_role
from easy_saga.ui.episode.montage.montage_tab import MontageTab
from easy_saga.ui.episode.rushes.characters.rush_characters_tab import RushCharactersTab
from easy_saga.ui.episode.rushes.rushes_tab import RushesTab
from easy_saga.ui.episode.rushes.takes.rush_takes_tab import RushTakesTab
from easy_saga.ui.episode.sound_design.sound_design_tab import SoundDesignTab

_BAR_WIDTH = 220


class EpisodePreparation(QObject):
    """Prepares an episode's tabs the first time it is opened, in the background, so they switch at once afterwards."""

    def __init__(
        self,
        parent: QWidget,
        rushes_tab: RushesTab,
        characters_tab: RushCharactersTab,
        montage_tab: MontageTab,
        sound_design_tab: SoundDesignTab,
        takes_tab: RushTakesTab,
    ) -> None:
        super().__init__(parent)
        self._takes_tab = takes_tab
        self._sound_design_tab = sound_design_tab
        self._rushes_tab = rushes_tab
        self._characters_tab = characters_tab
        self._montage_tab = montage_tab
        self._is_started = False
        self._is_done = False
        self.bar = QFrame()
        set_style_role(self.bar, "bar")
        self.status_label = QLabel()
        set_text_role(self.status_label, "muted")
        self.progress_bar = QProgressBar()
        self.progress_bar.setTextVisible(False)
        self.progress_bar.setFixedWidth(_BAR_WIDTH)
        bar_layout = QHBoxLayout(self.bar)
        apply_toolbar_margins(bar_layout)
        bar_layout.addWidget(self.status_label)
        bar_layout.addWidget(self.progress_bar)
        bar_layout.addStretch()
        self.bar.setVisible(False)
        follow_changes(self.bar, on_language_change=self._show_progress)

    def start(self) -> None:
        """The episode is opened: prepare it (once). The bar shows first; the blocks are built on the next pass."""
        if self._is_started:
            return
        self._is_started = True
        self._rushes_tab.preparation_changed.connect(self._on_preparation_changed)
        if self._rushes_tab.get_rush_paths():
            self.bar.setVisible(True)
            self._show_progress()
        QTimer.singleShot(0, self._rushes_tab.prepare)
        QTimer.singleShot(0, self._sound_design_tab.refresh)  # its sounds listed now, not at the first click

    def is_done(self) -> bool:
        """True once the episode is prepared."""
        return self._is_done

    def _on_preparation_changed(self) -> None:
        if self._is_done:
            return
        if self._rushes_tab.is_preparing():
            self._show_progress()
            return
        self._is_done = True
        self._characters_tab.refresh()
        self._takes_tab.refresh()
        self._montage_tab.refresh()
        self.bar.setVisible(False)

    def _show_progress(self) -> None:
        read_count, rush_count = self._rushes_tab.count_rushes_read()
        self.progress_bar.setRange(0, rush_count + 1)  # the linking is the last step
        self.progress_bar.setValue(read_count)
        if rush_count and read_count >= rush_count:
            self.status_label.setText(self.tr("Preparing the episode: linking the clips to the dialogs…"))
        else:
            self.status_label.setText(
                self.tr("Preparing the episode: reading the rushes {0} / {1}…").format(read_count, rush_count)
            )
