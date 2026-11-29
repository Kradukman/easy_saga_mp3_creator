"""The kind filter of Rushes ▸ Takes: a button whose menu ticks the kinds shown (several at once).

The button sums up the choice ("Kinds: All", "Kinds: Good take, Bad take", "Kinds: 5 of 7", "Kinds: None"). Its
menu: Select all, Deselect all, then one entry per kind and "No kind". A click on a kind ticks or unticks it and the
menu stays open (Select all and Deselect all too), so several kinds are chosen in one go; a click outside closes it.
"""

from collections.abc import Callable

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QMouseEvent
from PySide6.QtWidgets import QMenu, QPushButton, QWidget

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.ui.common.retranslation import follow_changes

_LISTED_NAMES = 2  # up to this many kinds are named on the button; more: "5 of 7"


class KindFilterButton(QPushButton):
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
        self.kind_actions: dict[TakeKind | None, QAction] = {}
        for take_kind in kinds:
            kind_action = self.kind_menu.addAction("")
            kind_action.setCheckable(True)
            kind_action.setChecked(True)
            kind_action.toggled.connect(lambda _checked: self._on_kinds_ticked())
            self.kind_actions[take_kind] = kind_action
        self.setMenu(self.kind_menu)
        self.retranslate()
        follow_changes(self, on_language_change=self.retranslate)

    def get_shown_kinds(self) -> set[TakeKind | None]:
        return {take_kind for take_kind, kind_action in self.kind_actions.items() if kind_action.isChecked()}

    def set_shown_kinds(self, shown_kinds: set[TakeKind | None], is_users_choice: bool = True) -> None:
        """Tick these kinds only; `shown_kinds_changed` once (not when `is_users_choice` is False: set up)."""
        for take_kind, kind_action in self.kind_actions.items():
            kind_action.blockSignals(True)
            kind_action.setChecked(take_kind in shown_kinds)
            kind_action.blockSignals(False)
        self._show_summary()
        if is_users_choice:
            self.shown_kinds_changed.emit(self.get_shown_kinds())

    def retranslate(self) -> None:
        self.select_all_action.setText(self.tr("Select all"))
        self.deselect_all_action.setText(self.tr("Deselect all"))
        for take_kind, kind_action in self.kind_actions.items():
            kind_action.setText(self._get_kind_text(take_kind))
        self._show_summary()

    def _on_kinds_ticked(self) -> None:
        self._show_summary()
        self.shown_kinds_changed.emit(self.get_shown_kinds())

    def _show_summary(self) -> None:
        shown_kinds = [take_kind for take_kind in self.kind_actions if self.kind_actions[take_kind].isChecked()]
        if len(shown_kinds) == len(self.kind_actions):
            self.setText(self.tr("Kinds: All"))
        elif not shown_kinds:
            self.setText(self.tr("Kinds: None"))
        elif len(shown_kinds) <= _LISTED_NAMES:
            self.setText(self.tr("Kinds: {0}").format(", ".join(map(self._get_kind_text, shown_kinds))))
        else:
            self.setText(self.tr("Kinds: {0} of {1}").format(len(shown_kinds), len(self.kind_actions)))


class _StayOpenMenu(QMenu):
    """A click on an entry (a kind, Select all, Deselect all) acts without closing the menu."""

    def mouseReleaseEvent(self, event: QMouseEvent) -> None:
        clicked_action = self.actionAt(event.position().toPoint())
        if clicked_action is not None and not clicked_action.isSeparator() and clicked_action.isEnabled():
            clicked_action.trigger()
            return
        super().mouseReleaseEvent(event)
