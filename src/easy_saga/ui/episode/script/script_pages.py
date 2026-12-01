"""The pages of the Script feature: its text (the editor or the original text), the Characters view, the lists."""

from PySide6.QtWidgets import QStackedWidget, QVBoxLayout, QWidget

from easy_saga.ui.common.docking.area_stack import AreaStack
from easy_saga.ui.common.docking.dockable_area import DockableArea


class ScriptTextArea(DockableArea):
    """The full script: the editor, or the original text."""

    def __init__(self, *texts: QWidget) -> None:
        super().__init__("script.text", has_title_bar=False)
        self.pages = QStackedWidget()
        for text in texts:
            self.pages.addWidget(text)
        text_layout = QVBoxLayout(self.area_body)
        text_layout.setContentsMargins(0, 0, 0, 0)
        text_layout.setSpacing(0)
        text_layout.addWidget(self.pages, stretch=1)


class ScriptPages(AreaStack):
    """Like the other page stacks, but the page shown for the text area is the text shown in it."""

    def __init__(self, text_area: ScriptTextArea) -> None:
        super().__init__()
        self._text_area = text_area
        text_area.pages.currentChanged.connect(self.currentChanged)

    def show_page(self, page: QWidget) -> bool:
        if self._text_area.pages.indexOf(page) < 0:
            return super().show_page(page)
        self._text_area.pages.setCurrentWidget(page)
        return super().show_page(self._text_area)

    def currentWidget(self) -> QWidget | None:
        current_page = super().currentWidget()
        return self._text_area.pages.currentWidget() if current_page is self._text_area else current_page
