"""Themes as data: the color tokens of a theme file, and every theme the app can use.

A theme file (JSON) holds `name`, optional `radius` and `native_style`, and a `light` and a `dark` set of tokens.
Any token left out falls back to the built-in Studio theme, so a user file with only an accent works.
"""

import json
from dataclasses import dataclass, fields, replace
from pathlib import Path

from PySide6.QtCore import QStandardPaths
from PySide6.QtGui import QColor, QPalette

BUILT_IN_THEMES_FOLDER = Path(__file__).parent / "themes"
DEFAULT_THEME_ID = "studio"
_DEFAULT_RADIUS = 6


@dataclass(frozen=True)
class ThemeTokens:
    """The colors of one appearance (light or dark) of a theme, as "#rrggbb" names (see expert-ui-designer)."""

    window: str
    surface: str
    surface_alt: str
    border: str
    hover: str
    text: str
    text_muted: str
    accent: str
    accent_text: str
    accent_soft: str
    danger: str
    warning: str
    success: str
    match: str
    match_current: str
    match_text: str

    def color(self, token_name: str) -> QColor:
        return QColor(getattr(self, token_name))


@dataclass(frozen=True)
class ThemeDefinition:
    """A theme: its name, its corner radius, its two token sets; `native_style` keeps the OS look (Classic)."""

    theme_id: str
    name: str
    radius: int
    native_style: bool
    light: ThemeTokens
    dark: ThemeTokens

    def tokens(self, is_dark: bool) -> ThemeTokens:
        return self.dark if is_dark else self.light


def user_themes_folder() -> Path:
    """Where the user adds their own theme files (created when first opened from the settings)."""
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.AppDataLocation)) / "themes"


def load_themes() -> dict[str, ThemeDefinition]:
    """Every usable theme by id (the file name): built-in ones, then the user's (which may replace one).

    A file that cannot be read is skipped: a broken user theme never stops the app.
    """
    studio_data = _read_theme_file(BUILT_IN_THEMES_FOLDER / f"{DEFAULT_THEME_ID}.json") or {}
    themes = {}
    for themes_folder in (BUILT_IN_THEMES_FOLDER, user_themes_folder()):
        for theme_path in sorted(themes_folder.glob("*.json")):
            theme_data = _read_theme_file(theme_path)
            if theme_data is not None:
                themes[theme_path.stem] = _build_theme(theme_path.stem, theme_data, studio_data)
    return themes


def tokens_from_palette(palette: QPalette, semantic_tokens: ThemeTokens) -> ThemeTokens:
    """Tokens of a native-style theme: the chrome colors are the OS palette's, the semantic ones the theme's."""
    role = QPalette.ColorRole
    return replace(
        semantic_tokens,
        window=palette.color(role.Window).name(),
        surface=palette.color(role.Base).name(),
        surface_alt=palette.color(role.AlternateBase).name(),
        border=palette.color(role.Mid).name(),
        hover=palette.color(role.Midlight).name(),
        text=palette.color(role.Text).name(),
        text_muted=palette.color(role.PlaceholderText).name(),
        accent=palette.color(role.Highlight).name(),
        accent_text=palette.color(role.HighlightedText).name(),
        accent_soft=palette.color(role.AlternateBase).name(),
    )


def with_accent(tokens: ThemeTokens, accent_name: str) -> ThemeTokens:
    """The tokens with the user's accent color: readable text on it, and a soft tint of it for hovers."""
    accent = QColor(accent_name)
    if not accent.isValid():
        return tokens
    white, near_black = QColor("#ffffff"), QColor(tokens.text if _is_light(tokens.text) else "#16161a")
    accent_text = white if contrast_ratio(white, accent) >= contrast_ratio(near_black, accent) else near_black
    return replace(
        tokens,
        accent=accent.name(),
        accent_text=accent_text.name(),
        accent_soft=mix_colors(accent, QColor(tokens.surface), 0.22).name(),
    )


def mix_colors(first: QColor, second: QColor, first_share: float) -> QColor:
    """`first_share` of `first` blended into `second` (0: second, 1: first)."""
    return QColor.fromRgbF(
        *(first_share * a + (1 - first_share) * b for a, b in zip(first.getRgbF()[:3], second.getRgbF()[:3]))
    )


def contrast_ratio(first: QColor, second: QColor) -> float:
    """WCAG contrast ratio of two colors (1 to 21; 4.5 is the minimum for body text)."""
    lighter, darker = sorted((_relative_luminance(first), _relative_luminance(second)), reverse=True)
    return (lighter + 0.05) / (darker + 0.05)


def _relative_luminance(color: QColor) -> float:
    def linear(channel: float) -> float:
        return channel / 12.92 if channel <= 0.03928 else ((channel + 0.055) / 1.055) ** 2.4

    red, green, blue = (linear(channel) for channel in color.getRgbF()[:3])
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def _is_light(color_name: str) -> bool:
    return QColor(color_name).lightness() >= 128


def _read_theme_file(theme_path: Path) -> dict | None:
    try:
        theme_data = json.loads(theme_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    return theme_data if isinstance(theme_data, dict) else None


def _build_theme(theme_id: str, theme_data: dict, studio_data: dict) -> ThemeDefinition:
    radius = theme_data.get("radius", _DEFAULT_RADIUS)
    return ThemeDefinition(
        theme_id=theme_id,
        name=str(theme_data.get("name") or theme_id),
        radius=radius if isinstance(radius, int) and 0 <= radius <= 16 else _DEFAULT_RADIUS,
        native_style=bool(theme_data.get("native_style", False)),
        light=_build_tokens(theme_data.get("light"), studio_data.get("light", {})),
        dark=_build_tokens(theme_data.get("dark"), studio_data.get("dark", {})),
    )


def _build_tokens(token_values: object, fallback_values: dict) -> ThemeTokens:
    """Each token from the file when it is a valid color, else Studio's."""
    token_values = token_values if isinstance(token_values, dict) else {}
    chosen_values = {}
    for token_field in fields(ThemeTokens):
        file_value = token_values.get(token_field.name)
        is_valid = isinstance(file_value, str) and QColor.isValidColorName(file_value)
        chosen_values[token_field.name] = QColor(file_value if is_valid else fallback_values[token_field.name]).name()
    return ThemeTokens(**chosen_values)
