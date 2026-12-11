"""The parent class of every area of the app (tree, table, tab, panel): it can be undocked, merged with others in a
window, docked beside any other area, and put back.

An area is put in its page through its home (`splitter.addWidget(area.home)`): the home stays there, the area moves.
Hide or show the home, never the area. The area lays itself out in `area_body`, under its title bar. Where it goes is
decided by its `docking` (the app's `DockingController`); without one (an area alone), it stays at home.
"""

from collections.abc import Iterator
from typing import Protocol

from PySide6.QtCore import QPoint, Qt, Signal
from PySide6.QtGui import QAction, QShortcut, QShowEvent
from PySide6.QtWidgets import QVBoxLayout, QWidget

from easy_saga.ui.common.docking.area_title_bar import AreaTitleBar
from easy_saga.ui.common.docking.dock_host import AreaHome
from easy_saga.ui.common.docking.dock_layout import DropSide, is_part_of


class Docking(Protocol):
    """Who decides where the areas go."""

    def undock(self, area_key: str, position: QPoint | None = None) -> None:
        """Undock the area into a window of its own (at `position` when given)."""

    def put_back(self, area_key: str) -> None:
        """Put the area back home."""

    def dock(self, area_key: str, target_key: str, side: DropSide) -> None:
        """Dock the area on a side of the target area."""

    def can_dock(self, area_key: str, target_key: str) -> bool:
        """True when the area may be docked on the target."""

    def show_area(self, area_key: str, is_focus_moved: bool = True) -> None:
        """Show the area where it is (its window, its tab), giving it the focus when asked."""

    @property
    def areas(self) -> dict[str, "DockableArea"]:
        """Every area by its key."""


class DockableArea(QWidget):
    """The parent of every area of the app: undocked, merged, docked beside another area, put back."""

    away_changed = Signal(bool)  # away from its home, or back

    def __init__(self, area_key: str, has_title_bar: bool = True, content: QWidget | None = None) -> None:
        """`has_title_bar`: False for a page reached by a tab or a button (it has a bar only when away).
        `content`: a widget that fills the area, when it cannot inherit this class itself."""
        super().__init__()
        self.area_key = area_key
        self.docking: Docking | None = None
        self._has_title_bar = has_title_bar
        self._home: AreaHome | None = None
        self._is_away = False
        self._borrowed_actions: list[QAction] = []
        self._borrowed_shortcuts: list[QShortcut] = []
        self.title_bar = AreaTitleBar(self)
        self.area_body = QWidget()
        area_layout = QVBoxLayout(self)
        area_layout.setContentsMargins(0, 0, 0, 0)
        area_layout.setSpacing(0)
        area_layout.addWidget(self.title_bar)
        area_layout.addWidget(self.area_body, stretch=1)
        if content is not None:
            body_layout = QVBoxLayout(self.area_body)
            body_layout.setContentsMargins(0, 0, 0, 0)
            body_layout.addWidget(content)
        self.show_bar(is_alone=False)

    @property
    def home(self) -> AreaHome:
        """The area's initial place: what its page shows in a splitter, a stack or a layout."""
        if self._home is None:
            self._home = AreaHome(self)
        return self._home

    def get_home(self) -> AreaHome | None:
        """The home when the area has one (an area alone has none)."""
        return self._home

    def is_away(self) -> bool:
        """True when the area is away from its home."""
        return self._is_away

    def set_away(self, is_away: bool) -> None:
        """Told by the docking once the area has moved."""
        self._return_borrowed_shortcuts()
        if is_away:
            self._borrow_shortcuts()
        if is_away != self._is_away:
            self._is_away = is_away
            self._refresh_its_pages()  # it may have been shown before it was known to be away
            self.away_changed.emit(is_away)

    def show_bar(self, is_alone: bool) -> None:
        """`is_alone`: the only area of its window, with nothing left to undock."""
        self.title_bar.setVisible(self._has_title_bar or self._is_away)
        self.title_bar.put_back_button.setVisible(self._is_away)
        self.title_bar.undock_button.setVisible(not is_alone)

    # ----- Asking to move ------------------------------------------------------------

    def undock(self, position: QPoint | None = None) -> None:
        """In its own window, at this place of the screen (else near where it is)."""
        if self.docking is not None:
            self.docking.undock(self.area_key, position)

    def put_back(self) -> None:
        """Put the area back home."""
        if self.docking is not None:
            self.docking.put_back(self.area_key)

    def dock_on(self, target: "DockableArea", side: DropSide) -> None:
        """Dock the area on a side of `target`."""
        if self.docking is not None:
            self.docking.dock(self.area_key, target.area_key, side)

    def can_dock_on(self, target: "DockableArea") -> bool:
        """True when the area may be docked on `target`."""
        return self.docking is not None and self.docking.can_dock(self.area_key, target.area_key)

    def show_where_it_is(self, is_focus_moved: bool = True) -> None:
        """Show the area where it is (its window, its tab)."""
        if self.docking is not None:
            self.docking.show_area(self.area_key, is_focus_moved)

    # ----- Parts shown elsewhere -------------------------------------------------------

    def refresh_if_needed(self) -> None:
        """A part of this area is shown elsewhere while the area may be hidden: be up to date (by subclasses)."""

    def list_parts(self) -> Iterator["DockableArea"]:
        """The areas that are parts of this one, wherever they are."""
        for home in self.findChildren(AreaHome):
            if is_part_of(home.area.area_key, self.area_key):
                yield home.area
                if home.area.is_away():
                    yield from home.area.list_parts()

    def is_shown_anywhere(self) -> bool:
        """The area, or a part of it shown elsewhere, is on screen."""
        return self.isVisible() or any(part.isVisible() for part in self.list_parts())

    def showEvent(self, event: QShowEvent) -> None:
        super().showEvent(event)
        self._refresh_its_pages()

    def _refresh_its_pages(self) -> None:
        """Shown elsewhere: the pages it is a part of, maybe hidden, must be up to date."""
        if not (self._is_away and self.isVisible()):
            return
        for ancestor in iterate_logical_ancestors(self):
            if isinstance(ancestor, DockableArea):
                ancestor.refresh_if_needed()

    # ----- Keyboard ----------------------------------------------------------------------

    def _borrow_shortcuts(self) -> None:
        """Away, the shortcuts of the tab the area belongs to (find, undo, Space…) still work in it."""
        for ancestor in iterate_logical_ancestors(self):
            if ancestor.isAncestorOf(self):
                continue
            for action in ancestor.actions():
                if action.shortcutContext() == Qt.ShortcutContext.WidgetWithChildrenShortcut:
                    self.area_body.addAction(action)  # not the area: its right-click menu may list its actions
                    self._borrowed_actions.append(action)
            for shortcut in ancestor.findChildren(QShortcut, options=Qt.FindChildOption.FindDirectChildrenOnly):
                if shortcut.context() == Qt.ShortcutContext.WidgetWithChildrenShortcut:
                    self._borrowed_shortcuts.append(self._copy_shortcut(shortcut))

    def _copy_shortcut(self, shortcut: QShortcut) -> QShortcut:
        borrowed_shortcut = QShortcut(shortcut.key(), self.area_body)
        borrowed_shortcut.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        borrowed_shortcut.activated.connect(shortcut.activated)
        borrowed_shortcut.activatedAmbiguously.connect(shortcut.activated)
        return borrowed_shortcut

    def _return_borrowed_shortcuts(self) -> None:
        for action in self._borrowed_actions:
            self.area_body.removeAction(action)
        for shortcut in self._borrowed_shortcuts:
            shortcut.setEnabled(False)
            shortcut.deleteLater()
        self._borrowed_actions, self._borrowed_shortcuts = [], []


def get_logical_parent(widget: QWidget) -> QWidget | None:
    """The widget's parent as if every area were at home."""
    if isinstance(widget, DockableArea) and widget.get_home() is not None:
        return widget.home.parentWidget()
    return widget.parentWidget()


def iterate_logical_ancestors(widget: QWidget) -> Iterator[QWidget]:
    """The widget's parents, the nearest first, as if every area were at home."""
    ancestor = get_logical_parent(widget)
    while ancestor is not None:
        yield ancestor
        ancestor = get_logical_parent(ancestor)


def is_logically_inside(widget: QWidget, owner: QWidget) -> bool:
    """True when `widget` is inside `owner`, an undocked area counting as still inside its home."""
    return any(ancestor is owner for ancestor in iterate_logical_ancestors(widget))
