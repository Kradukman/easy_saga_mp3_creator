"""The kind filter of Rushes ▸ Takes: a button whose menu ticks the kinds shown (several at once).

The button sums up the choice ("Kinds: All", "Kinds: Good take, Bad take", "Kinds: 5 of 7", "Kinds: None"). Its
menu: Select all, Deselect all, then one entry per kind and "No kind". A click on a kind ticks or unticks it and the
menu stays open (Select all and Deselect all too), so several kinds are chosen in one go; a click outside closes it.
"""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QMouseEvent
from PySide6.QtWidgets import QCheckBox, QMenu, QPushButton, QWidget, QWidgetAction

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.take_colors import get_take_colors_notifier
from easy_saga.ui.common.take_kind_presentation import get_take_kind_icon
from easy_saga.ui.common.theme.spacing import SPACING_S

_LISTED_NAMES = 2  # up to this many kinds are named on the button; more: "5 of 7"


class KindFilterButton(QPushButton):
    """The kind filter of Rushes ▸ Takes: a button whose menu ticks the kinds shown."""

    shown_kinds_changed = Signal(set)  # set[TakeKind | None]: None for the clips with no kind

    def __init__(
        self,
        kinds: tuple[TakeKind | None, ...],
        get_kind_text: Callable[[TakeKind | None], str],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self._get_kind_text = get_kind_text
        self.kind_menu = _StayOpenMenu(self)
        self.select_all_action = self.kind_menu.addAction("")
        self.select_all_action.triggered.connect(lambda: self.set_shown_kinds(set(kinds), is_users_choice=True))
        self.deselect_all_action = self.kind_menu.addAction("")
        self.deselect_all_action.triggered.connect(lambda: self.set_shown_kinds(set(), is_users_choice=True))
        self.kind_menu.addSeparator()
        # Check boxes in the menu (not checkable actions: a menu draws an action's icon in place of its check mark).
        self.kind_check_boxes: dict[TakeKind | None, QCheckBox] = {}
        for take_kind in kinds:
            kind_check_box = QCheckBox()
            kind_check_box.setChecked(True)
            kind_check_box.setContentsMargins(SPACING_S, 0, SPACING_S, 0)
            kind_check_box.toggled.connect(lambda _checked: self._on_kinds_ticked())
            kind_entry = QWidgetAction(self.kind_menu)
            kind_entry.setDefaultWidget(kind_check_box)
            self.kind_menu.addAction(kind_entry)
            self.kind_check_boxes[take_kind] = kind_check_box
        self.setMenu(self.kind_menu)
        self._show_kind_colors()
        get_take_colors_notifier().colors_changed.connect(self._show_kind_colors)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_shown_kinds(self) -> set[TakeKind | None]:
        """The kinds ticked (None: the clips with no kind)."""
        return {take_kind for take_kind, check_box in self.kind_check_boxes.items() if check_box.isChecked()}

    def set_shown_kinds(self, shown_kinds: set[TakeKind | None], is_users_choice: bool = True) -> None:
        """Tick these kinds only; `shown_kinds_changed` once (not when `is_users_choice` is False: set up)."""
        for take_kind, kind_check_box in self.kind_check_boxes.items():
            kind_check_box.blockSignals(True)
            kind_check_box.setChecked(take_kind in shown_kinds)
            kind_check_box.blockSignals(False)
        self._show_summary()
        if is_users_choice:
            self.shown_kinds_changed.emit(self.get_shown_kinds())

    def retranslate(self) -> None:
        self.select_all_action.setText(self.tr("Select all"))
        self.deselect_all_action.setText(self.tr("Deselect all"))
        for take_kind, kind_check_box in self.kind_check_boxes.items():
            kind_check_box.setText(self._get_kind_text(take_kind))
        self._show_summary()

    def _show_kind_colors(self) -> None:
        """Each kind's dot, in its color (again after the user changes the take colors)."""
        for take_kind, kind_check_box in self.kind_check_boxes.items():
            kind_check_box.setIcon(get_take_kind_icon(take_kind))

    def _on_kinds_ticked(self) -> None:
        self._show_summary()
        self.shown_kinds_changed.emit(self.get_shown_kinds())

    def _show_summary(self) -> None:
        shown_kinds = [take_kind for take_kind, check_box in self.kind_check_boxes.items() if check_box.isChecked()]
        if len(shown_kinds) == len(self.kind_check_boxes):
            self.setText(self.tr("Kinds: All"))
        elif not shown_kinds:
            self.setText(self.tr("Kinds: None"))
        elif len(shown_kinds) <= _LISTED_NAMES:
            self.setText(self.tr("Kinds: {0}").format(", ".join(map(self._get_kind_text, shown_kinds))))
        else:
            self.setText(self.tr("Kinds: {0} of {1}").format(len(shown_kinds), len(self.kind_check_boxes)))


class _StayOpenMenu(QMenu):
    """A click on Select all or Deselect all acts without closing the menu (the kinds' check boxes never close it)."""

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        clicked_action = self.actionAt(event.position().toPoint())
        if clicked_action is not None and not clicked_action.isSeparator() and clicked_action.isEnabled():
            clicked_action.trigger()
            return
        super().mouseReleaseEvent(event)
