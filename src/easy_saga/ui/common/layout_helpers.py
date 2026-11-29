"""Small helpers for laying out lists: widgets whose rows are rebuilt from data, a search field above its list.
(How a table behaves — resizable columns, re-assign lists, copy — is `ui/common/tables/`.)"""

from PySide6.QtWidgets import QLayout, QVBoxLayout, QWidget


def remove_all_widgets(layout: QLayout) -> None:
    """Delete every widget and spacer of a layout."""
    while layout.count():
        layout_item = layout.takeAt(0)
        if layout_item.widget() is not None:
            # Hidden now: deleteLater() only deletes it at the next event loop pass, and it would show until then.
            layout_item.widget().hide()
            layout_item.widget().deleteLater()


def stack_vertically(top_widget: QWidget, main_widget: QWidget) -> QWidget:
    """A search field above its list, as one widget (a splitter part)."""
    stacked_widget = QWidget()
    stacked_layout = QVBoxLayout(stacked_widget)
    stacked_layout.setContentsMargins(0, 0, 0, 0)
    stacked_layout.addWidget(top_widget)
    stacked_layout.addWidget(main_widget, stretch=1)
    return stacked_widget
