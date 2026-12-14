"""Navigation sidebar: the project's pages and its episodes, in a tree.

    ▾ Ma saga            the project
        Characters       project pages the user keeps in the tree
        Actors
      ▾ Episodes
        ▾ Episode 1      an episode: its sections are tabs of its page...
            Rushes       ...or nodes here (the user's choice, see navigation_layout.py)
            Scene 1    scenes and Script lists the user put in the tree
            Dialog         (under the Script node when Script is in the tree)
          Episode 2

Episodes are renamed in place (F2 or double-click) and reordered by drag; the right-click
menu adds, imports and removes episodes, and adds or removes tree elements; script files dropped
on the tree are imported. A tab (Rushes) or a Script list button (Dialog) dropped on the tree comes
into the tree; a section or list node dragged onto an episode page or the list buttons goes back.
The sidebar only emits requests: the main window and the episode pages apply them.
"""

from functools import partial
from pathlib import Path

from PySide6.QtCore import QModelIndex, QPoint, Qt, QTimer, Signal
from PySide6.QtGui import (
    QDragEnterEvent,
    QDragLeaveEvent,
    QDragMoveEvent,
    QDropEvent,
    QKeyEvent,
    QKeySequence,
    QStandardItem,
    QStandardItemModel,
)
from PySide6.QtWidgets import QAbstractItemView, QMenu, QTreeView

from easy_saga.core.episode.script.loading.script_loader import is_supported_script_file
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.docking.area_titles import get_area_title
from easy_saga.ui.common.file_drop import list_local_dropped_paths
from easy_saga.ui.common.navigation_element_drag import read_dragged_element, start_element_drag
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.style_state import set_style_state
from easy_saga.ui.navigation.navigation_layout import (
    ACTORS_PAGE_KEY,
    CHARACTERS_PAGE_KEY,
    EPISODE_LEVEL,
    NAVIGATION_ELEMENTS,
    PROJECT_LEVEL,
    SCENES_ELEMENT_KEY,
    SCRIPT_LEVEL,
    SCRIPT_SECTION_KEY,
    NavigationLayout,
    Placement,
    build_episode_element_page_key,
    build_episode_page_key,
    build_scene_page_key,
    get_element_title,
    get_episode_id,
    get_navigation_element,
    parse_episode_page_key,
)

EPISODES_NODE_KEY = "episodes"
PROJECT_NODE_KEY = "project"
_PAGE_KEY_ROLE = Qt.ItemDataRole.UserRole + 1
PROJECT_PAGE_KEYS = (CHARACTERS_PAGE_KEY, ACTORS_PAGE_KEY)


class NavigationSidebar(QTreeView):
    """The project tree: project pages, then the episodes."""

    page_requested = Signal(str)  # page key
    episode_renamed = Signal(str, str)  # episode id, new title
    episodes_reordered = Signal(list)  # episode ids in the new order
    new_episode_requested = Signal()
    import_requested = Signal()
    episode_removal_requested = Signal(str)  # episode id
    script_files_dropped = Signal(list)  # list[Path]
    layout_change_requested = Signal(object)  # NavigationLayout: an element added to / removed from the tree
    customize_requested = Signal()  # View ▸ Customize tree…

    def __init__(self) -> None:
        super().__init__()
        self.setObjectName("navigationSidebar")  # its own look in theme_custom.qss
        self.setHeaderHidden(True)
        self.setIndentation(14)
        self.setEditTriggers(QAbstractItemView.EditTrigger.EditKeyPressed | QAbstractItemView.EditTrigger.DoubleClicked)
        self.setDragDropMode(QAbstractItemView.DragDropMode.InternalMove)
        self.setDefaultDropAction(Qt.DropAction.MoveAction)
        self.setAcceptDrops(True)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._show_context_menu)
        self._project_name = ""
        self._episode_titles: list[tuple[str, str]] = []
        self._scenes_by_episode_id: dict[str, list[tuple[str, int]]] = {}
        self._layout = NavigationLayout()
        self._is_rebuilding = False
        self.tree_model = QStandardItemModel(self)
        self.tree_model.itemChanged.connect(self._on_item_changed)
        self.setModel(self.tree_model)
        self.selectionModel().currentChanged.connect(self._on_current_item_changed)
        self._rebuild_tree()
        follow_changes(self, on_language_change=self._rebuild_tree)

    def set_project(self, project_name: str, episode_titles: list[tuple[str, str]]) -> None:
        """Show this project and its episodes ((id, title) in order); kept as is when nothing changed."""
        if (project_name, episode_titles) == (self._project_name, self._episode_titles):
            return
        self._project_name = project_name
        self._episode_titles = list(episode_titles)
        self._rebuild_keeping_current_page()

    def set_layout(self, layout: NavigationLayout) -> None:
        """Show the elements the user placed in the tree."""
        if layout != self._layout:
            self._layout = layout
            self._rebuild_keeping_current_page()

    def set_episode_scenes(self, scenes_by_episode_id: dict[str, list[tuple[str, int]]]) -> None:
        """(title, line index) of each episode's scenes; rebuilt only if they changed and are shown."""
        if scenes_by_episode_id == self._scenes_by_episode_id:
            return
        self._scenes_by_episode_id = scenes_by_episode_id
        if self._layout.is_in(SCENES_ELEMENT_KEY, Placement.TREE):
            self._rebuild_keeping_current_page()

    def select_page(self, page_key: str) -> None:
        """Show this page as the current one (without emitting page_requested)."""
        item = self.find_item(page_key)
        if item is None:
            return
        self.selectionModel().blockSignals(True)
        self.setCurrentIndex(item.index())
        self.selectionModel().blockSignals(False)
        self.viewport().update()

    # ----- Tree -------------------------------------------------------------

    def _rebuild_keeping_current_page(self) -> None:
        current_page_key = self._get_current_page_key()
        self._rebuild_tree()
        if current_page_key:
            self.select_page(current_page_key)

    def _rebuild_tree(self) -> None:
        self.setAccessibleName(get_area_title("tree"))  # also on a language change
        self._is_rebuilding = True
        self.tree_model.clear()
        self.tree_model.invisibleRootItem().setDropEnabled(False)  # episodes stay under "Episodes"
        project_item = _build_item(self._project_name or self.tr("Project"), PROJECT_NODE_KEY, is_selectable=False)
        for page_key in self._layout.list_keys_in(Placement.TREE, PROJECT_LEVEL):
            project_item.appendRow(_build_item(get_element_title(page_key), page_key))
        episodes_item = _build_item(self.tr("Episodes"), EPISODES_NODE_KEY, is_selectable=False)
        episodes_item.setDropEnabled(True)  # episodes are reordered by dropping them here
        for episode_id, episode_title in self._episode_titles:
            episodes_item.appendRow(self._build_episode_item(episode_id, episode_title))
        project_item.appendRow(episodes_item)
        self.tree_model.appendRow(project_item)
        self.expandAll()
        self._is_rebuilding = False

    def _build_episode_item(self, episode_id: str, episode_title: str) -> QStandardItem:
        """The episode, its sections in the tree, then its scenes and lists (under Script if it is there)."""
        episode_item = _build_item(episode_title, build_episode_page_key(episode_id))
        episode_item.setEditable(True)
        episode_item.setDragEnabled(True)
        script_parent_item = episode_item
        for section_key in self._layout.list_keys_in(Placement.TREE, EPISODE_LEVEL):
            section_item = _build_item(
                get_element_title(section_key), build_episode_element_page_key(episode_id, section_key)
            )
            section_item.setDragEnabled(True)  # back to the tabs by dragging it onto the episode page
            episode_item.appendRow(section_item)
            if section_key == SCRIPT_SECTION_KEY:
                script_parent_item = section_item
        for element_key in self._layout.list_keys_in(Placement.TREE, SCRIPT_LEVEL):
            if element_key == SCENES_ELEMENT_KEY:
                for scene_title, line_index in self._scenes_by_episode_id.get(episode_id, []):
                    script_parent_item.appendRow(_build_item(scene_title, build_scene_page_key(episode_id, line_index)))
            else:
                element_page_key = build_episode_element_page_key(episode_id, element_key)
                list_item = _build_item(get_element_title(element_key), element_page_key)
                list_item.setDragEnabled(True)  # back to the view buttons by dragging it onto them
                script_parent_item.appendRow(list_item)
        return episode_item

    def find_item(self, page_key: str) -> QStandardItem | None:
        """The tree's item of that page, or None."""
        matches = self.tree_model.match(
            self.tree_model.index(0, 0),
            _PAGE_KEY_ROLE,
            page_key,
            1,
            Qt.MatchFlag.MatchExactly | Qt.MatchFlag.MatchRecursive,
        )
        return self.tree_model.itemFromIndex(matches[0]) if matches else None

    def _get_current_page_key(self) -> str:
        current_index = self.currentIndex()
        if not current_index.isValid():
            return ""
        return current_index.data(_PAGE_KEY_ROLE) or ""

    def keyPressEvent(self, event: QKeyEvent) -> None:
        """Alt+↑ / Alt+↓ on an episode: it moves, as dragged (every drag has a keyboard way)."""
        steps = {Qt.Key.Key_Up: -1, Qt.Key.Key_Down: 1}
        if event.modifiers() == Qt.KeyboardModifier.AltModifier and event.key() in steps:
            self.move_episode(self.currentIndex(), steps[event.key()])
            return
        super().keyPressEvent(event)

    def move_episode(self, episode_index: QModelIndex, step: int) -> None:
        """The episode one place up (-1) or down (1) among the episodes; the new order is sent as after a drag."""
        episodes_item = self.find_item(EPISODES_NODE_KEY)
        page_key = (episode_index.data(_PAGE_KEY_ROLE) if episode_index.isValid() else "") or ""
        episode_id = get_episode_id(page_key)
        if episodes_item is None or episode_id is None or page_key != build_episode_page_key(episode_id):
            return
        new_row = episode_index.row() + step
        if not 0 <= new_row < episodes_item.rowCount():
            return
        is_expanded = self.isExpanded(episode_index)
        moved_items = episodes_item.takeRow(episode_index.row())
        episodes_item.insertRow(new_row, moved_items)
        self.setExpanded(moved_items[0].index(), is_expanded)
        self.setCurrentIndex(moved_items[0].index())
        self._emit_episode_order()

    def _list_episode_ids_in_tree(self) -> list[str]:
        episodes_item = self.find_item(EPISODES_NODE_KEY)
        if episodes_item is None:
            return []
        page_keys = [episodes_item.child(row).data(_PAGE_KEY_ROLE) for row in range(episodes_item.rowCount())]
        return [get_episode_id(page_key) for page_key in page_keys if get_episode_id(page_key)]

    # ----- User actions -----------------------------------------------------

    def _on_current_item_changed(self, current: QModelIndex, _previous: QModelIndex) -> None:
        page_key = current.data(_PAGE_KEY_ROLE) if current.isValid() else ""
        if page_key and page_key not in (EPISODES_NODE_KEY, PROJECT_NODE_KEY):
            self.page_requested.emit(page_key)

    def _on_item_changed(self, item: QStandardItem) -> None:
        """An episode renamed in place."""
        page_key = item.data(_PAGE_KEY_ROLE) or ""
        episode_id = get_episode_id(page_key)
        if self._is_rebuilding or episode_id is None or page_key != build_episode_page_key(episode_id):
            return
        new_title = item.text().strip()
        old_title = dict(self._episode_titles).get(episode_id, "")
        if new_title and new_title != old_title:
            self.episode_renamed.emit(episode_id, new_title)

    def _show_context_menu(self, menu_position: QPoint) -> None:
        """Episode actions on episodes; on any node, what to add to or remove from the tree."""
        context_menu = self.build_context_menu(self.indexAt(menu_position))
        show_menu(context_menu, self.viewport().mapToGlobal(menu_position))

    def build_context_menu(self, clicked_index: QModelIndex) -> QMenu:
        """The right-click menu of a node (an invalid index: the empty space of the tree)."""
        page_key = (clicked_index.data(_PAGE_KEY_ROLE) if clicked_index.isValid() else "") or ""
        context_menu = QMenu(self)
        self._add_episode_actions(context_menu, page_key, clicked_index)
        self._add_layout_actions(context_menu, page_key)
        return context_menu

    def _add_episode_actions(self, context_menu: QMenu, page_key: str, clicked_index: QModelIndex) -> None:
        episode_id = get_episode_id(page_key)
        if page_key != EPISODES_NODE_KEY and episode_id is None:
            return
        context_menu.addAction(self.tr("New episode"), self.new_episode_requested.emit)
        context_menu.addAction(self.tr("Import script…"), self.import_requested.emit)
        if episode_id is not None and page_key == build_episode_page_key(episode_id):
            context_menu.addSeparator()
            context_menu.addAction(self.tr("Rename"), lambda: self.edit(clicked_index))
            context_menu.addAction(self.tr("Remove episode…"), lambda: self.episode_removal_requested.emit(episode_id))
            for text, step, keys in ((self.tr("Move up"), -1, "Alt+Up"), (self.tr("Move down"), 1, "Alt+Down")):
                move_action = context_menu.addAction(text, partial(self.move_episode, clicked_index, step))
                move_action.setShortcut(QKeySequence(keys))  # shown in the menu: the same keys in the tree
        context_menu.addSeparator()

    def _add_layout_actions(self, context_menu: QMenu, page_key: str) -> None:
        """Remove the clicked element, add a hidden one of this level, customize, reset."""
        clicked_element_key = _get_element_key(page_key)
        if clicked_element_key is not None:
            self._add_removal_actions(context_menu, clicked_element_key)
        levels = (
            (PROJECT_LEVEL,)
            if page_key == PROJECT_NODE_KEY or page_key in PROJECT_PAGE_KEYS
            else (EPISODE_LEVEL, SCRIPT_LEVEL)
        )
        addable_keys = [
            element.key
            for element in NAVIGATION_ELEMENTS
            if element.level in levels and not self._layout.is_in(element.key, Placement.TREE)
        ]
        if addable_keys:
            add_menu = context_menu.addMenu(self.tr("Add to tree"))
            for element_key in addable_keys:
                add_menu.addAction(
                    get_element_title(element_key), partial(self._request_placement, element_key, Placement.TREE)
                )
        context_menu.addSeparator()
        context_menu.addAction(self.tr("Customize tree…"), self.customize_requested.emit)
        context_menu.addAction(self.tr("Reset tree"), lambda: self.layout_change_requested.emit(NavigationLayout()))

    def _add_removal_actions(self, context_menu: QMenu, element_key: str) -> None:
        allowed = get_navigation_element(element_key).allowed
        if Placement.TAB in allowed:
            context_menu.addAction(self.tr("Show as tab"), partial(self._request_placement, element_key, Placement.TAB))
        if Placement.HIDDEN in allowed:
            context_menu.addAction(
                self.tr("Remove from tree"), partial(self._request_placement, element_key, Placement.HIDDEN)
            )
        context_menu.addSeparator()

    def _request_placement_in_tree(self, element_key: str) -> None:
        """A dropped tab or list button: into the tree (nothing to do if it is already there)."""
        is_known = element_key in {element.key for element in NAVIGATION_ELEMENTS}
        if is_known and not self._layout.is_in(element_key, Placement.TREE):
            self._request_placement(element_key, Placement.TREE)

    def _request_placement(self, element_key: str, placement: Placement) -> None:
        self.layout_change_requested.emit(self._layout.with_placement(element_key, placement))

    # ----- Drag and drop: reorder episodes, import script files ------------------

    def startDrag(self, supported_actions: Qt.DropAction) -> None:
        """A section or list node leaves the tree as an element drag; an episode is moved as before."""
        element_key = _get_element_key(self._get_current_page_key())
        if element_key is not None and Placement.TAB in get_navigation_element(element_key).allowed:
            start_element_drag(self, element_key)
            return
        super().startDrag(supported_actions)

    def dragEnterEvent(self, event: QDragEnterEvent) -> None:
        if read_dragged_element(event.mimeData()):
            set_style_state(self, "dropTarget", True)
            event.acceptProposedAction()
            return
        if _list_dropped_script_paths(event):
            event.acceptProposedAction()
            return
        super().dragEnterEvent(event)

    def dragMoveEvent(self, event: QDragMoveEvent) -> None:
        if read_dragged_element(event.mimeData()) or _list_dropped_script_paths(event):
            event.acceptProposedAction()
            return
        super().dragMoveEvent(event)

    def dragLeaveEvent(self, event: QDragLeaveEvent) -> None:
        set_style_state(self, "dropTarget", False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event: QDropEvent) -> None:
        """Elements come into the tree; script files are imported; a dragged episode is moved."""
        set_style_state(self, "dropTarget", False)
        dropped_element_key = read_dragged_element(event.mimeData())
        if dropped_element_key:
            event.acceptProposedAction()
            self._request_placement_in_tree(dropped_element_key)
            return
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


def _get_element_key(page_key: str) -> str | None:
    """The layout element a node shows (a project page, a section, a list, the scenes), None for others."""
    if page_key in PROJECT_PAGE_KEYS:
        return page_key
    episode_page_parts = parse_episode_page_key(page_key)
    if episode_page_parts is None or not episode_page_parts[1]:
        return None
    return episode_page_parts[1]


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
    return list_local_dropped_paths(event, is_supported_script_file)
