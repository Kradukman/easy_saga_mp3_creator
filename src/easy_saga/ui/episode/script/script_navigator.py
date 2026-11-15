"""Left side of the Script tab: the scenes on top, the characters to highlight below.

The ☰ button (or View ▸ Show ▸ Navigator) shows or hides the whole navigator; the height
given to each part is remembered (QSettings, the same for every episode).
"""

from PySide6.QtCore import QSettings, Qt
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from easy_saga.ui.episode.script.character_highlight_panel import CharacterHighlightPanel
from easy_saga.ui.episode.script.scene_navigation_panel import SceneNavigationPanel

_SPLITTER_STATE_SETTING = "script/navigator_splitter_state"
_DEFAULT_PART_SIZES = [300, 200]  # scenes, characters


class ScriptNavigator(QWidget):
    """The scene panel and the character highlight panel, one above the other."""

    def __init__(self) -> None:
        super().__init__()
        self.scene_panel = SceneNavigationPanel()
        self.character_panel = CharacterHighlightPanel()
        self.parts_splitter = QSplitter(Qt.Orientation.Vertical)
        self.parts_splitter.addWidget(self.scene_panel)
        self.parts_splitter.addWidget(self.character_panel)
        self.parts_splitter.setChildrenCollapsible(False)
        self.parts_splitter.splitterMoved.connect(self._save_part_sizes)
        self._restore_part_sizes()
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.parts_splitter)

    def _save_part_sizes(self) -> None:
        QSettings().setValue(_SPLITTER_STATE_SETTING, self.parts_splitter.saveState())

    def _restore_part_sizes(self) -> None:
        saved_splitter_state = QSettings().value(_SPLITTER_STATE_SETTING)
        if saved_splitter_state is None or not self.parts_splitter.restoreState(saved_splitter_state):
            self.parts_splitter.setSizes(_DEFAULT_PART_SIZES)
