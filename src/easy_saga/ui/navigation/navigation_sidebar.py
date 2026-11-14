"""Navigation sidebar: the project's pages and its episodes, in a tree.

    ▾ Ma saga            the project
        Characters       project pages (one entry of PROJECT_PAGE_KEYS each: more later)
        Actors
      ▾ Episodes
          Episode 1      an episode: its page has the Script | Rushes | Montage tabs
          Episode 2

Episodes are renamed in place (F2 or double-click) and reordered by drag; the right-click
menu adds, imports and removes episodes; script files dropped on the tree are imported.
The sidebar only emits requests: the main window and the episode pages apply them.
"""

from pathlib import Path

from PySide6.QtCore import QEvent, QModelIndex, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import QDragEnterEvent, QDragMoveEvent, QDropEvent, QStandardItem, QStandardItemModel
from PySide6.QtWidgets import QAbstractItemView, QMenu, QTreeView

from easy_saga.core.episode.script.loading.script_loader import is_supported_script_file

CHARACTERS_PAGE_KEY = "project_characters"
ACTORS_PAGE_KEY = "project_actors"
# Project pages listed under the project, in order (a new project page is one more key here).
PROJECT_PAGE_KEYS = (CHARACTERS_PAGE_KEY, ACTORS_PAGE_KEY)
EPISODES_NODE_KEY = "episodes"
_EPISODE_KEY_PREFIX = "episode:"
_PAGE_KEY_ROLE = Qt.ItemDataRole.UserRole + 1


def build_episode_page_key(episode_id: str) -> str:
    """Page key of an episode ("episode:ep_7f3a")."""
    return _EPISODE_KEY_PREFIX + episode_id


def get_episode_id(page_key: str) -> str | None:
    """The episode id of an episode page key, None for another page."""
    return page_key[len(_EPISODE_KEY_PREFIX) :] if page_key.startswith(_EPISODE_KEY_PREFIX) else None


class NavigationSidebar(QTreeView):
    """The project tree: project pages, then the episodes."""

    page_requested = Signal(str)  # page key
    episode_renamed = Signal(str, str)  # episode id, new title
    episodes_reordered = Signal(list)  # episode ids in the new order
    new_episode_requested = Signal()
    import_requested = Signal()
    episode_removal_requested = Signal(str)  # episode id
    script_files_dropped = Signal(list)  # list[Path]

    def __init__(self) -> None:
        super().__init__()
        self.setHeaderHidden(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed | QAbstractItemView.EditTrigger.DoubleClicked)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._project_name = ""
        self._episode_titles: list[tuple[str, str]] = []
        self._is_rebuilding = False
        self._tree_model = QStandardItemModel(self)
        self._tree_model.itemChanged.connect(self._on_item_changed)
        self.setModel(self._tree_model)
        self.selectionModel().currentChanged.connect(self._on_current_item_changed)
        self._rebuild_tree()

    def set_project(self, project_name: str, episode_titles: list[tuple[str, str]]) -> None:
        """Show this project and its episodes ((id, title) in order); kept as is when nothing changed."""
        if (project_name, episode_titles) == (self._project_name, self._episode_titles):
            return
        current_page_key = self._get_current_page_key()
        self._project_name = project_name
        self._episode_titles = list(episode_titles)
        self._rebuild_tree()
        if current_page_key:
            self.select_page(current_page_key)

    def select_page(self, page_key: str) -> None:
        """Show this page as the current one (without emitting page_requested)."""
        item = self._find_item(page_key)
        if item is None:
            return
        self.selectionModel().blockSignals(True)
        self.setCurrentIndex(item.index())
        self.selectionModel().blockSignals(False)
        self.viewport().update()

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self._rebuild_tree()
        super().changeEvent(event)

    # ----- Tree -------------------------------------------------------------

    def _rebuild_tree(self) -> None:
        self._is_rebuilding = True
        self._tree_model.clear()
        self._tree_model.invisibleRootItem().setDropEnabled(False)  # episodes stay under "Episodes"
        project_item = _build_item(self._project_name or self.tr("Project"), "", is_selectable=False)
        project_page_titles = {CHARACTERS_PAGE_KEY: self.tr("Characters"), ACTORS_PAGE_KEY: self.tr("Actors")}
        for page_key in PROJECT_PAGE_KEYS:
            project_item.appendRow(_build_item(project_page_titles[page_key], page_key))
        episodes_item = _build_item(self.tr("Episodes"), EPISODES_NODE_KEY, is_selectable=False)
        episodes_item.setDropEnabled(True)  # episodes are reordered by dropping them here
        for episode_id, episode_title in self._episode_titles:
            episode_item = _build_item(episode_title, build_episode_page_key(episode_id))
            episode_item.setEditable(True)
            episode_item.setDragEnabled(True)
            episodes_item.appendRow(episode_item)
        project_item.appendRow(episodes_item)
        self._tree_model.appendRow(project_item)
        self.expandAll()
        self._is_rebuilding = False

    def _find_item(self, page_key: str) -> QStandardItem | None:
        matches = self._tree_model.match(
            self._tree_model.index(0, 0), _PAGE_KEY_ROLE, page_key, 1, Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive
        )
        return self._tree_model.itemFromIndex(matches[0]) if matches else None

    def _get_current_page_key(self) -> str:
        current_index = self.currentIndex()
        if not current_index.isValid():
            return ""
        return current_index.data(_PAGE_KEY_ROLE) or ""

    def _list_episode_ids_in_tree(self) -> list[str]:
        episodes_item = self._find_item(EPISODES_NODE_KEY)
        if episodes_item is None:
            return []
        page_keys = [episodes_item.child(row).data(_PAGE_KEY_ROLE) for row in range(episodes_item.rowCount())]
        return [get_episode_id(page_key) for page_key in page_keys if get_episode_id(page_key)]

    # ----- User actions -----------------------------------------------------

    def _on_current_item_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        page_key = current.data(_PAGE_KEY_ROLE) if current.isValid() else ""
        if page_key and page_key != EPISODES_NODE_KEY:
            self.page_requested.emit(page_key)

    def _on_item_changed(self, item: QStandardItem) -> None:
        """An episode renamed in place."""
        episode_id = get_episode_id(item.data(_PAGE_KEY_ROLE) or "")
        if self._is_rebuilding or episode_id is None:
            return
        new_title = item.text().strip()
        old_title = dict(self._episode_titles).get(episode_id, "")
        if new_title and new_title != old_title:
            self.episode_renamed.emit(episode_id, new_title)

    def _show_context_menu(self, menu_position: QPoint) -> None:
        clicked_index = self.indexAt(menu_position)
        page_key = clicked_index.data(_PAGE_KEY_ROLE) if clicked_index.isValid() else ""
        episode_id = get_episode_id(page_key or "")
        if page_key != EPISODES_NODE_KEY and episode_id is None:
            return
        episodes_menu = QMenu(self)
        episodes_menu.addAction(self.tr("New episode"), self.new_episode_requested.emit)
        episodes_menu.addAction(self.tr("Import script…"), self.import_requested.emit)
        if episode_id is not None:
            episodes_menu.addSeparator()
            episodes_menu.addAction(self.tr("Rename"), lambda: self.edit(clicked_index))
            episodes_menu.addAction(self.tr("Remove episode…"), lambda: self.episode_removal_requested.emit(episode_id))
        episodes_menu.exec(self.viewport().mapToGlobal(menu_position))
        episodes_menu.deleteLater()

    # ----- Drag and drop: reorder episodes, import script files ------------------

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if _list_dropped_script_paths(event):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if _list_dropped_script_paths(event):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        """Script files are imported; a dragged episode is moved, then the new order is sent."""
        dropped_script_paths = _list_dropped_script_paths(event)
        if dropped_script_paths:
            event.acceptProposedAction()
            self.script_files_dropped.emit(dropped_script_paths)
            return
        super().dropEvent(event)
        # The model moves the row after the drop returns: read the order once it is done.
        QTimer.singleShot(0, self._emit_episode_order)

    def _emit_episode_order(self) -> None:
        episode_ids = self._list_episode_ids_in_tree()
        if episode_ids != [episode_id for episode_id, _title in self._episode_titles]:
            titles_by_id = dict(self._episode_titles)
            self._episode_titles = [(episode_id, titles_by_id[episode_id]) for episode_id in episode_ids]
            self.episodes_reordered.emit(episode_ids)


def _build_item(text: str, page_key: str, is_selectable: bool = True) -> QStandardItem:
    item = QStandardItem(text)
    item.setData(page_key, _PAGE_KEY_ROLE)
    item.setEditable(False)
    item.setDragEnabled(False)
    item.setDropEnabled(False)
    if not is_selectable:
        item.setSelectable(False)
    return item


def _list_dropped_script_paths(event: QDragEnterEvent | QDragMoveEvent | QDropEvent) -> list[Path]:
    """The dragged script files, or [] (an episode being moved is not a file)."""
    dragged_urls = event.mimeData().urls()
    if not dragged_urls or not all(dragged_url.isLocalFile() for dragged_url in dragged_urls):
        return []
    dragged_paths = [Path(dragged_url.toLocalFile()) for dragged_url in dragged_urls]
    return dragged_paths if all(is_supported_script_file(dragged_path) for dragged_path in dragged_paths) else []
