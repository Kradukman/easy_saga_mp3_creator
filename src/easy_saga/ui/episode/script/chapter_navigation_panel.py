"""Left side panel listing the chapters; clicking one jumps to it in the script, right-click hides the panel."""

from PySide6.QtCore import QEvent, QSignalBlocker, Qt, Signal
from PySide6.QtGui import QAction
from PySide6.QtWidgets import QLabel, QListWidget, QListWidgetItem, QStackedWidget, QVBoxLayout, QWidget

from easy_saga.core.script_analysis.script_overview import ScriptChapter, find_chapter_at

_LINE_INDEX_ROLE = Qt.ItemDataRole.UserRole


class ChapterNavigationPanel(QWidget):
    """Chapter list, or a hint when the script has no detected chapter."""

    chapter_activated = Signal(int)  # line index of the chapter heading
    hide_requested = Signal()  # right-click ▸ Hide chapters

    def __init__(self) -> None:
        super().__init__()
        self._chapters: list[ScriptChapter] = []
        self.chapter_list = QListWidget()
        # Long titles end with "…" (full title in the tooltip) instead of a horizontal scrollbar.
        self.chapter_list.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.chapter_list.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.chapter_list.itemClicked.connect(self._on_chapter_item_clicked)
        self.chapter_list.itemActivated.connect(self._on_chapter_item_clicked)
        self.no_chapter_label = QLabel()
        self.no_chapter_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.no_chapter_label.setWordWrap(True)

        # Page 0: chapter list. Page 1: "no chapters" hint.
        self._content_pages = QStackedWidget()
        self._content_pages.addWidget(self.chapter_list)
        self._content_pages.addWidget(self.no_chapter_label)

        # Right-click anywhere on the panel (the list passes the event up): Hide chapters.
        self.hide_action = QAction(self)
        self.hide_action.triggered.connect(self.hide_requested)
        self.addAction(self.hide_action)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.ActionsContextMenu)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._content_pages, stretch=1)
        self.retranslate()

    def set_chapters(self, chapters: list[ScriptChapter]) -> None:
        """Show these chapters (in reading order)."""
        self._chapters = chapters
        self.chapter_list.clear()
        for chapter in chapters:
            chapter_item = QListWidgetItem(chapter.title)
            chapter_item.setToolTip(chapter.title)
            chapter_item.setData(_LINE_INDEX_ROLE, chapter.line_index)
            self.chapter_list.addItem(chapter_item)
        self._content_pages.setCurrentWidget(self.chapter_list if chapters else self.no_chapter_label)

    def highlight_chapter_at(self, line_index: int) -> None:
        """Select the chapter containing `line_index` (while the user scrolls the script)."""
        chapter = find_chapter_at(self._chapters, line_index)
        chapter_row = self._chapters.index(chapter) if chapter else -1
        if chapter_row == self.chapter_list.currentRow():
            return
        # Selecting must not emit itemClicked, which would scroll the script again.
        with QSignalBlocker(self.chapter_list):
            self.chapter_list.setCurrentRow(chapter_row)

    def changeEvent(self, event: QEvent) -> None:
        if event.type() == QEvent.Type.LanguageChange:
            self.retranslate()
        super().changeEvent(event)

    def retranslate(self) -> None:
        """Set every user-visible text in the current language."""
        self.no_chapter_label.setText(self.tr("No chapters detected"))
        self.hide_action.setText(self.tr("Hide chapters"))

    def _on_chapter_item_clicked(self, chapter_item: QListWidgetItem) -> None:
        self.chapter_activated.emit(chapter_item.data(_LINE_INDEX_ROLE))
