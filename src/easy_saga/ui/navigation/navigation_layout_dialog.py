"""View ▸ Customize tree…: where each element goes (tree, tab or hidden), all in one window.

Non-modal like the settings: a choice applies at once. The dialog only emits the new layout;
the main window applies and saves it.
"""

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.accessible_names import link_form_labels
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.theme import spacing
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.navigation.navigation_layout import (
    EPISODE_LEVEL,
    NAVIGATION_ELEMENTS,
    PROJECT_LEVEL,
    SCRIPT_LEVEL,
    NavigationLayout,
    Placement,
    get_element_title,
)

_LEVELS = (PROJECT_LEVEL, EPISODE_LEVEL, SCRIPT_LEVEL)


class NavigationLayoutDialog(QDialog):
    """One combo per element, grouped by level (project, episode, script), and a Reset button."""

    layout_chosen = Signal(object)  # NavigationLayout

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._layout = NavigationLayout()
        self.hint_label = build_hint_label()
        self.level_labels = {level: QLabel() for level in _LEVELS}
        self.element_labels: dict[str, QLabel] = {}
        self.placement_combos: dict[str, QComboBox] = {}
        form_layout = QFormLayout()
        for level in _LEVELS:
            form_layout.addRow(self.level_labels[level])
            for element in NAVIGATION_ELEMENTS:
                if element.level == level:
                    form_layout.addRow(*self._build_element_row(element.key, element.allowed))
        link_form_labels(form_layout)
        self.reset_button = QPushButton()
        self.reset_button.clicked.connect(lambda: self.layout_chosen.emit(NavigationLayout()))
        close_buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Close)
        close_buttons.addButton(self.reset_button, QDialogButtonBox.ButtonRole.ResetRole)
        close_buttons.rejected.connect(self.close)
        spacing.apply_form_spacing(form_layout)
        dialog_layout = QVBoxLayout(self)
        spacing.apply_dialog_margins(dialog_layout)
        dialog_layout.addWidget(self.hint_label)
        dialog_layout.addLayout(form_layout)
        dialog_layout.addWidget(close_buttons)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def set_layout(self, layout: NavigationLayout) -> None:
        """Show the current choices (without emitting)."""
        self._layout = layout
        for element_key, placement_combo in self.placement_combos.items():
            placement_combo.blockSignals(True)
            placement_combo.setCurrentIndex(placement_combo.findData(layout.get_placement(element_key).value))
            placement_combo.blockSignals(False)

    def retranslate(self) -> None:
        self.setWindowTitle(self.tr("Customize tree"))
        self.hint_label.setText(
            self.tr(
                "Choose where each element goes. You can also right-click the tree or a tab, or drag a tab to the tree."
            )
        )
        level_titles = {
            PROJECT_LEVEL: self.tr("Project"),
            EPISODE_LEVEL: self.tr("Each episode"),
            SCRIPT_LEVEL: self.tr("Script of each episode"),
        }
        for level, level_label in self.level_labels.items():
            level_label.setText(f"<b>{level_titles[level]}</b>")
        placement_names = {
            Placement.TREE.value: self.tr("Tree"),
            Placement.TAB.value: self.tr("Tab"),
            Placement.HIDDEN.value: self.tr("Hidden"),
        }
        for element_key, placement_combo in self.placement_combos.items():
            self.element_labels[element_key].setText(get_element_title(element_key))
            for item_index in range(placement_combo.count()):
                placement_combo.setItemText(item_index, placement_names[placement_combo.itemData(item_index)])
        self.reset_button.setText(self.tr("Reset tree"))

    def _build_element_row(self, element_key: str, allowed: tuple[Placement, ...]) -> tuple[QLabel, QComboBox]:
        placement_combo = QComboBox()
        for placement in allowed:
            placement_combo.addItem("", placement.value)
        placement_combo.activated.connect(lambda _index, key=element_key: self._on_placement_chosen(key))
        self.placement_combos[element_key] = placement_combo
        self.element_labels[element_key] = QLabel()
        return self.element_labels[element_key], placement_combo

    def _on_placement_chosen(self, element_key: str) -> None:
        chosen_placement = Placement(self.placement_combos[element_key].currentData())
        self.layout_chosen.emit(self._layout.with_placement(element_key, chosen_placement))
