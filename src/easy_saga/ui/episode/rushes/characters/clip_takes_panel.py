"""The right column of Rushes ▸ Characters, like Script ▸ Characters' review column: folding sections in a framed,
scrollable column. "Takes of …" holds one clip block per take of the chosen dialogs (in recording order);
"Similar clips not linked here" (folded) the clips close to it that are not its takes. A dialog without a take opens
that section as "Possible takes": listen, then Link here."""

from collections.abc import Callable
from dataclasses import dataclass

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QLabel, QPushButton, QScrollArea, QVBoxLayout, QWidget

from easy_saga.ui.common.collapsible_section import CollapsibleSection
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M
from easy_saga.ui.episode.rushes.clip_block import ClipBlock
from easy_saga.ui.episode.rushes.characters.similar_clips_table import SimilarClipRow, SimilarClipsTable


TAKES_PER_STEP = 20  # a take's block costs about 6 ms: a whole script selected must stay instant
DIALOGS_PER_STEP = 60

ClipBlockBuilder = Callable[[str, int], ClipBlock | None]  # (rush path, row); None: the rush is not there


@dataclass(frozen=True)
class DialogTakes:
    """A chosen dialog and its takes (rush path, row), in recording order."""

    label: str
    clips: tuple[tuple[str, int], ...]


class ClipTakesPanel(QScrollArea):
    """Lays the clip blocks out; says when no dialog is chosen or it has no take. Several dialogs: each has a heading,
    and they are shown a few at a time (Show more)."""

    def __init__(self, build_clip_block: ClipBlockBuilder) -> None:
        super().__init__()
        self._build_clip_block = build_clip_block
        self.clip_blocks: list[ClipBlock] = []
        self._dialogs: list[DialogTakes] = []
        self._shown_count = 0  # of these dialogs
        self._dialog_headings: list[QLabel] = []
        self.hint_label = build_hint_label()
        self.more_button = QPushButton()
        self.more_button.clicked.connect(self._show_more)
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

    def show_takes(self, dialogs: list[DialogTakes]) -> None:
        """Replace the blocks shown (the previous ones stop playing and go). The same dialogs: as many stay shown."""
        previous_labels = [dialog.label for dialog in self._dialogs]
        is_same = [dialog.label for dialog in dialogs] == previous_labels
        smallest_count = self._shown_count if is_same else 0
        self.clear()
        self._dialogs = dialogs
        while self._shown_count < min(smallest_count, len(dialogs)):
            self._show_next_dialogs()
        if not self._shown_count:
            self._show_next_dialogs()
        self.retranslate()

    def set_similar_clips(self, similar_clips: list[SimilarClipRow]) -> None:
        """The clips close to the dialog that are not its takes (see SimilarClipsTable); open for a dialog without a
        take (they are its possible takes), folded otherwise; not shown for several dialogs."""
        self.similar_clips_section.setVisible(len(self._dialogs) <= 1)
        self.similar_clips_table.set_similar_clips(similar_clips)
        self.similar_clips_section.header_button.setChecked(self._is_take_missing() and bool(similar_clips))
        self.retranslate()

    def _show_more(self) -> None:
        self._show_next_dialogs()
        self.retranslate()

    def _show_next_dialogs(self) -> None:
        """The next dialogs, with their takes: whole dialogs, until there are enough."""
        first_block_count, first_shown_count = len(self.clip_blocks), self._shown_count
        while (
            self._shown_count < len(self._dialogs)
            and len(self.clip_blocks) - first_block_count < TAKES_PER_STEP
            and self._shown_count - first_shown_count < DIALOGS_PER_STEP
        ):
            self._show_dialog(self._dialogs[self._shown_count])
            self._shown_count += 1
        self.blocks_layout.addWidget(self.more_button)  # after the last one

    def _show_dialog(self, dialog: DialogTakes) -> None:
        if len(self._dialogs) > 1:
            heading = build_hint_label()
            self._dialog_headings.append(heading)
            self.blocks_layout.addWidget(heading)
        for rush_path, row in dialog.clips:
            clip_block = self._build_clip_block(rush_path, row)
            if clip_block is not None:
                self.blocks_layout.addWidget(clip_block)
                self.clip_blocks.append(clip_block)

    def _is_take_missing(self) -> bool:
        return bool(self._dialogs) and not any(dialog.clips for dialog in self._dialogs)

    def clear(self) -> None:
        for clip_block in self.clip_blocks:
            clip_block.release()
        for shown_widget in (*self.clip_blocks, *self._dialog_headings):
            self.blocks_layout.removeWidget(shown_widget)
            shown_widget.hide()
            shown_widget.deleteLater()
        self.clip_blocks, self._dialog_headings = [], []
        self._dialogs, self._shown_count = [], 0
        self.similar_clips_table.set_similar_clips([])
        self.retranslate()

    def retranslate(self) -> None:
        take_count = sum(len(dialog.clips) for dialog in self._dialogs)
        if not self._dialogs:
            self.takes_section.set_title(self.tr("Takes (0)"))
            self.hint_label.setText(self.tr("Click a dialog to see and hear its takes"))
        elif len(self._dialogs) == 1:
            self.takes_section.set_title(self.tr("Takes of {0} ({1})").format(self._dialogs[0].label, take_count))
            self.hint_label.setText(self.tr("No take of this dialog in the rushes"))
        else:
            self.takes_section.set_title(self.tr("Takes of {0} dialogs ({1})").format(len(self._dialogs), take_count))
        self.hint_label.setVisible(len(self._dialogs) <= 1 and not self.clip_blocks)
        for heading, dialog in zip(self._dialog_headings, self._dialogs):
            heading.setText(dialog.label if dialog.clips else self.tr("{0} (no take)").format(dialog.label))
        hidden_count = len(self._dialogs) - self._shown_count
        self.more_button.setText(self.tr("Show more dialogs ({0})").format(hidden_count))
        self.more_button.setVisible(hidden_count > 0)
        similar_count = self.similar_clips_table.count_shown()
        if self._is_take_missing():
            self.similar_clips_section.set_title(self.tr("Possible takes ({0})").format(similar_count))
        else:
            self.similar_clips_section.set_title(self.tr("Similar clips not linked here ({0})").format(similar_count))
