"""Left side of the Script tab: the scenes on top, the characters to highlight below.

The ☰ button (or View ▸ Show ▸ Navigator) shows or hides the whole navigator; the height
given to each part is remembered (QSettings, the same for every episode).
The scenes alone can be hidden too (scenes' right-click ▸ Hide scenes) and shown again (characters'
right-click ▸ Show scenes, or View ▸ Show ▸ Scenes); that choice is remembered the same way.
"""

from PySide6.QtCore import QSettings, Qt
from PySide6.QtGui import QShowEvent
from PySide6.QtWidgets import QSplitter, QVBoxLayout, QWidget

from easy_saga.ui.common.theme import spacing
from easy_saga.ui.episode.script.character_highlight_panel import CharacterHighlightPanel
from easy_saga.ui.episode.script.scene_navigation_panel import SceneNavigationPanel

_SPLITTER_STATE_SETTING = "script/navigator_splitter_state"
_SCENES_VISIBLE_SETTING = "script/navigator_scenes_visible"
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
        self.scene_panel.hide_requested.connect(lambda: self.set_scenes_shown(False))
        self.character_panel.show_scenes_action.toggled.connect(self.set_scenes_shown)
        self._apply_scenes_shown(_read_saved_scenes_choice())
        layout = QVBoxLayout(self)
        layout.setContentsMargins(spacing.SPACING_S, spacing.SPACING_S, 0, spacing.SPACING_S)
        layout.addWidget(self.parts_splitter)

    def set_scenes_shown(self, is_shown: bool) -> None:
        """Show or hide the scenes (the characters stay); the choice is remembered for every episode."""
        QSettings().setValue(_SCENES_VISIBLE_SETTING, is_shown)
        self._apply_scenes_shown(is_shown)

    def is_scenes_shown(self) -> bool:
        """The user's choice (the navigator itself may be hidden)."""
        return not self.scene_panel.isHidden()

    def showEvent(self, event: QShowEvent) -> None:
        """Follow the scenes choice, which may have been made in another episode."""
        self._apply_scenes_shown(_read_saved_scenes_choice())
        super().showEvent(event)

    def _apply_scenes_shown(self, is_shown: bool) -> None:
        self.scene_panel.setVisible(is_shown)
        self.character_panel.show_scenes_action.setChecked(is_shown)  # no loop: toggled only on a change

    def _save_part_sizes(self) -> None:
        QSettings().setValue(_SPLITTER_STATE_SETTING, self.parts_splitter.saveState())

    def _restore_part_sizes(self) -> None:
        saved_splitter_state = QSettings().value(_SPLITTER_STATE_SETTING)
        if saved_splitter_state is None or not self.parts_splitter.restoreState(saved_splitter_state):
            self.parts_splitter.setSizes(_DEFAULT_PART_SIZES)


def _read_saved_scenes_choice() -> bool:
    return QSettings().value(_SCENES_VISIBLE_SETTING, True, type=bool)
