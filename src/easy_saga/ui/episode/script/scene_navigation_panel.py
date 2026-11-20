"""Left side panel listing the scenes (with a search).

Clicking a scene jumps to it in the script; right-click ▸ Hide scenes hides this panel only (the navigator does).
"""

from PySide6.QtCore import QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import (
    QAbstractItemView,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QStackedWidget,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.core.episode.script.script_overview import ScriptScene, find_scene_at
from easy_saga.ui.common.search_field import SearchField

_LINE_INDEX_ROLE = Qt.ItemDataRole.UserRole


class SceneNavigationPanel(QWidget):
    """Scene list, or a hint when the script has no detected scene."""

    scene_activated = Signal(int)  # line index of the scene heading
    hide_requested = Signal()  # right-click ▸ Hide scenes
    scenes_export_requested = Signal(list)  # right-click ▸ Export these scenes…: scene numbers (rows)

    def __init__(self) -> None:
        super().__init__()
        self._scenes: list[ScriptScene] = []
        self.scene_search_field = SearchField()
        self.scene_search_field.textChanged.connect(self._filter_scenes)
        self.scene_list = QListWidget()
        self.scene_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)  # several scenes to export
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
        self.export_action = QAction(self)
        self.export_action.triggered.connect(self._on_export_triggered)
        self.addAction(self.export_action)
        self.hide_action = QAction(self)
        self.hide_action.triggered.connect(self.hide_requested)
        self.addAction(self.hide_action)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.scene_search_field)
        layout.addWidget(self._content_pages, stretch=1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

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
        self._filter_scenes(self.scene_search_field.text())

    def highlight_scene_at(self, line_index: int) -> None:
        """Select the scene containing `line_index` (while the user scrolls the script)."""
        scene = find_scene_at(self._scenes, line_index)
        scene_row = self._scenes.index(scene) if scene else -1
        if scene_row == self.scene_list.currentRow():
            return
        # Selecting must not emit itemClicked, which would scroll the script again.
        with QSignalBlocker(self.scene_list):
            self.scene_list.setCurrentRow(scene_row)

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.no_scene_label.setText(self.tr("No scenes detected"))
        self.hide_action.setText(self.tr("Hide scenes"))
        self.export_action.setText(self.tr("Export these scenes…"))
        self.scene_search_field.setPlaceholderText(self.tr("Search a scene"))

    def _on_export_triggered(self) -> None:
        """The selected scenes (else the current one) go to the export dialog."""
        selected_rows = sorted(index.row() for index in self.scene_list.selectedIndexes())
        if not selected_rows and self.scene_list.currentRow() >= 0:
            selected_rows = [self.scene_list.currentRow()]
        self.scenes_export_requested.emit(selected_rows)

    def _filter_scenes(self, search_text: str) -> None:
        """Show only the scenes whose title contains the search (ignoring case)."""
        folded_search = search_text.casefold()
        for row in range(self.scene_list.count()):
            scene_item = self.scene_list.item(row)
            scene_item.setHidden(folded_search not in scene_item.text().casefold())

    def _on_scene_item_clicked(self, scene_item: QListWidgetItem) -> None:
        self.scene_activated.emit(scene_item.data(_LINE_INDEX_ROLE))
