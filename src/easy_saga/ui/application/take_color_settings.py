"""Settings ▸ General ▸ Take colors: the colors of the kinds of take, the same in every feature or each feature's own.

"Same take colors in every feature" checked (the default): one row of swatches, every kind, used by Rushes and the
Montage. Unchecked: a row per feature (`TakeColorFeature`: Rushes and Montage, every kind).
Each row has its Reset. The values live in `ui/common/take_colors.py`; a change made elsewhere (the Montage tab's
swatches) is shown at once.
"""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.color_swatch import ColorSwatch
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.take_colors import (
    TakeColorFeature,
    get_take_colors_notifier,
    list_feature_kinds,
    read_are_take_colors_shared,
    read_take_color,
    reset_take_colors,
    save_are_take_colors_shared,
    save_take_color,
)
from easy_saga.ui.common.take_kind_presentation import get_take_kind_name
from easy_saga.ui.common.theme.spacing import SPACING_S

_SWATCHES_PER_LINE = 3


class TakeColorSettings(QWidget):
    """The Same colors check box, then the shared row or a row per feature."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.shared_check_box = QCheckBox()
        self.shared_check_box.toggled.connect(save_are_take_colors_shared)
        self.rows = {feature: TakeColorRow(feature) for feature in (None, *TakeColorFeature)}
        settings_layout = QVBoxLayout(self)
        settings_layout.setContentsMargins(0, 0, 0, 0)
        settings_layout.setSpacing(SPACING_S)
        settings_layout.addWidget(self.shared_check_box)
        for row in self.rows.values():
            settings_layout.addWidget(row)
        self.show_saved_colors()
        get_take_colors_notifier().colors_changed.connect(self.show_saved_colors)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_saved_colors(self) -> None:
        """Sharing and the colors as saved; the shared row, or the features' rows."""
        is_shared = read_are_take_colors_shared()
        self.shared_check_box.blockSignals(True)
        self.shared_check_box.setChecked(is_shared)
        self.shared_check_box.blockSignals(False)
        for feature, row in self.rows.items():
            row.setVisible((feature is None) == is_shared)
            row.show_saved_colors()

    def retranslate(self) -> None:
        self.shared_check_box.setText(self.tr("Same take colors in every feature (Rushes, Edit and Mix)"))
        row_titles = {
            None: self.tr("Every feature:"),
            TakeColorFeature.RUSHES: self.tr("Rushes:"),
            TakeColorFeature.MONTAGE: self.tr("Edit and Mix:"),
        }
        for feature, row in self.rows.items():
            row.title_label.setText(row_titles[feature])


class TakeColorRow(QWidget):
    """A feature's take colors (None: the shared set): a named swatch per kind, then Reset."""

    def __init__(self, feature: TakeColorFeature | None, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.feature = feature
        self.title_label = QLabel()
        self.swatches = {take_kind: self._build_swatch(take_kind) for take_kind in list_feature_kinds(feature)}
        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(lambda: reset_take_colors(self.feature))
        swatches_layout = QGridLayout()
        swatches_layout.setSpacing(SPACING_S)
        for swatch_number, swatch in enumerate(self.swatches.values()):
            swatches_layout.addWidget(swatch, *divmod(swatch_number, _SWATCHES_PER_LINE))
        row_layout = QHBoxLayout(self)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(SPACING_S)
        row_layout.addWidget(self.title_label)
        row_layout.addLayout(swatches_layout)
        row_layout.addWidget(self.reset_button)
        row_layout.addStretch(1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def show_saved_colors(self) -> None:
        """Show the saved color on each swatch of the row."""
        for swatch in self.swatches.values():
            swatch.show_saved_color()

    def retranslate(self) -> None:
        for take_kind, swatch in self.swatches.items():
            swatch.setText(get_take_kind_name(take_kind))
            swatch.color_menu.dialog_title = self.tr("Take color")
        self.reset_button.setText(self.tr("Reset"))
        self.reset_button.setToolTip(self.tr("Use the default colors again"))

    def _build_swatch(self, take_kind: TakeKind) -> ColorSwatch:
        swatch = ColorSwatch(
            lambda: read_take_color(take_kind, self.feature),
            lambda color: save_take_color(take_kind, color, self.feature),
        )
        swatch.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)  # the kind's name beside
        return swatch
