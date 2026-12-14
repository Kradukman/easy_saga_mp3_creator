"""The sounds of the folder selected in the library tree: its own audio files and those of its subfolders.

Columns: name, tags (or "Not analysed" in the muted color), format, size, and the subfolder it is in (empty when in
the selected folder itself). Sortable by any column; the size sorts by bytes, not by its text. A sound's tags are
updated in place as soon as it is analysed (`show_sound_tags`), without rebuilding the list.
Several sounds can be selected; right-click ▸ Analyze analyses them (again, if they already were), ▸ Edit tags…
corrects their tags (`tag_edit_dialog.py`). They are dragged out as files (`library_sound_drag.py`), always copied.
"""

from pathlib import Path

from PySide6.QtCore import QLocale, QMimeData, QPoint, Qt, Signal
from PySide6.QtWidgets import QAbstractItemView, QMenu, QTreeWidget, QTreeWidgetItem, QWidget

from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound
from easy_saga.core.application.sound_library.sound_tag_fusion import TAG_SEPARATOR
from easy_saga.core.application.sound_library.sound_tagging import SoundTagging
from easy_saga.ui.application.sound_library.analyze_action import add_analyze_action
from easy_saga.ui.application.sound_library.library_sound_drag import build_library_sounds_mime_data
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.tables.table_behavior import attach_table_behavior
from easy_saga.ui.common.theme.active_theme import current_tokens

_NAME_COLUMN, _TAGS_COLUMN, _FORMAT_COLUMN, _SIZE_COLUMN, _SUBFOLDER_COLUMN = range(5)
_SORT_ROLE = Qt.ItemDataRole.UserRole  # the value a column sorts by when its text would sort wrong
_PATH_ROLE = Qt.ItemDataRole.UserRole + 1  # the sound's path, on the name column
_TAGS_COLUMN_WIDTH = 320


class LibrarySoundList(QTreeWidget):
    """The sounds of the folder selected in the library tree, with their tags."""

    sounds_analysis_requested = Signal(list)  # list[Path]: analyse these sounds, even if already analysed
    tags_edit_requested = Signal(list)  # list[Path]: correct the tags of these sounds
    current_sound_changed = Signal(object)  # Path: the sound clicked or reached with the arrow keys
    sound_double_clicked = Signal(object)  # Path

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items_by_path: dict[Path, QTreeWidgetItem] = {}
        self._is_analysis_available = False
        self.setColumnCount(5)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)  # fast with many sounds
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)  # several sounds at once
        self.setDragEnabled(True)  # onto a sound line of Sound design, or out of the app
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._on_context_menu_requested)
        self.currentItemChanged.connect(self._on_current_item_changed)
        self.itemDoubleClicked.connect(lambda item, _column: self.sound_double_clicked.emit(item.data(0, _PATH_ROLE)))
        attach_table_behavior(self, width_caps={_TAGS_COLUMN: _TAGS_COLUMN_WIDTH}, has_row_menu=False)
        self.sortByColumn(_NAME_COLUMN, Qt.SortOrder.AscendingOrder)
        self.retranslate()
        follow_changes(self, on_palette_change=self._color_not_analysed)

    def retranslate(self) -> None:
        self.setAccessibleName(self.tr("Sounds"))
        self.setHeaderLabels(
            [self.tr("Name"), self.tr("Tags"), self.tr("Format"), self.tr("Size"), self.tr("Subfolder")]
        )
        for sound_item in self._items_by_path.values():
            if not sound_item.data(_TAGS_COLUMN, _SORT_ROLE):
                sound_item.setText(_TAGS_COLUMN, self.tr("Not analysed"))

    def show_folder(self, library_folder: LibraryFolder | None, tagging: SoundTagging) -> None:
        """List the sounds of `library_folder` and of its subfolders, with their tags; nothing for None."""
        self.setUpdatesEnabled(False)
        self.setSortingEnabled(False)  # one sort at the end, not one per row
        self.clear()
        self._items_by_path = {}
        if library_folder is not None:
            for sound in library_folder.list_all_audio_files():
                sound_item = _build_sound_item(sound, library_folder.path)
                self._items_by_path[sound.path] = sound_item
                is_tagged = sound.analysis is not None or sound.correction is not None
                self._show_tags(sound_item, tagging.get_tags(sound), is_tagged)
            self.addTopLevelItems(list(self._items_by_path.values()))
        self.setSortingEnabled(True)
        self.setUpdatesEnabled(True)

    def show_sound_tags(self, sound_path: Path, sound_tags: list[str], is_tagged: bool = True) -> None:
        """The sound's tags changed (analysed, corrected): show them in place (nothing if it is not listed)."""
        sound_item = self._items_by_path.get(sound_path)
        if sound_item is not None:
            self._show_tags(sound_item, sound_tags, is_tagged)

    def list_shown_paths(self) -> list[Path]:
        """The sounds shown, in order."""
        return list(self._items_by_path)

    def mimeData(self, items: list[QTreeWidgetItem]) -> QMimeData:
        """The dragged sounds, in the shown order."""
        shown_items = sorted(items, key=self.indexOfTopLevelItem)
        return build_library_sounds_mime_data([item.data(_NAME_COLUMN, _PATH_ROLE) for item in shown_items])

    def supportedDropActions(self) -> Qt.DropAction:
        """Also what a drag from here may do: copy only, never move the user's files."""
        return Qt.DropAction.CopyAction

    def set_analysis_available(self, is_available: bool) -> None:
        """Whether Analyze is offered (the sound models are downloaded)."""
        self._is_analysis_available = is_available

    def get_selected_paths(self) -> list[Path]:
        """The sounds selected."""
        return [path for path, item in self._items_by_path.items() if item.isSelected()]

    def build_context_menu(self) -> QMenu:
        """The right-click menu of the selected sounds (built apart so tests can trigger its actions)."""
        context_menu = QMenu(self)
        selected_paths = self.get_selected_paths()
        add_analyze_action(
            context_menu,
            self._is_analysis_available,
            bool(selected_paths),
            lambda: self.sounds_analysis_requested.emit(selected_paths),
        )
        edit_action = context_menu.addAction(self.tr("Edit tags…"))
        edit_action.setEnabled(bool(selected_paths))
        edit_action.triggered.connect(lambda: self.tags_edit_requested.emit(selected_paths))
        return context_menu

    def list_shown_names(self) -> list[str]:
        """The file names shown, in the shown order."""
        return [self.topLevelItem(index).text(_NAME_COLUMN) for index in range(self.topLevelItemCount())]

    def get_shown_tags(self, file_name: str) -> str:
        """The tags shown for the sound of that file name."""
        return next(item.text(_TAGS_COLUMN) for item in self._items_by_path.values() if item.text(0) == file_name)

    def _show_tags(self, sound_item: QTreeWidgetItem, sound_tags: list[str], is_analysed: bool) -> None:
        sound_item.setData(_TAGS_COLUMN, _SORT_ROLE, is_analysed)
        if is_analysed:
            sound_item.setText(_TAGS_COLUMN, TAG_SEPARATOR.join(sound_tags))
            sound_item.setToolTip(_TAGS_COLUMN, "\n".join(sound_tags))
            sound_item.setData(_TAGS_COLUMN, Qt.ItemDataRole.ForegroundRole, None)
        else:
            sound_item.setText(_TAGS_COLUMN, self.tr("Not analysed"))
            sound_item.setForeground(_TAGS_COLUMN, current_tokens().color("text_muted"))

    def _on_context_menu_requested(self, position: QPoint) -> None:
        if self.itemAt(position) is None:
            return
        context_menu = self.build_context_menu()
        show_menu(context_menu, self.viewport().mapToGlobal(position))

    def _on_current_item_changed(self, current_item: QTreeWidgetItem | None, _previous_item: object) -> None:
        if current_item is not None:
            self.current_sound_changed.emit(current_item.data(_NAME_COLUMN, _PATH_ROLE))

    def _color_not_analysed(self) -> None:
        for sound_item in self._items_by_path.values():
            if not sound_item.data(_TAGS_COLUMN, _SORT_ROLE):
                sound_item.setForeground(_TAGS_COLUMN, current_tokens().color("text_muted"))


class _SoundItem(QTreeWidgetItem):
    """A row that sorts the size by its bytes and the texts ignoring case."""

    def __lt__(self, other: QTreeWidgetItem) -> bool:
        sort_column = self.treeWidget().sortColumn() if self.treeWidget() else _NAME_COLUMN
        if sort_column == _SIZE_COLUMN:
            return self.data(_SIZE_COLUMN, _SORT_ROLE) < other.data(_SIZE_COLUMN, _SORT_ROLE)
        return self.text(sort_column).casefold() < other.text(sort_column).casefold()


def _build_sound_item(sound: LibrarySound, selected_folder: Path) -> QTreeWidgetItem:
    subfolder = sound.path.parent.relative_to(selected_folder)
    sound_item = _SoundItem(
        [
            sound.path.name,
            "",
            sound.path.suffix.removeprefix(".").lower(),
            QLocale().formattedDataSize(sound.size_bytes),
            "" if subfolder == Path() else subfolder.as_posix(),
        ]
    )
    sound_item.setData(_SIZE_COLUMN, _SORT_ROLE, sound.size_bytes)
    sound_item.setTextAlignment(_SIZE_COLUMN, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
    sound_item.setToolTip(_NAME_COLUMN, str(sound.path))
    sound_item.setData(_NAME_COLUMN, _PATH_ROLE, sound.path)
    return sound_item
