"""Finish ▸ Tags: the tags of the finished episode's MP3, proposed from the project and written on demand.

The first time the episode's tags are shown, they are proposed (`episode_tags.prefill_tags`): the saga's (author,
album, year, genre, comment, cover) from the closest earlier episode that has tags, the episode's own from the
project (title, number, actors). "Fill the empty tags" proposes again, keeping what the user typed. Every change is
saved with the episode; the file changes only on "Write tags to the MP3".
"""

from collections.abc import Callable, Sequence
from dataclasses import dataclass, replace
from pathlib import Path

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QPixmap, QShowEvent
from PySide6.QtWidgets import (
    QFileDialog,
    QFormLayout,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.finish.episode_tags import EpisodeTags, fill_empty_tags, prefill_tags
from easy_saga.core.episode.finish.mp3_tags import is_taggable, write_mp3_tags
from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.theme.spacing import apply_form_spacing, apply_page_margins

_COVER_PREVIEW_SIZE = 96
_COMMENT_LINES = 4  # the comment's height; longer ones scroll
_LARGEST_EPISODE_NUMBER = 9999
_ACTORS_SEPARATOR = ","


@dataclass(frozen=True)
class TagContext:
    """What the project says about the episode, to propose its tags."""

    episode_title: str = ""
    episode_position: int = 0
    episode_count: int = 1
    earlier_episodes_tags: Sequence[EpisodeTags | None] = ()
    project_name: str = ""
    actors: Sequence[str] = ()


class TagsPage(DockableArea):
    """Finish ▸ Tags: the tags of the finished episode's MP3, proposed from the project and written on demand."""

    tags_changed = Signal(object)  # EpisodeTags: typed by the user or proposed

    def __init__(self, read_context: Callable[[], TagContext] = TagContext) -> None:
        super().__init__("finish.tags", has_title_bar=False)
        self.read_context = read_context
        self._tags: EpisodeTags | None = None
        self._audio_path: Path | None = None
        self._is_showing = False
        self._build_fields()
        self._build_layout()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_tags(self, tags: EpisodeTags | None) -> None:
        """The episode's saved tags (None: never seen, proposed when the page is shown)."""
        self._tags = tags
        self._show_tags()

    def get_tags(self) -> EpisodeTags | None:
        """The tags shown, or None before any."""
        return self._tags

    def set_audio_path(self, audio_path: Path | None) -> None:
        """The MP3 the tags are written to (None: none yet)."""
        self._audio_path = audio_path
        self.retranslate()

    def refresh_if_needed(self) -> None:
        """Shown: tags never seen are proposed."""
        if self._tags is None:
            self.propose_tags()

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self.refresh_if_needed()

    def propose_tags(self) -> None:
        """Fill the empty tags from the project and the earlier episodes (the typed ones are kept)."""
        context = self.read_context()
        proposed = prefill_tags(
            context.episode_title,
            context.episode_position,
            context.episode_count,
            context.earlier_episodes_tags,
            context.project_name,
            context.actors,
        )
        self._tags = fill_empty_tags(self._tags or EpisodeTags(), proposed)
        self._show_tags()
        self.tags_changed.emit(self._tags)

    def write_tags(self) -> None:
        """Write the tags into the MP3 (the status says how it went)."""
        if self._audio_path is None or self._tags is None:
            return
        try:
            write_mp3_tags(self._audio_path, self._tags)
        except OSError as error:
            self.status_label.setText(self.tr("The tags could not be written: {0}").format(error))
            return
        self.status_label.setText(self.tr("Tags written into {0}.").format(self._audio_path.name))

    # ----- Building -----------------------------------------------------------------------

    def _build_fields(self) -> None:
        self.title_field, self.artist_field, self.album_field = QLineEdit(), QLineEdit(), QLineEdit()
        self.year_field, self.genre_field, self.actors_field = QLineEdit(), QLineEdit(), QLineEdit()
        self.comment_field = QPlainTextEdit()
        self.comment_field.setTabChangesFocus(True)  # Tab leaves the field: no keyboard trap
        comment_height = self.comment_field.fontMetrics().lineSpacing() * _COMMENT_LINES
        self.comment_field.setMaximumHeight(comment_height + 2 * self.comment_field.frameWidth())
        self.track_number_field, self.track_total_field = QSpinBox(), QSpinBox()
        for spin_box in (self.track_number_field, self.track_total_field):
            spin_box.setRange(0, _LARGEST_EPISODE_NUMBER)
            spin_box.setSpecialValueText(" ")  # 0: no number
            spin_box.valueChanged.connect(self._on_field_edited)
        for line_field in self._list_line_fields():
            line_field.textEdited.connect(self._on_field_edited)
        self.comment_field.textChanged.connect(self._on_field_edited)
        self.cover_preview = QLabel()
        self.cover_preview.setFixedSize(_COVER_PREVIEW_SIZE, _COVER_PREVIEW_SIZE)
        self.cover_preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.cover_path_label = QLabel()
        self.cover_path_label.setWordWrap(True)
        self.choose_cover_button, self.remove_cover_button = QPushButton(), QPushButton()
        self.choose_cover_button.clicked.connect(self._choose_cover)
        self.remove_cover_button.clicked.connect(lambda: self._change_cover(""))
        self.propose_button, self.write_button = QPushButton(), QPushButton()
        self.propose_button.clicked.connect(self.propose_tags)
        self.write_button.clicked.connect(self.write_tags)
        self.status_label = build_hint_label()

    def _build_layout(self) -> None:
        self.form_layout = QFormLayout()
        apply_form_spacing(self.form_layout)
        track_row = QHBoxLayout()
        track_row.setSpacing(spacing.SPACING_S)
        track_row.addWidget(self.track_number_field)
        self.of_label = QLabel()
        track_row.addWidget(self.of_label)
        track_row.addWidget(self.track_total_field)
        track_row.addStretch(1)
        cover_row = QHBoxLayout()
        cover_row.setSpacing(spacing.SPACING_S)
        cover_row.addWidget(self.cover_preview)
        cover_row.addWidget(self.cover_path_label, stretch=1)
        cover_row.addWidget(self.choose_cover_button)
        cover_row.addWidget(self.remove_cover_button)
        rows = (
            self.title_field,
            self.artist_field,
            self.album_field,
            track_row,
            self.year_field,
            self.genre_field,
            self.actors_field,
            self.comment_field,
            cover_row,
        )
        self.field_labels = [QLabel() for _row in rows]
        for field_label, row_content in zip(self.field_labels, rows, strict=True):
            self.form_layout.addRow(field_label, row_content)
        link_form_labels(self.form_layout)
        button_row = QHBoxLayout()
        button_row.addWidget(self.propose_button)
        button_row.addStretch(1)
        button_row.addWidget(self.write_button)
        form_page = QWidget()
        page_layout = QVBoxLayout(form_page)
        apply_page_margins(page_layout)
        page_layout.addLayout(self.form_layout)
        page_layout.addLayout(button_row)
        page_layout.addWidget(self.status_label)
        page_layout.addStretch(1)
        scroll_area = QScrollArea()  # a low window scrolls the form instead of growing
        scroll_area.setWidgetResizable(True)
        scroll_area.setFrameShape(QFrame.Shape.NoFrame)
        scroll_area.setWidget(form_page)
        body_layout = QVBoxLayout(self.area_body)
        body_layout.setContentsMargins(0, 0, 0, 0)
        body_layout.addWidget(scroll_area)

    def _list_line_fields(self) -> tuple[QLineEdit, ...]:
        return (
            self.title_field,
            self.artist_field,
            self.album_field,
            self.year_field,
            self.genre_field,
            self.actors_field,
        )

    # ----- Showing and reading the fields -----------------------------------------------

    def _show_tags(self) -> None:
        tags = self._tags or EpisodeTags()
        self._is_showing = True
        for line_field, text in zip(
            self._list_line_fields(),
            (tags.title, tags.artist, tags.album, tags.year, tags.genre, f"{_ACTORS_SEPARATOR} ".join(tags.actors)),
            strict=True,
        ):
            line_field.setText(text)
        self.track_number_field.setValue(tags.track_number or 0)
        self.track_total_field.setValue(tags.track_total or 0)
        if self.comment_field.toPlainText() != tags.comment:
            self.comment_field.setPlainText(tags.comment)
        self._is_showing = False
        self._show_cover(tags.cover_path)

    def _read_fields(self) -> EpisodeTags:
        actors = tuple(actor.strip() for actor in self.actors_field.text().split(_ACTORS_SEPARATOR) if actor.strip())
        return EpisodeTags(
            title=self.title_field.text().strip(),
            artist=self.artist_field.text().strip(),
            album=self.album_field.text().strip(),
            track_number=self.track_number_field.value() or None,
            track_total=self.track_total_field.value() or None,
            year=self.year_field.text().strip(),
            genre=self.genre_field.text().strip(),
            actors=actors,
            comment=self.comment_field.toPlainText().strip(),
            cover_path=self._tags.cover_path if self._tags else "",
        )

    def _on_field_edited(self) -> None:
        if self._is_showing:
            return
        self._tags = self._read_fields()
        self.tags_changed.emit(self._tags)

    def _choose_cover(self) -> None:
        cover_path, _filter = QFileDialog.getOpenFileName(
            self, self.tr("Choose the cover"), "", self.tr("Pictures (*.jpg *.jpeg *.png)")
        )
        if cover_path:
            self._change_cover(cover_path)

    def _change_cover(self, cover_path: str) -> None:
        self._tags = replace(self._read_fields(), cover_path=cover_path)
        self._show_cover(cover_path)
        self.tags_changed.emit(self._tags)

    def _show_cover(self, cover_path: str) -> None:
        cover_picture = QPixmap(cover_path) if cover_path else QPixmap()
        if cover_picture.isNull():
            self.cover_preview.clear()
        else:
            self.cover_preview.setPixmap(
                cover_picture.scaled(
                    _COVER_PREVIEW_SIZE,
                    _COVER_PREVIEW_SIZE,
                    Qt.AspectRatioMode.KeepAspectRatio,
                    Qt.TransformationMode.SmoothTransformation,
                )
            )
        self.remove_cover_button.setEnabled(bool(cover_path))
        self.retranslate()

    def retranslate(self) -> None:
        label_texts = (
            self.tr("Title"),
            self.tr("Author"),
            self.tr("Album (the saga)"),
            self.tr("Episode"),
            self.tr("Year"),
            self.tr("Genre"),
            self.tr("Actors"),
            self.tr("Comment"),
            self.tr("Cover"),
        )
        for field_label, label_text in zip(self.field_labels, label_texts, strict=True):
            field_label.setText(label_text)
        self.of_label.setText(self.tr("of"))
        self.track_number_field.setAccessibleName(self.tr("Episode number"))
        self.track_total_field.setAccessibleName(self.tr("Number of episodes"))
        self.actors_field.setPlaceholderText(self.tr("Names separated by commas"))
        self.genre_field.setPlaceholderText(self.tr("Audio drama, Podcast…"))
        cover_path = self._tags.cover_path if self._tags else ""
        self.cover_path_label.setText(Path(cover_path).name if cover_path else self.tr("No cover"))
        self.cover_path_label.setToolTip(cover_path)
        self.cover_preview.setAccessibleName(self.tr("Cover"))
        self.choose_cover_button.setText(self.tr("Choose…"))
        self.choose_cover_button.setAccessibleName(self.tr("Choose the cover"))
        self.remove_cover_button.setText(self.tr("Remove"))
        self.remove_cover_button.setAccessibleName(self.tr("Remove the cover"))
        self.propose_button.setText(self.tr("Fill the empty tags"))
        self.propose_button.setToolTip(
            self.tr("From the project (title, number, actors) and the closest earlier episode with tags")
        )
        self.write_button.setText(self.tr("Write tags to the MP3"))
        can_write = self._audio_path is not None and is_taggable(self._audio_path) and self._audio_path.is_file()
        self.write_button.setEnabled(can_write)
        self.write_button.setToolTip(
            ""
            if can_write
            else self.tr("Choose the finished episode's MP3 file first (other formats have no tags here)")
        )
