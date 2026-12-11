"""The tags of the selected sounds, editable in place: double-click (or F2) a tag to change its text, Add types a new
one, Delete (or the Delete key) removes the selected ones. Several sounds selected: the tags of any of them.

Each finished change is announced (`tags_edited(removed, added)`; a changed text is the old one removed and the new
one added); the window keeps it as the sounds' corrections, which sounds alike learn from. The Edit tags… dialog uses
the same editor and compares the tags before and after (`get_tags`).
"""

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence, QShortcut
from PySide6.QtWidgets import (
    QAbstractItemView,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.style_state import set_text_role

_TEXT_BEFORE_ROLE = Qt.ItemDataRole.UserRole  # the tag's text before the edit ("" for a new tag)


class SoundTagsEditor(QWidget):
    """The tags of the selected sounds, edited in place: change, Add, Delete."""

    tags_edited = Signal(list, list)  # (removed tags, added tags)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.title_label = QLabel()
        set_text_role(self.title_label, "section")
        self.tag_list = QListWidget()
        self.tag_list.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.tag_list.setEditTriggers(
            QAbstractItemView.EditTrigger.DoubleClicked | QAbstractItemView.EditTrigger.EditKeyPressed
        )
        self.add_button = QPushButton()
        self.delete_button = QPushButton()
        self._build_layout()
        self.tag_list.itemChanged.connect(self._on_item_changed)
        self.tag_list.itemDelegate().closeEditor.connect(self._drop_empty_new_tags)
        self.tag_list.itemSelectionChanged.connect(self._show_buttons_state)
        self.add_button.clicked.connect(self.add_tag)
        self.delete_button.clicked.connect(self.delete_selected_tags)
        QShortcut(QKeySequence(QKeySequence.StandardKey.Delete), self.tag_list, self.delete_selected_tags)
        QShortcut(QKeySequence(Qt.Key.Key_Backspace), self.tag_list, self.delete_selected_tags)
        self.show_tags([], is_enabled=False)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_tags(self, tags: list[str], is_enabled: bool = True) -> None:
        """The tags to edit (`is_enabled` False: no sound selected)."""
        self.tag_list.blockSignals(True)
        self.tag_list.clear()
        for tag in tags:
            self.tag_list.addItem(self._build_item(tag))
        self.tag_list.blockSignals(False)
        self.setEnabled(is_enabled)
        self._show_buttons_state()

    def get_tags(self) -> list[str]:
        """The tags shown, each once, the blank ones left out."""
        texts = [self.tag_list.item(index).text().strip() for index in range(self.tag_list.count())]
        return list(dict.fromkeys(text for text in texts if text))

    def add_tag(self) -> None:
        """A new empty tag, opened for typing (it is added once typed; left empty, it goes away)."""
        new_item = self._build_item("")
        self.tag_list.addItem(new_item)
        self.tag_list.setCurrentItem(new_item)
        self.tag_list.editItem(new_item)

    def delete_selected_tags(self) -> None:
        """Remove the selected tags; `tags_edited` when some were removed."""
        selected_items = self.tag_list.selectedItems()
        removed_tags = [item.text() for item in selected_items if item.text()]
        for item in selected_items:
            self.tag_list.takeItem(self.tag_list.row(item))
        if removed_tags:
            self.tags_edited.emit(removed_tags, [])

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Tags"))
        self.tag_list.setAccessibleName(self.tr("Tags"))
        self.add_button.setText(self.tr("Add"))
        self.add_button.setToolTip(self.tr("Type a new tag"))
        self.delete_button.setText(self.tr("Delete"))
        self.delete_button.setToolTip(self.tr("Remove the selected tags (Delete key)"))
        self.tag_list.setToolTip(self.tr("Double-click a tag to change it."))

    def _build_item(self, tag: str) -> QListWidgetItem:
        tag_item = QListWidgetItem(tag)
        tag_item.setFlags(tag_item.flags() | Qt.ItemFlag.ItemIsEditable)
        tag_item.setData(_TEXT_BEFORE_ROLE, tag)
        return tag_item

    def _on_item_changed(self, tag_item: QListWidgetItem) -> None:
        """A text was typed: the old tag (if any) removed, the new one added."""
        text_before, text_now = tag_item.data(_TEXT_BEFORE_ROLE), tag_item.text().strip()
        if text_now == text_before or not text_now:
            return
        self.tag_list.blockSignals(True)
        tag_item.setText(text_now)
        tag_item.setData(_TEXT_BEFORE_ROLE, text_now)
        self.tag_list.blockSignals(False)
        self.tags_edited.emit([text_before] if text_before else [], [text_now])

    def _drop_empty_new_tags(self) -> None:
        for index in reversed(range(self.tag_list.count())):
            if not self.tag_list.item(index).text().strip():
                self.tag_list.takeItem(index)

    def _show_buttons_state(self) -> None:
        self.delete_button.setEnabled(bool(self.tag_list.selectedItems()))

    def _build_layout(self) -> None:
        button_row = QHBoxLayout()
        button_row.addWidget(self.add_button)
        button_row.addWidget(self.delete_button)
        button_row.addStretch()
        editor_layout = QVBoxLayout(self)
        editor_layout.setContentsMargins(0, 0, 0, 0)
        editor_layout.addWidget(self.title_label)
        editor_layout.addWidget(self.tag_list, stretch=1)
        editor_layout.addLayout(button_row)
