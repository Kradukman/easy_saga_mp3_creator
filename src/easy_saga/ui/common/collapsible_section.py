"""A titled section whose content can be folded by clicking its header."""

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QToolButton, QVBoxLayout, QWidget


_HEADER_MIN_WIDTH = 60


class CollapsibleSection(QWidget):
    """Header button (▾ open / ▸ folded) above a content widget."""

    def __init__(self, content_widget: QWidget) -> None:
        super().__init__()
        self.header_button = QToolButton(checkable=True, checked=True)
        self.header_button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextBesideIcon)
        self.header_button.setArrowType(Qt.ArrowType.DownArrow)
        self.header_button.setObjectName("collapsibleSectionHeader")
        # A long title ("Similar names across episodes (3)") is cut rather than widening its panel.
        self.header_button.setMinimumWidth(_HEADER_MIN_WIDTH)  # bold, no frame: theme_base.qss
        self.header_button.toggled.connect(self._on_header_toggled)
        self.content_widget = content_widget
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self.header_button)
        layout.addWidget(content_widget)

    def set_title(self, title: str) -> None:
        """Change the title shown on the section's header."""
        self.header_button.setText(title)

    def _on_header_toggled(self, is_open: bool) -> None:
        self.header_button.setArrowType(Qt.ArrowType.DownArrow if is_open else Qt.ArrowType.RightArrow)
        self.content_widget.setVisible(is_open)
