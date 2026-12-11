"""Which kinds of non-spoken lines the finished episode's SRT holds: Character sounds, Sound design, Indications.

The dialogs are always in it. Remembered on this computer for every episode (QSettings `finish/show_<kind>`):
character sounds and sound design on at first (subtitles for deaf and hard-of-hearing listeners), indications
(staging: "Karen se hâte dans le couloir") off.
"""

from PySide6.QtCore import QSettings, Signal
from PySide6.QtWidgets import QCheckBox, QLabel, QWidget

from easy_saga.core.episode.finish.finish_script_items import SubtitleKind
from easy_saga.ui.common.flow_layout import FlowLayout
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing

_SETTING_PREFIX = "finish/show_"
_SHOWN_AT_FIRST = {SubtitleKind.CHARACTER_SOUND: True, SubtitleKind.SOUND_DESIGN: True, SubtitleKind.INDICATION: False}


def read_shown_kinds() -> frozenset[SubtitleKind]:
    """The kinds the SRT holds (the dialogs always)."""
    settings = QSettings()
    shown = {SubtitleKind.DIALOG}
    for kind, is_shown_at_first in _SHOWN_AT_FIRST.items():
        if settings.value(f"{_SETTING_PREFIX}{kind.value}", is_shown_at_first, type=bool):
            shown.add(kind)
    return frozenset(shown)


class SubtitleKindChoices(QWidget):
    """Which kinds of non-spoken lines the SRT holds: one check box per kind, saved."""

    kinds_changed = Signal(object)  # frozenset[SubtitleKind]

    def __init__(self) -> None:
        super().__init__()
        self.title_label = QLabel()
        self.check_boxes = {kind: QCheckBox() for kind in _SHOWN_AT_FIRST}
        shown_kinds = read_shown_kinds()
        choices_layout = FlowLayout(self, spacing.SPACING_M, spacing.SPACING_XS)  # wraps when narrow
        choices_layout.addWidget(self.title_label)
        for kind, check_box in self.check_boxes.items():
            check_box.setChecked(kind in shown_kinds)
            check_box.toggled.connect(lambda is_checked, kind=kind: self._save_choice(kind, is_checked))
            choices_layout.addWidget(check_box)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("In the SRT, with the dialogs:"))
        self.check_boxes[SubtitleKind.CHARACTER_SOUND].setText(self.tr("Character sounds"))
        self.check_boxes[SubtitleKind.CHARACTER_SOUND].setToolTip(
            self.tr('A character who only makes a sound: "Ossatueur: (Cri de victoire)"')
        )
        self.check_boxes[SubtitleKind.SOUND_DESIGN].setText(self.tr("Sound design"))
        self.check_boxes[SubtitleKind.SOUND_DESIGN].setToolTip(self.tr('Sounds, music, places: "(explosion sourde)"'))
        self.check_boxes[SubtitleKind.INDICATION].setText(self.tr("Indications"))
        self.check_boxes[SubtitleKind.INDICATION].setToolTip(
            self.tr("Directions outside the speeches (staging, actions)")
        )

    def _save_choice(self, kind: SubtitleKind, is_checked: bool) -> None:
        QSettings().setValue(f"{_SETTING_PREFIX}{kind.value}", is_checked)
        self.kinds_changed.emit(read_shown_kinds())
