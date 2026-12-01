"""Where areas are shown: the home of one area (in its page) or a window. A host draws a tree of the dock layout."""

from dataclasses import dataclass
from typing import TYPE_CHECKING

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCloseEvent
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSplitter,
    QTabWidget,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from easy_saga.ui.common.docking.area_titles import get_area_title
from easy_saga.ui.common.docking.dock_layout import DockNode, Leaf, Split, Tabs, list_area_keys
from easy_saga.ui.common.remembered_splitter import restore_splitter_part, shrink_splitter_part
from easy_saga.ui.common.retranslation import follow_changes
from easy_saga.ui.common.theme.style_state import set_text_role

if TYPE_CHECKING:
    from easy_saga.ui.common.docking.dockable_area import DockableArea

PUT_BACK_SYMBOL = "↩"


@dataclass
class _ShownNode:
    """A node of the tree and the widget that shows it."""

    node: DockNode
    widget: QWidget
    children: list["_ShownNode"]


class DockHost(QWidget):
    """Shows a tree of areas."""

    def __init__(self) -> None:
        super().__init__()
        self._shown: _ShownNode | None = None
        self._areas: dict[str, DockableArea] = {}
        self._host_layout = QVBoxLayout(self)
        self._host_layout.setContentsMargins(0, 0, 0, 0)
        self._host_layout.setSpacing(0)
        follow_changes(self, on_language_change=self.retranslate)

    @property
    def shown_tree(self) -> DockNode | None:
        """The tree shown, with its sizes and the tabs chosen as the user left them."""
        return _read_node(self._shown) if self._shown is not None else None

    def show_tree(self, tree: DockNode | None, areas: dict[str, "DockableArea"]) -> None:
        """Show these areas, taken from where they are; the areas shown until now and not listed are let go."""
        previous, previous_areas = self._shown, self._areas
        self._areas = {area_key: areas[area_key] for area_key in list_area_keys(tree)} if tree is not None else {}
        self._shown = self._build_node(tree) if tree is not None else None
        if self._shown is not None:
            self._host_layout.addWidget(self._shown.widget, 1)
            self._shown.widget.show()  # now: Qt would only show it at the next event loop pass
        if previous is not None:
            self._remove_previous(previous, previous_areas)
        for area in self._areas.values():
            area.show()
        self._show_sizes(self._shown)
        self.retranslate()

    def retranslate(self) -> None:
        self._retitle_tabs(self._shown)

    def _build_node(self, node: DockNode) -> _ShownNode:
        if isinstance(node, Leaf):
            return _ShownNode(node, self._areas[node.area_key], [])
        children = [self._build_node(child) for child in node.children]
        if isinstance(node, Split):
            splitter = QSplitter(Qt.Orientation.Horizontal if node.is_horizontal else Qt.Orientation.Vertical)
            splitter.setChildrenCollapsible(False)
            for child in children:
                splitter.addWidget(child.widget)
            return _ShownNode(node, splitter, children)
        tab_widget = QTabWidget()
        tab_widget.setDocumentMode(True)
        for child in children:
            tab_widget.addTab(child.widget, "")
        return _ShownNode(node, tab_widget, children)

    def _remove_previous(self, previous: _ShownNode, previous_areas: dict[str, "DockableArea"]) -> None:
        """Let go of the areas still here that are not shown any more, then delete the splitters and tabs."""
        for area_key, area in previous_areas.items():
            if area_key not in self._areas and self.isAncestorOf(area):
                area.setParent(None)  # its new host takes it
        if isinstance(previous.node, Leaf):
            return
        self._host_layout.removeWidget(previous.widget)
        previous.widget.hide()
        previous.widget.deleteLater()

    def _show_sizes(self, shown: _ShownNode | None) -> None:
        if shown is None:
            return
        if isinstance(shown.node, Split):
            equal_sizes = (1000,) * len(shown.children)  # Qt shares the width in proportion
            has_sizes = len(shown.node.sizes) == len(shown.children)
            shown.widget.setSizes(list(shown.node.sizes if has_sizes else equal_sizes))
        elif isinstance(shown.node, Tabs):
            shown.widget.setCurrentIndex(shown.node.current_index)
        for child in shown.children:
            self._show_sizes(child)

    def _retitle_tabs(self, shown: _ShownNode | None) -> None:
        if shown is None:
            return
        if isinstance(shown.node, Tabs):
            for index, child in enumerate(shown.children):
                titles = [get_area_title(area_key) for area_key in list_area_keys(child.node)]
                shown.widget.setTabText(index, " + ".join(titles))
        for child in shown.children:
            self._retitle_tabs(child)


class AreaHome(DockHost):
    """The initial place of one area. Without it and without guests: a thin strip in a splitter, else a message."""

    def __init__(self, area: "DockableArea") -> None:
        super().__init__()
        self.area = area
        self._is_strip = False
        self.strip_button = QToolButton(autoRaise=True)
        self.strip_button.setText(PUT_BACK_SYMBOL)
        self.strip_button.clicked.connect(lambda: self.area.put_back())
        self.message = QWidget()
        self.message_label = QLabel()
        self.message_label.setWordWrap(True)
        set_text_role(self.message_label, "muted")
        self.show_button, self.put_back_button = QPushButton(), QPushButton()
        self.show_button.clicked.connect(lambda: self.area.show_where_it_is())
        self.put_back_button.clicked.connect(lambda: self.area.put_back())
        self._build_message()
        self.show_tree(Leaf(area.area_key), {area.area_key: area})

    def is_empty(self) -> bool:
        """Its area is elsewhere, and no other one is docked here."""
        return self._shown is None

    def show_tree(self, tree: DockNode | None, areas: dict[str, "DockableArea"]) -> None:
        super().show_tree(tree, areas)
        self._show_empty(tree is None)

    def retranslate(self) -> None:
        super().retranslate()
        if not hasattr(self, "message"):
            return
        title = get_area_title(self.area.area_key)
        splitter = self.parentWidget()
        is_row = isinstance(splitter, QSplitter) and splitter.orientation() == Qt.Orientation.Vertical
        self.strip_button.setText(f"{PUT_BACK_SYMBOL} {title}" if is_row else PUT_BACK_SYMBOL)  # a row has room
        self.strip_button.setToolTip(self.tr("Put back here: {0}").format(title))
        self.strip_button.setAccessibleName(self.strip_button.toolTip())
        self.message_label.setText(self.tr("{0} is open elsewhere.").format(title))
        self.show_button.setText(self.tr("Show it"))
        self.put_back_button.setText(self.tr("Put it back here"))

    def _build_message(self) -> None:
        button_row = QHBoxLayout()
        button_row.addStretch()
        button_row.addWidget(self.show_button)
        button_row.addWidget(self.put_back_button)
        button_row.addStretch()
        message_layout = QVBoxLayout(self.message)
        message_layout.addStretch()
        message_layout.addWidget(self.message_label, alignment=Qt.AlignmentFlag.AlignHCenter)
        message_layout.addLayout(button_row)
        message_layout.addStretch()
        self._host_layout.addWidget(self.strip_button, alignment=Qt.AlignmentFlag.AlignTop)
        self._host_layout.addWidget(self.message)
        self.strip_button.hide()
        self.message.hide()

    def _show_empty(self, is_empty: bool) -> None:
        splitter = self.parentWidget()
        is_strip = is_empty and isinstance(splitter, QSplitter)
        self.strip_button.setVisible(is_strip)
        self.message.setVisible(is_empty and not is_strip)
        if is_strip and not self._is_strip:
            shrink_splitter_part(splitter, self, self.strip_button.sizeHint())
        elif self._is_strip and not is_strip:
            restore_splitter_part(splitter, self)
        self._is_strip = is_strip


class DockWindow(DockHost):
    """A window of undocked areas; closing it asks to put them back."""

    closed = Signal(str)  # its window key

    def __init__(self, window_key: str, parent_window: QWidget) -> None:
        super().__init__()
        self.setParent(parent_window, Qt.WindowType.Window)
        self.window_key = window_key

    def retranslate(self) -> None:
        super().retranslate()
        tree = self.shown_tree
        titles = [get_area_title(area_key) for area_key in list_area_keys(tree)] if tree is not None else []
        self.setWindowTitle(" + ".join(titles))

    def closeEvent(self, event: QCloseEvent) -> None:
        super().closeEvent(event)
        self.closed.emit(self.window_key)


def _read_node(shown: _ShownNode) -> DockNode:
    children = tuple(_read_node(child) for child in shown.children)
    if isinstance(shown.node, Split):
        sizes = tuple(shown.widget.sizes())
        return Split(shown.node.is_horizontal, children, sizes if all(sizes) else shown.node.sizes)
    if isinstance(shown.node, Tabs):
        return Tabs(children, shown.widget.currentIndex())
    return shown.node
