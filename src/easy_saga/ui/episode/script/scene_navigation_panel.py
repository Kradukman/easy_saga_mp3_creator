"""Left side panel listing the scenes; clicking one jumps to it in the script, right-click hides the panel."""

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QStackedWidget, QVBoxLayout, QWidget

from easy_saga.core.episode.script.script_overview import ScriptScene, find_scene_at

_LINE_INDEX_ROLE = Qt.ItemDataRole.UserRole


class SceneNavigationPanel(QWidget):
    """Scene list, or a hint when the script has no detected scene."""

    scene_activated = Signal(int)  # line index of the scene heading
    hide_requested = Signal()  # right-click ▸ Hide scenes

    def __init__(self) -> None:
        super().__init__()
        self._scenes: list[ScriptScene] = []
        self.scene_list = QListWidget()
        # Long titles end with "…" (full title in the tooltip) instead of a horizontal scrollbar.
        self.scene_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scene_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.scene_list.itemClicked.connect(self._on_scene_item_clicked)
        self.scene_list.itemActivated.connect(self._on_scene_item_clicked)
        self.no_scene_label = QLabel()
        self.no_scene_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_scene_label.setWordWrap(True)

        # Page 0: scene list. Page 1: "no scenes" hint.
        self._content_pages = QStackedWidget()
        self._content_pages.addWidget(self.scene_list)
        self._content_pages.addWidget(self.no_scene_label)

        # Right-click anywhere on the panel (the list passes the event up): Hide scenes.
        self.hide_action = QAction(self)
        self.hide_action.triggered.connect(self.hide_requested)
        self.addAction(self.hide_action)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._content_pages, stretch=1)
        self.retranslate()

    def set_scenes(self, scenes: list[ScriptScene]) -> None:
        """Show these scenes (in reading order)."""
        self._scenes = scenes
        self.scene_list.clear()
        for scene in scenes:
            scene_item = QListWidgetItem(scene.title)
            scene_item.setToolTip(scene.title)
            scene_item.setData(_LINE_INDEX_ROLE, scene.line_index)
            self.scene_list.addItem(scene_item)
        self._content_pages.setCurrentWidget(self.scene_list if scenes else self.no_scene_label)

    def highlight_scene_at(self, line_index: int) -> None:
        """Select the scene containing `line_index` (while the user scrolls the script)."""
        scene = find_scene_at(self._scenes, line_index)
        scene_row = self._scenes.index(scene) if scene else -1
        if scene_row == self.scene_list.currentRow():
            return
        # Selecting must not emit itemClicked, which would scroll the script again.
        with QSignalBlocker(self.scene_list):
            self.scene_list.setCurrentRow(scene_row)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.no_scene_label.setText(self.tr("No scenes detected"))
        self.hide_action.setText(self.tr("Hide scenes"))

    def _on_scene_item_clicked(self, scene_item: QListWidgetItem) -> None:
        self.scene_activated.emit(scene_item.data(_LINE_INDEX_ROLE))
