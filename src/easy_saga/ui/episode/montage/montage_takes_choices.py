"""Edit and Mix ▸ Before ▸ Rushes: which clips go in the montage and how each character's takes are laid out.

Two rows of kinds, each a check box with its color next to it: the takes (Good, Bad, Improvisation) and the other
clips (Not a take, Outtakes, Bloopers), these placed only with a track per rush (else disabled). Then the layout:
a folder per kind, colored clips on plain tracks, or a track per rush. Everything is remembered
(`montage_settings.py`); the tab builds the montage from `is_kind_included` and `get_takes_layout`.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QButtonGroup, QCheckBox, QHBoxLayout, QLabel, QRadioButton, QVBoxLayout, QWidget

from easy_saga.core.episode.montage.montage_model import TakesLayout
from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.montage_color_buttons import MontageColorSwatch
from easy_saga.ui.common.montage_settings import (
    MONTAGE_COLOR_NAMES_BY_KIND,
    read_is_take_kind_included,
    read_takes_layout,
    save_is_take_kind_included,
    save_takes_layout,
)
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_M, SPACING_XS

_TAKE_KINDS = (TakeKind.GOOD, TakeKind.BAD, TakeKind.IMPROVISATION)
_OTHER_KINDS = (TakeKind.NOT_A_TAKE, TakeKind.OUTTAKE, TakeKind.BLOOPER)  # only with a track per rush


class MontageTakesChoices(QWidget):
    """The kinds of clip placed (each with its color) and the takes' layout."""

    choices_changed = Signal()  # a kind checked or unchecked, another layout

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.kind_check_boxes = {
            take_kind: self._build_kind_check_box(take_kind) for take_kind in MONTAGE_COLOR_NAMES_BY_KIND
        }
        self.kind_swatches = {
            take_kind: MontageColorSwatch(color_name) for take_kind, color_name in MONTAGE_COLOR_NAMES_BY_KIND.items()
        }
        self.other_clips_label = QLabel()
        self.takes_layout_label = QLabel()
        self.layout_radios = {takes_layout: QRadioButton() for takes_layout in TakesLayout}
        self.takes_layout_group = QButtonGroup(self)
        choices_layout = QVBoxLayout(self)
        choices_layout.setContentsMargins(0, 0, 0, 0)
        choices_layout.addLayout(self._build_kinds_row(_TAKE_KINDS))
        choices_layout.addLayout(self._build_kinds_row(_OTHER_KINDS, self.other_clips_label))
        choices_layout.addLayout(self._build_layout_row())
        self.show_saved_choices()
        self.takes_layout_group.buttonToggled.connect(self._on_takes_layout_toggled)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def is_kind_included(self, take_kind: TakeKind) -> bool:
        """Whether the clips of this kind are placed (the other kinds only with a track per rush)."""
        is_possible = take_kind in _TAKE_KINDS or self.get_takes_layout() == TakesLayout.TRACK_PER_RUSH
        return is_possible and self.kind_check_boxes[take_kind].isChecked()

    def get_takes_layout(self) -> TakesLayout:
        """The layout whose radio is checked."""
        for takes_layout, radio in self.layout_radios.items():
            if radio.isChecked():
                return takes_layout
        return TakesLayout.FOLDER_PER_KIND

    def show_saved_choices(self) -> None:
        """The kinds and the layout as saved (another episode's tab may have changed them), without announcing it."""
        for take_kind, check_box in self.kind_check_boxes.items():
            check_box.blockSignals(True)
            check_box.setChecked(read_is_take_kind_included(take_kind))
            check_box.blockSignals(False)
        self.takes_layout_group.blockSignals(True)
        self.layout_radios[read_takes_layout()].setChecked(True)
        self.takes_layout_group.blockSignals(False)
        self._enable_other_kinds()

    def retranslate(self) -> None:
        check_box_texts = {
            TakeKind.GOOD: self.tr("Good takes"),
            TakeKind.BAD: self.tr("Bad takes"),
            TakeKind.IMPROVISATION: self.tr("Improvisations"),
            TakeKind.NOT_A_TAKE: self.tr("Not a take"),
            TakeKind.OUTTAKE: self.tr("Outtakes"),
            TakeKind.BLOOPER: self.tr("Bloopers"),
        }
        for take_kind, check_box in self.kind_check_boxes.items():
            check_box.setText(check_box_texts[take_kind])
            self.kind_swatches[take_kind].setAccessibleName(
                self.tr("Color of the {0}").format(check_box_texts[take_kind])
            )
        self.other_clips_label.setText(self.tr("Also:"))
        self.other_clips_label.setToolTip(self.tr("Only with a track per rush"))
        self.takes_layout_label.setText(self.tr("Takes:"))
        self.layout_radios[TakesLayout.FOLDER_PER_KIND].setText(self.tr("A folder per kind"))
        self.layout_radios[TakesLayout.COLORED_CLIPS].setText(self.tr("Colored clips"))
        self.layout_radios[TakesLayout.COLORED_CLIPS].setToolTip(
            self.tr('Tracks "Joe 1", "Joe 2"… in the character\'s folder; each clip has its kind\'s color and name.')
        )
        self.layout_radios[TakesLayout.TRACK_PER_RUSH].setText(self.tr("A track per rush"))
        self.layout_radios[TakesLayout.TRACK_PER_RUSH].setToolTip(
            self.tr(
                "A track per rush in each character's folder (two characters on one rush: a track in each folder), "
                "every clip at its time in the rush, with its kind's color and name."
            )
        )

    def _build_kind_check_box(self, take_kind: TakeKind) -> QCheckBox:
        check_box = QCheckBox()
        check_box.toggled.connect(lambda is_checked: self._on_kind_toggled(take_kind, is_checked))
        return check_box

    def _build_kinds_row(self, take_kinds: tuple[TakeKind, ...], row_label: QLabel | None = None) -> QHBoxLayout:
        """The kinds' check boxes, each with its color next to it."""
        row_layout = QHBoxLayout()
        row_layout.setSpacing(SPACING_M)
        if row_label is not None:
            row_layout.addWidget(row_label)
        for take_kind in take_kinds:
            kind_layout = QHBoxLayout()
            kind_layout.setSpacing(SPACING_XS)
            kind_layout.addWidget(self.kind_check_boxes[take_kind])
            kind_layout.addWidget(self.kind_swatches[take_kind])
            row_layout.addLayout(kind_layout)
        row_layout.addStretch(1)
        return row_layout

    def _build_layout_row(self) -> QHBoxLayout:
        row_layout = QHBoxLayout()
        row_layout.setSpacing(SPACING_M)
        row_layout.addWidget(self.takes_layout_label)
        for radio in self.layout_radios.values():
            self.takes_layout_group.addButton(radio)
            row_layout.addWidget(radio)
        row_layout.addStretch(1)
        return row_layout

    def _enable_other_kinds(self) -> None:
        """Not a take, Outtakes and Bloopers can be placed only on a track per rush (the others place dialogs)."""
        is_track_per_rush = self.get_takes_layout() == TakesLayout.TRACK_PER_RUSH
        for take_kind in _OTHER_KINDS:
            self.kind_check_boxes[take_kind].setEnabled(is_track_per_rush)

    def _on_kind_toggled(self, take_kind: TakeKind, is_checked: bool) -> None:
        save_is_take_kind_included(take_kind, is_checked)
        self.choices_changed.emit()

    def _on_takes_layout_toggled(self, _radio: QRadioButton, is_checked: bool) -> None:
        if is_checked:  # the radio unchecked at the same time says nothing
            save_takes_layout(self.get_takes_layout())
            self._enable_other_kinds()
            self.choices_changed.emit()
