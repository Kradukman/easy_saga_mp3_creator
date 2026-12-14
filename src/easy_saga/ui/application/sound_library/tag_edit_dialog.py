"""Right-click sounds ▸ Edit tags…: the sounds' tags in the tags editor (`sound_tags_editor.py`): double-click a tag
to change it, Add, Delete. Short and modal (OK / Cancel): nothing changes before OK.

For several sounds, the tags of any of them are listed: a deleted tag is removed from all, an added one added to all.
The window turns the answer into each sound's correction (`sound_tagging.make_correction`), which close sounds learn
from too (`tag_corrections.py`).
"""

from PySide6.QtWidgets import QDialog, QDialogButtonBox, QLabel, QVBoxLayout, QWidget

from easy_saga.core.application.sound_library.sound_tagging import make_correction
from easy_saga.ui.application.sound_library.sound_tags_editor import SoundTagsEditor
from easy_saga.ui.common.theme.spacing import apply_dialog_margins
from easy_saga.ui.common.theme.style_state import set_primary_buttons, set_text_role

_MINIMUM_SIZE = (420, 360)


class TagEditDialog(QDialog):
    """Right-click sounds ▸ Edit tags…: their tags in the editor; nothing changes before OK."""

    def __init__(self, shown_tags: list[str], sound_count: int, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._tags_before = shown_tags
        self.setWindowTitle(self.tr("Edit tags"))
        self.explanation_label = QLabel(
            self.tr("Double-click a tag to change it; Add, Delete. Sounds that sound alike learn from it.")
            if sound_count == 1
            else self.tr("{0} sounds: a deleted tag is removed from all, an added tag added to all.").format(
                sound_count
            )
        )
        self.explanation_label.setWordWrap(True)
        set_text_role(self.explanation_label, "muted")
        self.tags_editor = SoundTagsEditor()
        self.tags_editor.show_tags(shown_tags)
        button_box = QDialogButtonBox(QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel)
        set_primary_buttons(button_box)
        button_box.accepted.connect(self.accept)
        button_box.rejected.connect(self.reject)
        dialog_layout = QVBoxLayout(self)
        apply_dialog_margins(dialog_layout)
        for widget in (self.explanation_label, self.tags_editor, button_box):
            dialog_layout.addWidget(widget)
        self.setMinimumSize(*_MINIMUM_SIZE)

    def get_removed_tags(self) -> list[str]:
        """The tags deleted or changed (ignoring case)."""
        correction = make_correction(self._tags_before, self.tags_editor.get_tags())
        return list(correction.removed) if correction is not None else []

    def get_added_tags(self) -> list[str]:
        """The tags added or typed in place of another (ignoring case)."""
        correction = make_correction(self._tags_before, self.tags_editor.get_tags())
        return list(correction.added) if correction is not None else []
