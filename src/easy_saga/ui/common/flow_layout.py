"""A layout that wraps: items left to right, on a new line when the next one does not fit.

Rows of controls (view buttons, toolbars, info labels) use it so they never set a minimum width: a narrow
area gives taller rows instead of blocking the splitters. Its minimum width is that of its widest item.
"""

from PySide6.QtCore import QPoint, QRect, QSize, Qt
from PySide6.QtWidgets import QComboBox, QFontComboBox, QHBoxLayout, QLabel, QLayout, QLayoutItem, QWidget, QWidgetItem


class FlowLayout(QLayout):
    """Like a QHBoxLayout that wraps; `heightForWidth` tells the parent how tall it gets at a width."""

    def __init__(self, parent: QWidget | None = None, horizontal_spacing: int = 4, vertical_spacing: int = 4) -> None:
        super().__init__(parent)
        self._items: list[QLayoutItem] = []
        self._horizontal_spacing = horizontal_spacing
        self._vertical_spacing = vertical_spacing

    def addItem(self, item: QLayoutItem) -> None:
        self._items.append(item)

    def insertWidget(self, index: int, widget: QWidget) -> None:
        """Put `widget` at this place among the items (0: first)."""
        self.addChildWidget(widget)
        self._items.insert(index, QWidgetItem(widget))
        self.invalidate()

    def count(self) -> int:
        """The number of items in the layout."""
        return len(self._items)

    def itemAt(self, index: int) -> QLayoutItem | None:
        return self._items[index] if 0 <= index < len(self._items) else None

    def takeAt(self, index: int) -> QLayoutItem | None:
        return self._items.pop(index) if 0 <= index < len(self._items) else None

    def expandingDirections(self) -> Qt.Orientation:
        return Qt.Orientation(0)

    def hasHeightForWidth(self) -> bool:
        return True

    def heightForWidth(self, width: int) -> int:
        return self._arrange(QRect(0, 0, width, 0), is_test_only=True)

    def setGeometry(self, rect: QRect) -> None:
        super().setGeometry(rect)
        self._arrange(rect, is_test_only=False)

    def sizeHint(self) -> QSize:
        """Everything on one line."""
        visible_items = self._visible_items()
        width = sum(item.sizeHint().width() for item in visible_items)
        width += self._horizontal_spacing * max(len(visible_items) - 1, 0)
        height = max((item.sizeHint().height() for item in visible_items), default=0)
        return QSize(width, height) + self._margins_size()

    def minimumSize(self) -> QSize:
        """The widest item: anything narrower wraps."""
        size = QSize()
        for item in self._visible_items():
            size = size.expandedTo(item.minimumSize())
        return size + self._margins_size()

    def _visible_items(self) -> list[QLayoutItem]:
        return [item for item in self._items if not item.isEmpty()]

    def _margins_size(self) -> QSize:
        margins = self.contentsMargins()
        return QSize(margins.left() + margins.right(), margins.top() + margins.bottom())

    def _arrange(self, rect: QRect, is_test_only: bool) -> int:
        """Place the items (unless only measuring); the height they take at this width."""
        margins = self.contentsMargins()
        area = rect.adjusted(margins.left(), margins.top(), -margins.right(), -margins.bottom())
        x, y, line_height = area.x(), area.y(), 0
        for item in self._visible_items():
            item_size = item.sizeHint()
            if x > area.x() and x + item_size.width() > area.right() + 1:
                x, y, line_height = area.x(), y + line_height + self._vertical_spacing, 0
            if not is_test_only:
                item.setGeometry(QRect(QPoint(x, y), item_size))
            x += item_size.width() + self._horizontal_spacing
            line_height = max(line_height, item_size.height())
        return y + line_height - rect.y() + margins.bottom()


def build_control_group(*widgets: QWidget, spacing: int = 4) -> QWidget:
    """Widgets kept together on one line of a FlowLayout (a label and its field, the B I U S buttons…).

    A label first becomes the buddy of the field after it: a screen reader says it as the field's name (Windows says
    nothing else for a list, see the expert-accessibility skill).
    """
    if len(widgets) > 1 and isinstance(widgets[0], QLabel):
        widgets[0].setBuddy(widgets[1])
    group = QWidget()
    group_layout = QHBoxLayout(group)
    group_layout.setContentsMargins(0, 0, 0, 0)
    group_layout.setSpacing(spacing)
    for widget in widgets:
        group_layout.addWidget(widget)
    return group


_FONT_NAME_CHARACTERS = 12  # a font list shows this many letters of the name, not the longest font name


def compact_font_combo(font_combo: QFontComboBox) -> None:
    """A font list as wide as a usual font name: the longest installed name would widen its whole row."""
    font_combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
    font_combo.setMinimumContentsLength(_FONT_NAME_CHARACTERS)
