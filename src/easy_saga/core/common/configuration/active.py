"""The configuration used now, by every thread of the app. Read a value when it is used, never when a module is
imported: opening a project may change it.

What is remembered from earlier values is forgotten at a change (`forget_on_change`). Another process gets the
configuration with its work (`set_configuration` there).
"""

from collections.abc import Callable
from typing import Any

from easy_saga.core.common.configuration.loading import load_configuration
from easy_saga.core.common.configuration.sections import Configuration

_active_configuration: Configuration | None = None
_forget_callbacks: list[Callable[[], None]] = []


def get_configuration() -> Configuration:
    """The shipped values until `set_configuration`."""
    global _active_configuration
    if _active_configuration is None:
        _active_configuration = load_configuration().configuration
    return _active_configuration


def set_configuration(configuration: Configuration | None) -> None:
    """None: the shipped values again."""
    global _active_configuration
    if configuration == _active_configuration:
        return
    _active_configuration = configuration
    for forget in _forget_callbacks:
        forget()


def forget_on_change(cached_function: Any) -> Any:
    """Over `lru_cache`: the results remembered do not outlive the configuration they come from."""
    _forget_callbacks.append(cached_function.cache_clear)
    return cached_function
