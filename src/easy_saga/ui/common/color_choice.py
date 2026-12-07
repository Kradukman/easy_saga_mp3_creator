"""Choose a color: a menu of color squares (one click), or the system color dialog. The one place for both.

`ColorMenu` is the palette of word processors: a grid of usual colors, then "Other color…" for the system
dialog. `ask_color` opens the system dialog directly (settings, where a precise color is wanted).
"""

from PySide6.QtCore import QSize, Signal
from PySide6.QtGui import QColor
from PySide6.QtWidgets import QColorDialog, QGridLayout, QMenu, QToolButton, QWidget, QWidgetAction

from easy_saga.ui.common.highlight_colors import build_color_swatch_icon
from easy_saga.ui.common.retranslation import follow_changes

_DEFAULT_COLOR = "#ffffff"
# Grays, then the usual bright and dark colors of word processors' palettes.
SWATCH_COLORS = (
    "#000000", "#434343", "#999999", "#ffffff", "#c00000", "#ff0000", "#ff9900", "#ffff00",
    "#00b050", "#92d050", "#00b0f0", "#0070c0", "#002060", "#7030a0", "#ff66cc", "#996633",
)  # fmt: skip
_COLUMN_COUNT = 8
_SWATCH_SIZE = 18


def ask_color(parent: QWidget, current_color: str, title: str) -> str | None:
    """The chosen color as "#rrggbb", None when cancelled; the dialog opens on `current_color` (white if none)."""
    chosen_color = QColorDialog.getColor(QColor(current_color or _DEFAULT_COLOR), parent, title)
    return chosen_color.name() if chosen_color.isValid() else None


class ColorMenu(QMenu):
    """Color squares (a click chooses one and closes the menu), then "Other color…" (the system dialog)."""

    color_chosen = Signal(str)  # "#rrggbb"

    def __init__(self, parent: QWidget) -> None:
        super().__init__(parent)
        self.dialog_title = ""  # the title of the system dialog ("Text color"…)
        self.current_color = ""  # where the system dialog opens
        self.swatch_buttons: dict[str, QToolButton] = {}
        swatch_grid = QWidget(self)
        grid_layout = QGridLayout(swatch_grid)
        grid_layout.setContentsMargins(6, 6, 6, 6)
        grid_layout.setSpacing(2)
        for color_index, swatch_color in enumerate(SWATCH_COLORS):
            swatch_button = QToolButton(autoRaise=True)
            swatch_button.setIcon(build_color_swatch_icon(swatch_color, _SWATCH_SIZE))
            swatch_button.setIconSize(QSize(_SWATCH_SIZE, _SWATCH_SIZE))
            swatch_button.setToolTip(swatch_color)
            swatch_button.clicked.connect(lambda _checked=False, color=swatch_color: self._choose(color))
            grid_layout.addWidget(swatch_button, color_index // _COLUMN_COUNT, color_index % _COLUMN_COUNT)
            self.swatch_buttons[swatch_color] = swatch_button
        grid_action = QWidgetAction(self)
        grid_action.setDefaultWidget(swatch_grid)
        self.addAction(grid_action)
        self.addSeparator()
        self.other_color_action = self.addAction("")
        self.other_color_action.triggered.connect(self._ask_other_color)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.other_color_action.setText(self.tr("Other color…"))
        color_names = (
            self.tr("Black"), self.tr("Dark grey"), self.tr("Grey"), self.tr("White"),
            self.tr("Dark red"), self.tr("Red"), self.tr("Orange"), self.tr("Yellow"),
            self.tr("Green"), self.tr("Light green"), self.tr("Light blue"), self.tr("Blue"),
            self.tr("Dark blue"), self.tr("Purple"), self.tr("Pink"), self.tr("Brown"),
        )  # fmt: skip
        for swatch_color, color_name in zip(SWATCH_COLORS, color_names, strict=True):
            self.swatch_buttons[swatch_color].setAccessibleName(color_name)

    def _choose(self, chosen_color: str) -> None:
        self.close()
        self.color_chosen.emit(chosen_color)

    def _ask_other_color(self) -> None:
        chosen_color = ask_color(self.parentWidget(), self.current_color, self.dialog_title)
        if chosen_color is not None:
            self.color_chosen.emit(chosen_color)
