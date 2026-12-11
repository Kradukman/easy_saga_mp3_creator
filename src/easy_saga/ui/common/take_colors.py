"""The colors of the kinds of take, shared by every feature that shows them, or each feature's own.

"Same take colors in every feature" (Settings ▸ General ▸ Take colors, on by default): the Rushes dots and the montage's
take tracks and clips use one set of colors; a color changed in one place changes everywhere. Off: each feature
(`TakeColorFeature`) keeps its own. A feature that shows take colors later adds a member, its kinds and its keys.

Where the colors are saved (QSettings): the shared set under `take_colors/<kind>`; Rushes' own under
`take_colors/rushes/<kind>`; the Montage's own under its older keys `montage/colors/<good|bad|improvisation>_track`
(which the shared set also starts from: the montage looks the same when sharing begins), its other kinds (placed with
a track per rush) under `take_colors/montage/<kind>`. Every change is announced
by `get_take_colors_notifier().colors_changed`, so the views showing take colors paint them again.
"""

from enum import Enum

from PySide6.QtCore import QObject, QSettings, Signal

from easy_saga.core.episode.rushes.rush_transcript import TakeKind
from easy_saga.core.episode.rushes.take_kind_colors import DEFAULT_TAKE_KIND_COLORS

TAKE_COLORS_SHARED_SETTING = "take_colors/shared"
_SHARED_GROUP = "take_colors/"
_RUSHES_GROUP = "take_colors/rushes/"
_MONTAGE_GROUP = "take_colors/montage/"
# The Montage's own take colors: the keys it used before the take colors were shared.
_OLD_MONTAGE_KEYS = {
    TakeKind.GOOD: "montage/colors/good_track",
    TakeKind.BAD: "montage/colors/bad_track",
    TakeKind.IMPROVISATION: "montage/colors/improvisation_track",
}
ALL_TAKE_KINDS = (
    TakeKind.GOOD,
    TakeKind.BAD,
    TakeKind.NOT_A_TAKE,
    TakeKind.IMPROVISATION,
    TakeKind.OUTTAKE,
    TakeKind.BLOOPER,
)


class TakeColorFeature(Enum):
    """A feature that shows the colors of the kinds of take."""

    RUSHES = "rushes"
    MONTAGE = "montage"


_FEATURE_KINDS = {
    TakeColorFeature.RUSHES: ALL_TAKE_KINDS,
    TakeColorFeature.MONTAGE: ALL_TAKE_KINDS,
}


class _TakeColorsNotifier(QObject):
    colors_changed = Signal()


_notifier: _TakeColorsNotifier | None = None


def get_take_colors_notifier() -> _TakeColorsNotifier:
    """The object announcing every change of the take colors (a color, a reset, sharing turned on or off)."""
    global _notifier
    if _notifier is None:
        _notifier = _TakeColorsNotifier()
    return _notifier


def list_feature_kinds(feature: TakeColorFeature | None) -> tuple[TakeKind, ...]:
    """The kinds a feature colors; None: the shared set, every kind."""
    return ALL_TAKE_KINDS if feature is None else _FEATURE_KINDS[feature]


def read_are_take_colors_shared() -> bool:
    """True when the take colors are the same in every project (saved)."""
    return QSettings().value(TAKE_COLORS_SHARED_SETTING, True, bool)


def save_are_take_colors_shared(is_shared: bool) -> None:
    """Save whether the take colors are shared, and tell the app."""
    QSettings().setValue(TAKE_COLORS_SHARED_SETTING, is_shared)
    get_take_colors_notifier().colors_changed.emit()


def read_take_color(take_kind: TakeKind, feature: TakeColorFeature | None = None) -> str:
    """The color a feature shows for a kind ("#rrggbb"): the shared one while shared, else its own. None: the shared
    set."""
    key = _get_key(take_kind, feature)
    default_color = DEFAULT_TAKE_KIND_COLORS[take_kind]
    if key == _SHARED_GROUP + take_kind.value and take_kind in _OLD_MONTAGE_KEYS:
        default_color = QSettings().value(_OLD_MONTAGE_KEYS[take_kind], default_color, str)  # the montage's, kept
    return QSettings().value(key, default_color, str)


def save_take_color(take_kind: TakeKind, color: str, feature: TakeColorFeature | None = None) -> None:
    """Save the color of a kind where `read_take_color` reads it for the same feature."""
    QSettings().setValue(_get_key(take_kind, feature), color)
    get_take_colors_notifier().colors_changed.emit()


def reset_take_colors(feature: TakeColorFeature | None = None) -> None:
    """The default colors again for every kind of the feature (of the shared set when it is shared, or None)."""
    for take_kind in list_feature_kinds(feature):
        QSettings().setValue(_get_key(take_kind, feature), DEFAULT_TAKE_KIND_COLORS[take_kind])
    get_take_colors_notifier().colors_changed.emit()


def _get_key(take_kind: TakeKind, feature: TakeColorFeature | None) -> str:
    if feature is None or read_are_take_colors_shared():
        return _SHARED_GROUP + take_kind.value
    if feature == TakeColorFeature.MONTAGE:
        return _OLD_MONTAGE_KEYS.get(take_kind, _MONTAGE_GROUP + take_kind.value)
    return _RUSHES_GROUP + take_kind.value
