"""Follow the language and the light/dark palette: the one place for the `changeEvent` of every widget.

`follow_changes(widget, on_language_change=widget.retranslate)` calls the given function when the user picks
another language (Qt sends LanguageChange to every widget), `on_palette_change` when the palette changes.
"""

from collections.abc import Callable

from PySide6.QtCore import QEvent, QObject
from PySide6.QtWidgets import QWidget


class _ChangeFollower(QObject):
    def __init__(
        self,
        widget: QWidget,
        on_language_change: Callable[[], object] | None,
        on_palette_change: Callable[[], object] | None,
    ) -> None:
        super().__init__(widget)
        self._handlers_by_event_type = {
            event_type: handler
            for event_type, handler in (
                (QEvent.Type.LanguageChange, on_language_change),
                (QEvent.Type.PaletteChange, on_palette_change),
            )
            if handler is not None
        }
        widget.installEventFilter(self)

    def eventFilter(self, watched: QObject, event: QEvent) -> bool:
        handler = self._handlers_by_event_type.get(event.type())
        if handler is not None and watched is self.parent():
            handler()
        return super().eventFilter(watched, event)


def follow_changes(
    widget: QWidget,
    on_language_change: Callable[[], object] | None = None,
    on_palette_change: Callable[[], object] | None = None,
) -> None:
    """Call `on_language_change` after a language change, `on_palette_change` after a palette change of `widget`."""
    _ChangeFollower(widget, on_language_change, on_palette_change)
