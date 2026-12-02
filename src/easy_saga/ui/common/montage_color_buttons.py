"""The colors of one group of the montage's tracks (the characters, or the sound design): Tracks, Folders and Reset.

Shown in the Montage tab (its Rushes and Sound design sections) and in Settings ▸ General ▸ Montage: both read and save
the same values (`montage_settings.py`), and `show_saved_colors` shows a change made in the other place. A swatch opens
the usual color menu (`ColorMenu`: a palette, then "Other color…").
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import QHBoxLayout, QLabel, QPushButton, QToolButton, QWidget

from easy_saga.core.episode.montage.montage_plan import MontageColors
from easy_saga.ui.common.color_choice import ColorMenu
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon
from easy_saga.ui.common.montage_settings import read_montage_colors, save_montage_color
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import SPACING_S


class MontageColorButtons(QWidget):
    """A track color and a folder color of the montage, each a swatch with its color menu, and Reset (the defaults).

    Args:
        track_color_name: The field of `MontageColors` the Tracks swatch sets ("character_track", "sound_track").
        folder_color_name: The field the Folders swatch sets ("character_folder", "sound_folder").
    """

    colors_changed = Signal()

    def __init__(self, track_color_name: str, folder_color_name: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._track_color_name = track_color_name
        self._folder_color_name = folder_color_name
        self.tracks_label, self.folders_label = QLabel(), QLabel()
        self.track_button, self.track_menu = self._build_swatch(track_color_name)
        self.folder_button, self.folder_menu = self._build_swatch(folder_color_name)
        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(self._on_reset_clicked)
        row_layout = QHBoxLayout(self)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(SPACING_S)
        for widget in (self.tracks_label, self.track_button, self.folders_label, self.folder_button, self.reset_button):
            row_layout.addWidget(widget)
        row_layout.addStretch(1)
        self.show_saved_colors()
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_saved_colors(self) -> None:
        """Show the colors as saved (they may have been changed in the other place)."""
        colors = read_montage_colors()
        for button, menu, color_name in (
            (self.track_button, self.track_menu, self._track_color_name),
            (self.folder_button, self.folder_menu, self._folder_color_name),
        ):
            color = getattr(colors, color_name)
            button.setIcon(build_color_swatch_icon(color))
            button.setToolTip(color)
            menu.current_color = color  # the system dialog opens on it

    def retranslate(self) -> None:
        self.tracks_label.setText(self.tr("Tracks:"))
        self.folders_label.setText(self.tr("Folders:"))
        self.reset_button.setText(self.tr("Reset"))
        self.reset_button.setToolTip(self.tr("Use the default colors again"))
        self.track_menu.dialog_title = self.tr("Track color")
        self.folder_menu.dialog_title = self.tr("Folder color")

    def _build_swatch(self, color_name: str) -> tuple[QToolButton, ColorMenu]:
        """A swatch that opens the color menu; the color chosen is saved and shown."""
        swatch_button = QToolButton()
        color_menu = ColorMenu(self)
        color_menu.color_chosen.connect(lambda chosen_color: self._on_color_chosen(color_name, chosen_color))
        swatch_button.setMenu(color_menu)
        swatch_button.setPopupMode(QToolButton.ToolButtonPopupMode.InstantPopup)
        return swatch_button, color_menu

    def _on_color_chosen(self, color_name: str, chosen_color: str) -> None:
        save_montage_color(color_name, chosen_color)
        self.show_saved_colors()
        self.colors_changed.emit()

    def _on_reset_clicked(self) -> None:
        default_colors = MontageColors()
        for color_name in (self._track_color_name, self._folder_color_name):
            save_montage_color(color_name, getattr(default_colors, color_name))
        self.show_saved_colors()
        self.colors_changed.emit()
