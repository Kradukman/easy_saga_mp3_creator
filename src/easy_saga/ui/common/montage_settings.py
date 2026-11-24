"""The montage's clip margin and fades: set in Settings ▸ General, read by the Montage tab when it builds a montage."""

from PySide6.QtCore import QSettings

from easy_saga.core.episode.montage.montage_plan import DEFAULT_CLIP_FADE_SECONDS

MONTAGE_CLIP_MARGIN_SETTING = "montage/clip_margin_seconds"
MONTAGE_CLIP_FADE_SETTING = "montage/clip_fade_seconds"


def read_clip_margin_seconds() -> float:
    """The margin added before and after every clip of the montage (0 s until the user sets one)."""
    return QSettings().value(MONTAGE_CLIP_MARGIN_SETTING, 0.0, float)


def save_clip_margin_seconds(margin_seconds: float) -> None:
    QSettings().setValue(MONTAGE_CLIP_MARGIN_SETTING, margin_seconds)


def read_clip_fade_seconds() -> float:
    """The fade in and fade out of every clip of the montage (0.25 s until the user sets one)."""
    return QSettings().value(MONTAGE_CLIP_FADE_SETTING, DEFAULT_CLIP_FADE_SECONDS, float)


def save_clip_fade_seconds(fade_seconds: float) -> None:
    QSettings().setValue(MONTAGE_CLIP_FADE_SETTING, fade_seconds)
