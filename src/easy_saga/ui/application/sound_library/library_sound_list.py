"""The sounds of the folder selected in the library tree: its own audio files and those of its subfolders.

Columns: name, tags (or "Not analysed" in the muted color), format, size, and the subfolder it is in (empty when in
the selected folder itself). Sortable by any column; the size sorts by bytes, not by its text. A sound's tags are
updated in place as soon as it is analysed (`show_sound_tags`), without rebuilding the list.
"""

from pathlib import Path

from PySide6.QtCore import QLocale, Qt
from PySide6.QtWidgets import QTreeWidget, QTreeWidgetItem, QWidget

from easy_saga.core.application.sound_library.library_scan import LibraryFolder, LibrarySound
from easy_saga.core.application.sound_library.sound_tag_fusion import TAG_SEPARATOR, FusionSettings
from easy_saga.ui.application.sound_library.sound_analysis_settings import get_sound_tags
from easy_saga.ui.common.layout_helpers import configure_list_view
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.active_theme import current_tokens

_NAME_COLUMN, _TAGS_COLUMN, _FORMAT_COLUMN, _SIZE_COLUMN, _SUBFOLDER_COLUMN = range(5)
_SORT_ROLE = Qt.ItemDataRole.UserRole  # the value a column sorts by when its text would sort wrong
_TAGS_COLUMN_WIDTH = 320


class LibrarySoundList(QTreeWidget):
    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._items_by_path: dict[Path, QTreeWidgetItem] = {}
        self.setColumnCount(5)
        self.setRootIsDecorated(False)
        self.setUniformRowHeights(True)  # fast with many sounds
        configure_list_view(self)
        self.header().setStretchLastSection(False)
        self.header().setSectionResizeMode(_TAGS_COLUMN, self.header().ResizeMode.Interactive)
        self.setColumnWidth(_TAGS_COLUMN, _TAGS_COLUMN_WIDTH)
        self.sortByColumn(_NAME_COLUMN, Qt.SortOrder.AscendingOrder)
        self.retranslate()
        follow_changes(self, on_palette_change=self._color_not_analysed)

    def retranslate(self) -> None:
        self.setHeaderLabels(
            [self.tr("Name"), self.tr("Tags"), self.tr("Format"), self.tr("Size"), self.tr("Subfolder")]
        )
        for sound_item in self._items_by_path.values():
            if not sound_item.data(_TAGS_COLUMN, _SORT_ROLE):
                sound_item.setText(_TAGS_COLUMN, self.tr("Not analysed"))

    def show_folder(self, library_folder: LibraryFolder | None, fusion_settings: FusionSettings) -> None:
        """List the sounds of `library_folder` and of its subfolders, with their tags; nothing for None."""
        self.setUpdatesEnabled(False)
        self.setSortingEnabled(False)  # one sort at the end, not one per row
        self.clear()
        self._items_by_path = {}
        if library_folder is not None:
            for sound in library_folder.list_all_audio_files():
                sound_item = _build_sound_item(sound, library_folder.path)
                self._items_by_path[sound.path] = sound_item
                self._show_tags(sound_item, get_sound_tags(sound.analysis, fusion_settings), sound.analysis is not None)
            self.addTopLevelItems(list(self._items_by_path.values()))
        self.setSortingEnabled(True)
        self.setUpdatesEnabled(True)

    def show_sound_tags(self, sound_path: Path, sound_tags: list[str]) -> None:
        """The sound was analysed: show its tags (nothing if it is not listed)."""
        sound_item = self._items_by_path.get(sound_path)
        if sound_item is not None:
            self._show_tags(sound_item, sound_tags, is_analysed=True)

    def list_shown_names(self) -> list[str]:
        """The file names shown, in the shown order."""
        return [self.topLevelItem(index).text(_NAME_COLUMN) for index in range(self.topLevelItemCount())]

    def get_shown_tags(self, file_name: str) -> str:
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
    return sound_item
