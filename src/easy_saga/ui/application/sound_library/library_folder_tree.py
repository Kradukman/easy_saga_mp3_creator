"""The folders of the sound library as a tree: one top item per library folder, its subfolders below, and how many
sounds each holds (its own and those of its subfolders). A library folder still being scanned says so.
Right-click a folder: Analyze (its sounds and those of its subfolders not analysed yet)."""

from pathlib import Path

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtWidgets import QMenu, QTreeWidget, QTreeWidgetItem, QWidget

from easy_saga.core.application.sound_library.library_scan import LibraryFolder
from easy_saga.ui.application.sound_library.analyze_action import add_analyze_action
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior

_NAME_COLUMN, _COUNT_COLUMN = 0, 1
_FOLDER_ROLE = Qt.ItemDataRole.UserRole  # the LibraryFolder of a scanned item; None while its library folder scans
_PATH_ROLE = Qt.ItemDataRole.UserRole + 1  # the folder's path, on every item


class LibraryFolderTree(QTreeWidget):
    """The folders of the sound library as a tree, with how many sounds each holds."""

    folder_selected = Signal(object)  # LibraryFolder, or None (nothing selected, or not scanned yet)
    analysis_requested = Signal(object)  # LibraryFolder: analyse its sounds and those of its subfolders

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setColumnCount(2)
        self.setUniformRowHeights(True)  # fast with many folders
        attach_table_behavior(self, width_caps={_NAME_COLUMN: 420}, has_row_menu=False)  # its own Analyze menu
        self.setSortingEnabled(False)  # the folders' order
        self.itemSelectionChanged.connect(self._on_selection_changed)
        self._is_analysis_available = False
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu_requested)
        self.retranslate()

    def set_analysis_available(self, is_available: bool) -> None:
        """Whether Analyze is offered (the sound models are downloaded)."""
        self._is_analysis_available = is_available

    def build_context_menu(self, folder_item: QTreeWidgetItem) -> QMenu:
        """The right-click menu of a folder (built apart so tests can trigger its actions)."""
        context_menu = QMenu(self)
        library_folder = folder_item.data(0, _FOLDER_ROLE)
        add_analyze_action(
            context_menu,
            self._is_analysis_available,
            library_folder is not None,
            lambda: self.analysis_requested.emit(library_folder),
        )
        return context_menu

    def retranslate(self) -> None:
        self.setHeaderLabels([self.tr("Folder"), self.tr("Sounds")])
        self.setAccessibleName(self.tr("Sound folders"))
        for root_item in self._list_root_items():
            if root_item.data(0, _FOLDER_ROLE) is None:
                root_item.setText(_COUNT_COLUMN, self.tr("Scanning…"))

    def show_library_folders(self, library_folders: list[Path]) -> None:
        """One top item per library folder, in this order; a new one shows "Scanning…" until `show_scanned_folder`."""
        selected_path = self.get_selected_path()
        root_items_by_path = {root_item.data(0, _PATH_ROLE): root_item for root_item in self._list_root_items()}
        for root_item in root_items_by_path.values():
            self.takeTopLevelItem(self.indexOfTopLevelItem(root_item))
        for library_folder in library_folders:
            root_item = root_items_by_path.get(library_folder) or self._build_scanning_item(library_folder)
            self.addTopLevelItem(root_item)
        if selected_path is not None:
            self._select_path_if_listed(selected_path)
        self._on_selection_changed()

    def show_scanned_folder(self, scanned_folder: LibraryFolder) -> None:
        """Fill the top item of this library folder (if still listed) with its subfolders, keeping the selection."""
        root_item = self._find_root_item(scanned_folder.path)
        if root_item is None:
            return
        selected_path = self.get_selected_path()
        was_expanded = root_item.isExpanded()
        root_item.takeChildren()
        _fill_folder_item(root_item, scanned_folder)
        root_item.setExpanded(was_expanded or root_item.childCount() > 0)
        if selected_path is not None:
            self._select_path_if_listed(selected_path)
        self._on_selection_changed()

    def get_selected_path(self) -> Path | None:
        """The selected folder, or None."""
        selected_items = self.selectedItems()
        return selected_items[0].data(0, _PATH_ROLE) if selected_items else None

    def get_selected_folder(self) -> LibraryFolder | None:
        """The selected folder's list (None: nothing selected, or its library folder not listed yet)."""
        selected_items = self.selectedItems()
        return selected_items[0].data(0, _FOLDER_ROLE) if selected_items else None

    def get_selected_library_folder(self) -> Path | None:
        """The library folder (top item) holding the selected folder."""
        selected_items = self.selectedItems()
        if not selected_items:
            return None
        root_item = selected_items[0]
        while root_item.parent() is not None:
            root_item = root_item.parent()
        return root_item.data(0, _PATH_ROLE)

    def _build_scanning_item(self, library_folder: Path) -> QTreeWidgetItem:
        root_item = QTreeWidgetItem([library_folder.name or str(library_folder), self.tr("Scanning…")])
        root_item.setData(0, _PATH_ROLE, library_folder)
        root_item.setData(0, _FOLDER_ROLE, None)
        root_item.setToolTip(_NAME_COLUMN, str(library_folder))
        return root_item

    def _list_root_items(self) -> list[QTreeWidgetItem]:
        return [self.topLevelItem(index) for index in range(self.topLevelItemCount())]

    def _find_root_item(self, library_folder: Path) -> QTreeWidgetItem | None:
        return next((item for item in self._list_root_items() if item.data(0, _PATH_ROLE) == library_folder), None)

    def _select_path_if_listed(self, selected_path: Path) -> None:
        """Select the item of `selected_path`, or its nearest parent still listed (none if its folder went)."""
        root_item = next(
            (item for item in self._list_root_items() if selected_path.is_relative_to(item.data(0, _PATH_ROLE))), None
        )
        if root_item is None:
            return
        current_item = root_item
        for name_part in selected_path.relative_to(root_item.data(0, _PATH_ROLE)).parts:
            child_items = [current_item.child(index) for index in range(current_item.childCount())]
            next_item = next((item for item in child_items if item.text(_NAME_COLUMN) == name_part), None)
            if next_item is None:
                break
            current_item = next_item
        self.setCurrentItem(current_item)

    def _on_context_menu_requested(self, position: QPoint) -> None:
        folder_item = self.itemAt(position)
        if folder_item is not None:
            context_menu = self.build_context_menu(folder_item)
            show_menu(context_menu, self.viewport().mapToGlobal(position))

    def _on_selection_changed(self) -> None:
        self.folder_selected.emit(self.get_selected_folder())


def _fill_folder_item(folder_item: QTreeWidgetItem, scanned_folder: LibraryFolder) -> None:
    """Show the folder's sound count and add an item per subfolder, recursively."""
    folder_item.setData(0, _FOLDER_ROLE, scanned_folder)
    folder_item.setText(_COUNT_COLUMN, str(scanned_folder.count_audio_files()))
    folder_item.setTextAlignment(_COUNT_COLUMN, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    for subfolder in scanned_folder.subfolders:
        subfolder_item = QTreeWidgetItem([subfolder.path.name])
        subfolder_item.setData(0, _PATH_ROLE, subfolder.path)
        folder_item.addChild(subfolder_item)
        _fill_folder_item(subfolder_item, subfolder)
