"""Right-click sounds ▸ Edit tags…: uncheck the wrong tags, type the missing ones. Short and modal (OK / Cancel).

For several sounds, the tags of any of them are listed: an unchecked tag is removed from all, a typed one added to
all. The window turns the answer into each sound's correction (`sound_tagging.make_correction`), which close sounds
learn from too (`tag_corrections.py`).
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.theme.spacing import apply_dialog_margins
from easy_saga.ui.common.theme.style_state import set_primary_buttons, set_text_role

_MINIMUM_WIDTH = 420


class TagEditDialog(QDialog):
    def __init__(self, shown_tags: list[str], sound_count: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle(self.tr("Edit tags"))
        self.explanation_label = QLabel(
            self.tr("Uncheck the wrong tags, add the missing ones. Sounds that sound alike learn from it.")
            if sound_count == 1
            else self.tr("{0} sounds: an unchecked tag is removed from all, an added tag added to all.").format(
                sound_count
            )
        )
        self.explanation_label.setWordWrap(True)
        set_text_role(self.explanation_label, "muted")
        self.tag_list = QListWidget()
        for tag in shown_tags:
            tag_item = QListWidgetItem(tag)
            tag_item.setFlags(tag_item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
            tag_item.setCheckState(Qt.CheckState.Checked)
            self.tag_list.addItem(tag_item)
        self.added_tags_field = QLineEdit()
        self.added_tags_field.setPlaceholderText(self.tr("Tags to add, separated by commas (e.g. snow, crunchy)"))
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        set_primary_buttons(button_box)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        for widget in (self.explanation_label, self.tag_list, self.added_tags_field, button_box):
            dialog_layout.addWidget(widget)
        self.setMinimumWidth(_MINIMUM_WIDTH)

    def get_removed_tags(self) -> list[str]:
        """The tags the user unchecked."""
        tag_items = [self.tag_list.item(index) for index in range(self.tag_list.count())]
        return [item.text() for item in tag_items if item.checkState() == Qt.CheckState.Unchecked]

    def get_added_tags(self) -> list[str]:
        """The tags typed, each once (blank ones dropped)."""
        return list(dict.fromkeys(tag.strip() for tag in self.added_tags_field.text().split(",") if tag.strip()))
