"""The colors of the montage's tracks and folders: a swatch per color, and rows of them with Reset.

Shown in the Montage feature's Before tab (its Rushes and Sound design sections) and in Settings ▸ General ▸ Montage:
both read and save the same values (`montage_settings.py`), and `show_saved_colors` shows a change made in the other
place. A swatch opens the usual color menu (`ColorMenu`: a palette, then "Other color…"). A swatch may sit outside its
row (Rushes: each kind's swatch next to its check box); the row's Reset still covers it.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QToolButton, QWidget

from easy_saga.core.episode.montage.montage_plan import MontageColors
from easy_saga.ui.common.color_choice import ColorMenu
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon
from easy_saga.ui.common.montage_settings import read_montage_colors, save_montage_color
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S


class MontageColorSwatch(QToolButton):
    """One color of the montage (`color_name`: a field of `MontageColors`, "good_track"…), shown as a square; a click
    opens the color menu, and the color chosen is saved and shown."""

    color_changed = Signal()

    def __init__(self, color_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.color_name = color_name
        self.color_menu = ColorMenu(self)
        self.color_menu.color_chosen.connect(self._on_color_chosen)
        self.setMenu(self.color_menu)
        self.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        self.show_saved_color()

    def show_saved_color(self) -> None:
        color = getattr(read_montage_colors(), self.color_name)
        self.setIcon(build_color_swatch_icon(color))
        self.setToolTip(color)
        self.color_menu.current_color = color  # the system dialog opens on it

    def _on_color_chosen(self, chosen_color: str) -> None:
        save_montage_color(self.color_name, chosen_color)
        self.show_saved_color()
        self.color_changed.emit()


class MontageColorButtons(QWidget):
    """A row of labeled swatches, then Reset: the default colors of its swatches and of `other_swatches` (placed
    elsewhere by the owner) come back.

    Args:
        color_names: The fields of `MontageColors` shown on the row, in order ("sound_track", "sound_folder").
        other_swatches: Swatches of the same group shown elsewhere, reset and refreshed with the row.
    """

    colors_changed = Signal()  # any color of the row or of its other swatches

    def __init__(
        self,
        color_names: tuple[str, ...],
        other_swatches: tuple[MontageColorSwatch, ...] = (),
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.swatches = {color_name: MontageColorSwatch(color_name) for color_name in color_names}
        self.labels = {color_name: QLabel() for color_name in color_names}
        self._all_swatches = (*self.swatches.values(), *other_swatches)
        for swatch in self._all_swatches:
            swatch.color_changed.connect(self.colors_changed)
        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(self._on_reset_clicked)
        row_layout = QHBoxLayout(self)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(SPACING_S)
        for color_name, swatch in self.swatches.items():
            row_layout.addWidget(self.labels[color_name])
            row_layout.addWidget(swatch)
        row_layout.addWidget(self.reset_button)
        row_layout.addStretch(1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_saved_colors(self) -> None:
        """Show the colors as saved (they may have been changed in the other place)."""
        for swatch in self._all_swatches:
            swatch.show_saved_color()

    def retranslate(self) -> None:
        label_texts = {
            "good_track": self.tr("Good takes:"),
            "bad_track": self.tr("Bad takes:"),
            "improvisation_track": self.tr("Improvisations:"),
            "sound_track": self.tr("Tracks:"),
            "character_folder": self.tr("Folders:"),
            "sound_folder": self.tr("Folders:"),
        }
        for color_name, label in self.labels.items():
            label.setText(label_texts[color_name])
        for swatch in self._all_swatches:
            is_folder = swatch.color_name.endswith("_folder")
            swatch.color_menu.dialog_title = self.tr("Folder color") if is_folder else self.tr("Track color")
        self.reset_button.setText(self.tr("Reset"))
        self.reset_button.setToolTip(self.tr("Use the default colors again"))

    def _on_reset_clicked(self) -> None:
        default_colors = MontageColors()
        for swatch in self._all_swatches:
            save_montage_color(swatch.color_name, getattr(default_colors, swatch.color_name))
        self.show_saved_colors()
        self.colors_changed.emit()
