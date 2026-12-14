"""Settings ▸ Highlight: the colors given to the characters selected in a Script tab.

Selection 1 takes the first color, selection 2 the second, and so on; a character with its own
color (chosen from its square in the Script navigator) keeps it. The user changes a color by
clicking its square, removes one, adds more, or goes back to the 10 defaults.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QGridLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QScrollArea,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.core.episode.script.character_highlight import DEFAULT_SLOT_COLORS
from easy_saga.ui.common.accessible_names import name_icon_button
from easy_saga.ui.common.color_choice import ask_color
from easy_saga.ui.common.highlight_colors import build_color_swatch_icon, load_slot_colors
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme import spacing


class HighlightColorsPage(QWidget):
    """One row per selection slot: its number, its color square, a remove button."""

    slot_colors_changed = Signal(list)  # the new slot colors, slot 1 first

    def __init__(self) -> None:
        super().__init__()
        self._slot_colors = load_slot_colors()
        self.explanation_label = QLabel()
        self.explanation_label.setWordWrap(True)
        self._rows_widget = QWidget()
        self._rows_layout = QGridLayout(self._rows_widget)
        rows_scroll_area = QScrollArea()
        rows_scroll_area.setWidgetResizable(True)
        rows_scroll_area.setWidget(self._rows_widget)
        self.add_button = QPushButton()
        self.add_button.clicked.connect(self._on_add_clicked)
        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(self._on_reset_clicked)

        buttons_layout = QHBoxLayout()
        buttons_layout.addWidget(self.add_button)
        buttons_layout.addWidget(self.reset_button)
        buttons_layout.addStretch()
        page_layout = QVBoxLayout(self)
        spacing.apply_page_margins(page_layout)
        page_layout.addWidget(self.explanation_label)
        page_layout.addWidget(rows_scroll_area, stretch=1)
        page_layout.addLayout(buttons_layout)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_slot_colors(self) -> list[str]:
        """The colors chosen for the highlight slots."""
        return list(self._slot_colors)

    def retranslate(self) -> None:
        self.explanation_label.setText(
            self.tr(
                "Characters selected in the Script navigator take these colors in the order they are selected. "
                "A character given its own color keeps it."
            )
        )
        self.add_button.setText(self.tr("Add a color"))
        self.reset_button.setText(self.tr("Reset to defaults"))
        self._rebuild_rows()

    def set_slot_color(self, slot_index: int, color: str) -> None:
        """Change one slot's color (what a click on its square does, after the color dialog)."""
        self._slot_colors[slot_index] = color
        self._apply_change()

    def remove_slot(self, slot_index: int) -> None:
        """Remove a slot; the last one stays, so selected characters always get a color."""
        if len(self._slot_colors) > 1:
            del self._slot_colors[slot_index]
            self._apply_change()

    def _rebuild_rows(self) -> None:
        """A few rows: rebuilt at each change, simpler than updating them one by one."""
        while self._rows_layout.count():
            self._rows_layout.takeAt(0).widget().deleteLater()
        for slot_index, slot_color in enumerate(self._slot_colors):
            self._add_row(slot_index, slot_color)
        self._rows_layout.setColumnStretch(3, 1)
        self._rows_layout.setRowStretch(len(self._slot_colors), 1)

    def _add_row(self, slot_index: int, slot_color: str) -> None:
        slot_label = QLabel(self.tr("Selection {0}").format(slot_index + 1))
        swatch_button = QToolButton()
        swatch_button.setIcon(build_color_swatch_icon(slot_color, 20))
        name_icon_button(swatch_button, self.tr("Change the color of selection {0}").format(slot_index + 1))
        swatch_button.clicked.connect(lambda: self._choose_slot_color(slot_index))
        remove_button = QToolButton()
        remove_button.setText("−")
        remove_button.setToolTip(self.tr("Remove this color"))
        remove_button.setEnabled(len(self._slot_colors) > 1)
        remove_button.clicked.connect(lambda: self.remove_slot(slot_index))
        self._rows_layout.addWidget(slot_label, slot_index, 0)
        self._rows_layout.addWidget(swatch_button, slot_index, 1)
        self._rows_layout.addWidget(remove_button, slot_index, 2)

    def _choose_slot_color(self, slot_index: int) -> None:
        chosen_color = ask_color(self, self._slot_colors[slot_index], self.tr("Highlight color"))
        if chosen_color is not None:
            self.set_slot_color(slot_index, chosen_color)

    def _on_add_clicked(self) -> None:
        """The new slot takes the first default color not used yet (a light color, readable)."""
        unused_defaults = [color for color in DEFAULT_SLOT_COLORS if color not in self._slot_colors]
        self._slot_colors.append(unused_defaults[0] if unused_defaults else DEFAULT_SLOT_COLORS[0])
        self._apply_change()

    def _on_reset_clicked(self) -> None:
        self._slot_colors = list(DEFAULT_SLOT_COLORS)
        self._apply_change()

    def _apply_change(self) -> None:
        self._rebuild_rows()
        self.slot_colors_changed.emit(list(self._slot_colors))
