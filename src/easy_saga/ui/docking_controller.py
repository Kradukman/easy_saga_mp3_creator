"""Where every area of the app is: the one place where the dock layout changes.

The layout is shared by the episodes: the same area of the episode shown takes the place of the previous episode's.
It is saved (QSettings) with the windows' places on the screens, and applied when the app opens.
"""

from PySide6.QtCore import QByteArray, QEvent, QObject, QPoint, QSettings, QSize, QTimer
from PySide6.QtWidgets import QMainWindow, QWidget

from easy_saga.ui.application.shortcuts import ShortcutRegistry
from easy_saga.ui.application.sound_library.sound_library_window import SoundLibraryWindow
from easy_saga.ui.common.docking.area_titles import AREA_KEYS
from easy_saga.ui.common.docking.dock_host import DockHost, DockWindow
from easy_saga.ui.common.docking.dock_layout import (
    DockLayout,
    DropSide,
    Leaf,
    build_home_key,
    has_same_shape,
    is_window_key,
    list_area_keys,
)
from easy_saga.ui.common.docking.dockable_area import DockableArea
from easy_saga.ui.common.window_display import show_in_front
from easy_saga.ui.episode.episode_pages import EpisodePages

LAYOUT_SETTING = "docking/layout"
MAIN_GEOMETRY_SETTING = "window/geometry"
LIBRARY_GEOMETRY_SETTING = "sound_library/geometry"
LIBRARY_OPEN_SETTING = "sound_library/open"
_WINDOW_OFFSET = QPoint(30, 30)  # a new window, from where its area was
_MINIMUM_WINDOW_SIZE = QSize(320, 220)


class DockingController(QObject):
    """Moves the areas (see `Docking` in `dockable_area.py`) and remembers where they are."""

    def __init__(
        self,
        main_window: QMainWindow,
        episode_pages: EpisodePages,
        library_window: SoundLibraryWindow,
        shortcut_registry: ShortcutRegistry,
    ) -> None:
        super().__init__(main_window)
        self._main_window = main_window
        self._shortcut_registry = shortcut_registry
        self._windows: dict[str, DockWindow] = {}
        self._is_started = False
        self._is_closing = False
        self._episode_page: QWidget | None = None
        self._episode_areas: dict[str, DockableArea] = {}
        self._common_areas = {
            area.area_key: area
            for area in main_window.findChildren(DockableArea)
            if not episode_pages.isAncestorOf(area)
        }
        self._take_charge_of(self._common_areas)
        self.layout = DockLayout.from_json(QSettings().value(LAYOUT_SETTING, "", str), set(AREA_KEYS))
        self._episode_pages = episode_pages
        self._library_window = library_window
        self._is_library_open = False
        library_geometry = QSettings().value(LIBRARY_GEOMETRY_SETTING)
        if library_geometry is not None:
            library_window.restoreGeometry(library_geometry)
        episode_pages.current_episode_changed.connect(lambda _episode_id: self._show_current_episode())
        episode_pages.page_removal_started.connect(self.forget_episode_page)
        self._show_current_episode()
        main_window.installEventFilter(self)  # its first show
        main_geometry = QSettings().value(MAIN_GEOMETRY_SETTING)
        if main_geometry is not None:
            main_window.restoreGeometry(main_geometry)

    @property
    def areas(self) -> dict[str, DockableArea]:
        """The areas that exist now: the app's and the project's, and the shown episode's."""
        return self._common_areas | self._episode_areas

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        if event.type() == QEvent.Type.Show and not event.spontaneous() and not self._is_started:
            self.start()
        return super().eventFilter(watched, event)

    def start(self) -> None:
        """Once the main window is shown: the areas and the sound library where the user left them."""
        self._is_started = True
        self._apply()
        if QSettings().value(LIBRARY_OPEN_SETTING, False, type=bool):
            self._library_window.show_window()

    # ----- Episodes -------------------------------------------------------------------

    def show_episode_page(self, episode_page: QWidget) -> None:
        """Its areas take the place of the previous episode's."""
        if episode_page is self._episode_page:
            return
        self._main_window.setUpdatesEnabled(False)
        self._bring_episode_home()
        self._episode_page = episode_page
        self._episode_areas = {area.area_key: area for area in episode_page.findChildren(DockableArea)}
        self._take_charge_of(self._episode_areas)
        self._apply()
        self._main_window.setUpdatesEnabled(True)

    def _show_current_episode(self) -> None:
        episode_page = self._episode_pages.get_current_episode_page()
        if episode_page is not None:
            self.show_episode_page(episode_page)

    def forget_episode_page(self, episode_page: QWidget) -> None:
        """Before it is deleted: its areas are in it, and the others are not."""
        if episode_page is self._episode_page:
            self._bring_episode_home()

    def _bring_episode_home(self) -> None:
        """The episode's areas at home and the app's out of it; the layout is unchanged."""
        if self._episode_page is None:
            return
        self._capture_sizes()
        if self._is_started:
            self._show_layout(self.layout.restricted_to(set(self._common_areas)), self.areas)
        self._episode_page, self._episode_areas = None, {}

    # ----- Moving an area ----------------------------------------------------------------

    def undock(self, area_key: str, position: QPoint | None = None) -> None:
        """Undock the area into a window of its own (moved to `position` when given)."""
        area_key = self._get_shown_copy(area_key)
        host_key = self.layout.get_host_key(area_key)
        is_already_alone = is_window_key(host_key) and self.layout.get_tree(host_key) == Leaf(area_key)
        if is_already_alone:
            if position is not None:
                self._windows[host_key].move(position)
            return
        area = self.areas[area_key]
        size = area.size().expandedTo(_MINIMUM_WINDOW_SIZE)
        if position is None:
            position = area.mapToGlobal(QPoint(0, 0)) + _WINDOW_OFFSET
        self._capture_sizes()
        window_key = self.layout.open_window(area_key)
        self._apply()
        dock_window = self._windows[window_key]
        dock_window.resize(size)
        dock_window.move(position)
        show_in_front(dock_window)
        self.save()

    def put_back(self, area_key: str) -> None:
        """Put the area back home, and save the layout."""
        self._capture_sizes()
        self.layout.send_copies_home(area_key)
        self._apply()
        self.save()

    def put_everything_back(self) -> None:
        """Put every area back home, and save the layout."""
        self.layout.reset()
        self._apply()
        self.save()

    def dock(self, area_key: str, target_key: str, side: DropSide) -> None:
        """Dock the area on a side of the target area, and save the layout."""
        area_key = self._get_shown_copy(area_key)
        self._capture_sizes()
        if self.layout.place(area_key, target_key, side):
            self._apply()
            show_in_front(self.areas[area_key].window())
            self.save()

    def can_dock(self, area_key: str, target_key: str) -> bool:
        """True when the area may be docked on the target."""
        return self.layout.can_place(area_key, target_key)

    def show_area(self, area_key: str, is_focus_moved: bool = True) -> None:
        """Bring the window the area is in to the front."""
        area_window = self.areas[self._get_shown_copy(area_key)].window()
        if is_focus_moved:
            show_in_front(area_window)
        else:
            area_window.raise_()

    def _get_shown_copy(self, area_key: str) -> str:
        """The area, or its twin that is away (shown instead of it)."""
        return self.layout.get_away_copy(area_key) or area_key

    # ----- Opening and closing -----------------------------------------------------------

    def begin_closing(self) -> None:
        """The main window may close: the windows closed with it stay in the layout."""
        self._is_closing = True
        self._is_library_open = self._library_window.isVisible()

    def cancel_closing(self) -> None:
        """The user keeps the app open: the windows already closed come back."""
        self._is_closing = False
        self._apply()

    def close(self) -> None:
        """The app quits: the layout is saved, then the windows closed."""
        self._capture_sizes()
        self.save()
        QSettings().setValue(MAIN_GEOMETRY_SETTING, self._main_window.saveGeometry())
        QSettings().setValue(LIBRARY_GEOMETRY_SETTING, self._library_window.saveGeometry())
        QSettings().setValue(LIBRARY_OPEN_SETTING, self._is_library_open)
        for open_window in (*self._windows.values(), self._library_window):
            open_window.hide()

    def save(self) -> None:
        """Save the layout, with each window's place and size."""
        for window_key, dock_window in self._windows.items():
            geometry = bytes(dock_window.saveGeometry().toBase64().data())
            self.layout.geometries[window_key] = geometry.decode("ascii")
        QSettings().setValue(LAYOUT_SETTING, self.layout.to_json())

    def _on_window_closed(self, window_key: str) -> None:
        # Decided a moment later: when the app quits, its windows may be closed before the main window.
        QTimer.singleShot(0, self, lambda: self._close_window(window_key))

    def _close_window(self, window_key: str) -> None:
        if self._is_closing or window_key not in self.layout.trees:
            return
        self._capture_sizes()
        self.layout.close_window(window_key)
        self._apply()
        self.save()

    # ----- Showing the layout ----------------------------------------------------------------

    def _take_charge_of(self, areas: dict[str, DockableArea]) -> None:
        for area in areas.values():
            area.docking = self

    def _apply(self) -> None:
        if not self._is_started:
            return
        self._show_layout(self.layout.restricted_to(set(self.areas)), self.areas)
        for window_key, dock_window in self._windows.items():
            dock_window.setVisible(dock_window.shown_tree is not None)
        for window_key in [key for key in self._windows if key not in self.layout.trees]:
            self._windows.pop(window_key).deleteLater()

    def _show_layout(self, layout: DockLayout, areas: dict[str, DockableArea]) -> None:
        """Change only the hosts whose areas change."""
        for window_key in layout.list_window_keys():
            if window_key not in self._windows:
                self._windows[window_key] = self._build_window(window_key)
        hosts: dict[str, DockHost] = {build_home_key(key): area.home for key, area in areas.items()}
        hosts |= self._windows
        for host_key, host in hosts.items():
            tree = layout.get_shown_tree(host_key)
            if not has_same_shape(tree, host.shown_tree):
                host.show_tree(tree, areas)
        for area_key, area in areas.items():
            area.set_away(layout.is_away(area_key))
            host_key = layout.get_host_key(area_key)
            area.show_bar(is_alone=is_window_key(host_key) and layout.get_tree(host_key) == Leaf(area_key))

    def _build_window(self, window_key: str) -> DockWindow:
        dock_window = DockWindow(window_key, self._main_window)
        dock_window.closed.connect(self._on_window_closed)
        # The menus' shortcuts work there too.
        dock_window.addActions([shortcut.action for shortcut in self._shortcut_registry.list_shortcuts()])
        geometry = self.layout.geometries.get(window_key)
        if geometry is not None:
            dock_window.restoreGeometry(QByteArray.fromBase64(geometry.encode("ascii")))
        return dock_window

    def _capture_sizes(self) -> None:
        """The splitters and tabs as the user left them go in the layout."""
        if not self._is_started:
            return
        for host_key in list(self.layout.trees):
            host = self._find_host(host_key)
            shown_tree = host.shown_tree if host is not None else None
            if shown_tree is not None and list_area_keys(shown_tree) == list_area_keys(self.layout.trees[host_key]):
                self.layout.trees[host_key] = shown_tree

    def _find_host(self, host_key: str) -> DockHost | None:
        if is_window_key(host_key):
            return self._windows.get(host_key)
        return next((area.home for key, area in self.areas.items() if build_home_key(key) == host_key), None)
