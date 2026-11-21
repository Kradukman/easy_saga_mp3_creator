"""The takes of one dialog, in the Characters tab: its title, one clip block per take (in recording order), and
the clips similar to the dialog that are not its takes (folded)."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QScrollArea, QVBoxLayout, QWidget

from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M
from easy_saga.ui.common.theme.style_state import set_text_role
from easy_saga.ui.episode.rushes.characters.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.characters.similar_clips_table import SimilarClipsTable


class ClipTakesPanel(QWidget):
    """Lays the clip blocks out (the tab builds them); says when the chosen dialog has no take."""

    def __init__(self) -> None:
        super().__init__()
        self.clip_blocks: list[ClipBlock] = []
        self._dialog_label = ""
        self.title_label = QLabel()
        self.title_label.setWordWrap(True)
        set_text_role(self.title_label, "section")
        self.hint_label = QLabel()
        self.hint_label.setWordWrap(True)
        self.hint_label.setAlignment(Qt.AlignmentFlag.AlignCenter)
        set_text_role(self.hint_label, "muted")
        blocks_container = QWidget()
        self.blocks_layout = QVBoxLayout(blocks_container)
        self.blocks_layout.setContentsMargins(0, 0, 0, 0)
        self.blocks_layout.setSpacing(SPACING_M)
        self.blocks_layout.addStretch(1)
        self.scroll_area = QScrollArea()
        self.scroll_area.setWidgetResizable(True)
        self.scroll_area.setFrameShape(QScrollArea.Shape.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.scroll_area.setWidget(blocks_container)
        self.similar_clips_table = SimilarClipsTable()
        self.similar_clips_section = CollapsibleSection(self.similar_clips_table)
        self.similar_clips_section.header_button.setChecked(False)  # folded: a fix, not the main view
        panel_layout = QVBoxLayout(self)
        panel_layout.setContentsMargins(0, 0, 0, 0)
        panel_layout.addWidget(self.title_label)
        panel_layout.addWidget(self.hint_label)
        panel_layout.addWidget(self.scroll_area, stretch=1)
        panel_layout.addWidget(self.similar_clips_section)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_takes(self, dialog_label: str, clip_blocks: list[ClipBlock]) -> None:
        """Replace the blocks shown (the previous ones stop playing and go)."""
        self.clear()
        self._dialog_label = dialog_label
        for clip_block in clip_blocks:
            self.blocks_layout.insertWidget(len(self.clip_blocks), clip_block)  # before the stretch
            self.clip_blocks.append(clip_block)
        self.retranslate()

    def set_similar_clips(self, similar_clips: list[tuple[str, int, float, str, str]]) -> None:
        """The clips close to the dialog that are not its takes (see SimilarClipsTable)."""
        self.similar_clips_table.set_similar_clips(similar_clips)
        self.retranslate()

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
        self.title_label.setText(self.tr("Takes of {0}").format(self._dialog_label) if self._dialog_label else "")
        self.title_label.setVisible(bool(self._dialog_label))
        if not self._dialog_label:
            self.hint_label.setText(self.tr("Click a dialog to see and hear its takes"))
        elif not self.clip_blocks:
            self.hint_label.setText(self.tr("No take of this dialog in the rushes"))
        self.hint_label.setVisible(not self.clip_blocks)
        self.scroll_area.setVisible(bool(self.clip_blocks))
        similar_count = self.similar_clips_table.rowCount()
        self.similar_clips_section.set_title(self.tr("Similar clips not linked here ({0})").format(similar_count))
        self.similar_clips_section.setVisible(bool(self._dialog_label))
