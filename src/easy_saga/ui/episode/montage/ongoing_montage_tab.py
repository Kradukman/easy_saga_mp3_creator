"""The Montage feature's Ongoing tab: the work on an episode whose Reaper project is already being edited (to come).

For now it says what it will do (spec 03, "For ongoing project, analyse reaper project").
"""

from PySide6.QtWidgets import QLabel, QVBoxLayout

from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.hint_label import build_hint_label
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.spacing import apply_page_margins
from easy_saga.ui.common.theme.style_state import set_text_role


class OngoingMontageTab(DockableArea):
    """A title and what the tab will do."""

    def __init__(self) -> None:
        super().__init__("montage.ongoing", has_title_bar=False)
        self.title_label = QLabel()
        set_text_role(self.title_label, "title")
        self.explanation_label = build_hint_label()
        tab_layout = QVBoxLayout(self.area_body)
        apply_page_margins(tab_layout)
        tab_layout.addWidget(self.title_label)
        tab_layout.addWidget(self.explanation_label)
        tab_layout.addStretch(1)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def retranslate(self) -> None:
        self.title_label.setText(self.tr("Ongoing montage"))
        self.explanation_label.setText(
            self.tr(
                "To come: open the Reaper project of an episode being edited, to tidy it (gather each character's "
                "good takes, remove the empty tracks) and find its scenes and ambiances."
            )
        )
