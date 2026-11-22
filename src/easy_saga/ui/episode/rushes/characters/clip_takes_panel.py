"""The right column of Rushes ▸ Characters, like Script ▸ Characters' review column: folding sections in a framed,
scrollable column. "Takes of …" holds one clip block per take of the chosen dialog (in recording order);
"Similar clips not linked here" (folded) the clips close to it that are not its takes. A dialog without a take opens
that section as "Possible takes": listen, then Link here."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.characters.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.characters.similar_clips_table import SimilarClipRow, SimilarClipsTable


class ClipTakesPanel(QScrollArea):
    """Lays the clip blocks out (the tab builds them); says when no dialog is chosen or it has no take."""

    def __init__(self) -> None:
        super().__init__()
        self.clip_blocks: list[ClipBlock] = []
        self._dialog_label = ""
        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        set_text_role(self.hint_label, "muted")
        takes_content = QWidget()
        self.blocks_layout = QVBoxLayout(takes_content)
        self.blocks_layout.setContentsMargins(0, 0, 0, 0)
        self.blocks_layout.setSpacing(SPACING_M)
        self.blocks_layout.addWidget(self.hint_label)
        self.takes_section = CollapsibleSection(takes_content)
        self.similar_clips_table = SimilarClipsTable()
        self.similar_clips_section = CollapsibleSection(self.similar_clips_table)
        self.similar_clips_section.header_button.setChecked(False)  # folded: a fix, not the main view
        review_column = QWidget()
        column_layout = QVBoxLayout(review_column)
        column_layout.setSpacing(SPACING_M)
        column_layout.addWidget(self.takes_section)
        column_layout.addWidget(self.similar_clips_section)
        column_layout.addStretch()
        self.setWidgetResizable(True)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.setWidget(review_column)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_takes(self, dialog_label: str, clip_blocks: list[ClipBlock]) -> None:
        """Replace the blocks shown (the previous ones stop playing and go)."""
        self.clear()
        self._dialog_label = dialog_label
        for clip_block in clip_blocks:
            self.blocks_layout.addWidget(clip_block)
            self.clip_blocks.append(clip_block)
        self.retranslate()

    def set_similar_clips(self, similar_clips: list[SimilarClipRow]) -> None:
        """The clips close to the dialog that are not its takes (see SimilarClipsTable); open for a dialog without a
        take (they are its possible takes), folded otherwise."""
        self.similar_clips_table.set_similar_clips(similar_clips)
        self.similar_clips_section.header_button.setChecked(self._is_take_missing() and bool(similar_clips))
        self.retranslate()

    def _is_take_missing(self) -> bool:
        return bool(self._dialog_label) and not self.clip_blocks

    def clear(self) -> None:
        for clip_block in self.clip_blocks:
            clip_block.release()
            self.blocks_layout.removeWidget(clip_block)
            clip_block.deleteLater()
        self.clip_blocks = []
        self._dialog_label = ""
        self.similar_clips_table.set_similar_clips([])
        self.retranslate()

    def retranslate(self) -> None:
        if self._dialog_label:
            self.takes_section.set_title(
                self.tr("Takes of {0} ({1})").format(self._dialog_label, len(self.clip_blocks))
            )
        else:
            self.takes_section.set_title(self.tr("Takes (0)"))
        if not self._dialog_label:
            self.hint_label.setText(self.tr("Click a dialog to see and hear its takes"))
        elif not self.clip_blocks:
            self.hint_label.setText(self.tr("No take of this dialog in the rushes"))
        self.hint_label.setVisible(not self.clip_blocks)
        similar_count = self.similar_clips_table.rowCount()
        if self._is_take_missing():
            self.similar_clips_section.set_title(self.tr("Possible takes ({0})").format(similar_count))
        else:
            self.similar_clips_section.set_title(self.tr("Similar clips not linked here ({0})").format(similar_count))
