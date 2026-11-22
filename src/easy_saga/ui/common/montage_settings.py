"""The montage's clip margin: set in Settings ▸ General, read by the Montage tab when it builds a montage."""

from PySide6.QtCore import QSettings

MONTAGE_CLIP_MARGIN_SETTING = "montage/clip_margin_seconds"


def read_clip_margin_seconds() -> float:
    """The margin added before and after every clip of the montage (0 s until the user sets one)."""
    return QSettings().value(MONTAGE_CLIP_MARGIN_SETTING, 0.0, float)


def save_clip_margin_seconds(margin_seconds: float) -> None:
    QSettings().setValue(MONTAGE_CLIP_MARGIN_SETTING, margin_seconds)
