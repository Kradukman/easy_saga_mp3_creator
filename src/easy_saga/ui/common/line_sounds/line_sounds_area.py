"""The area of the chosen script lines and their sounds. It follows the episode's selection wherever it is docked, when
it is on screen; hidden, it waits."""

from PySide6.QtGui import QShowEvent

from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.episode_selection import EpisodeSelection
from easy_saga.ui.common.line_sounds.line_sounds_panel import LineSoundsPanel
from easy_saga.ui.common.line_sounds.line_sounds_source import LineSoundsSource


class LineSoundsArea(DockableArea):
    """The area of the chosen script lines and their sounds, following the episode's selection."""

    def __init__(self, area_key: str, selection: EpisodeSelection) -> None:
        self.panel = LineSoundsPanel()
        super().__init__(area_key, content=self.panel)
        self._selection = selection
        self._is_stale = True
        selection.lines_changed.connect(lambda _lines: self._show_lines())

    def add_source(self, source: LineSoundsSource) -> None:
        """Add a kind of sounds to show; the lines are shown again."""
        self.panel.sources.append(source)
        source.changed.connect(self._refresh)
        self._show_lines()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        if self._is_stale:
            self._show_lines()

    def _show_lines(self) -> None:
        self._is_stale = not self.isVisible()
        if not self._is_stale:
            self.panel.show_lines(self._selection.lines)

    def _refresh(self) -> None:
        """The sounds of the lines shown changed."""
        if not self.isVisible():
            self._is_stale = True
        elif not self._is_stale:
            self.panel.refresh()
