"""Wrap long texts in the tables (a dialog, a line's text): one choice for the whole app, remembered on this computer.

Off (at first): each row is one line, a long text ends with "…". On: the rows grow to show their whole texts. Every
table with long-text columns (`TableColumn.is_wrappable`) has the checkable "Wrap long texts" in its header's and its
rows' right-click menus (`table_behavior.py`); a change is followed at once by every table (`get_text_wrap_notifier`).
"""

from PySide6.QtCore import QCoreApplication, QObject, QSettings, Signal

_WRAP_SETTING = "tables/wrap_long_texts"


class _TextWrapNotifier(QObject):
    wrap_changed = Signal(bool)


_notifier: _TextWrapNotifier | None = None


def get_text_wrap_notifier() -> _TextWrapNotifier:
    """The object announcing every change of the choice."""
    global _notifier
    if _notifier is None:
        _notifier = _TextWrapNotifier()
    return _notifier


def is_text_wrapped() -> bool:
    """True when the tables wrap long texts (saved)."""
    return bool(QSettings().value(_WRAP_SETTING, False, type=bool))


def set_text_wrapped(is_wrapped: bool) -> None:
    """Save whether the tables wrap long texts, and tell every table."""
    QSettings().setValue(_WRAP_SETTING, is_wrapped)
    get_text_wrap_notifier().wrap_changed.emit(is_wrapped)


def get_wrap_action_text() -> str:
    """The translated text of the wrap action."""
    return QCoreApplication.translate("TextWrap", "Wrap long texts")
