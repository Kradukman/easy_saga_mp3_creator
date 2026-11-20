"""Turn a theme's tokens into what Qt applies: the app stylesheet (QSS templates) and the app palette."""

from dataclasses import asdict
from pathlib import Path
from string import Template

from PySide6.QtGui import QColor, QPalette

from easy_saga.ui.common.theme.theme_icons import write_arrow_icons
from easy_saga.ui.common.theme.theme_tokens import ThemeDefinition, ThemeTokens, mix_colors

_THEME_FOLDER = Path(__file__).parent
_BASE_TEMPLATE_PATH = _THEME_FOLDER / "theme_base.qss"  # every theme
_CUSTOM_TEMPLATE_PATH = _THEME_FOLDER / "theme_custom.qss"  # themes with their own look (not native_style)
_DISABLED_TEXT_SHARE = 0.45  # disabled text: this much of the text color blended into the background


def build_stylesheet(theme: ThemeDefinition, tokens: ThemeTokens, is_dark: bool) -> str:
    """The QSS of the whole app: the base rules, plus the custom look unless the theme keeps the OS style."""
    template_paths = [_BASE_TEMPLATE_PATH] if theme.native_style else [_BASE_TEMPLATE_PATH, _CUSTOM_TEMPLATE_PATH]
    template_text = "\n".join(template_path.read_text(encoding="utf-8") for template_path in template_paths)
    return Template(template_text).substitute(_build_template_values(theme, tokens, is_dark))


def build_palette(tokens: ThemeTokens) -> QPalette:
    """A palette from the tokens, so native dialogs, text views and painted widgets match the stylesheet."""
    role, group = QPalette.ColorRole, QPalette.ColorGroup
    role_tokens = {
        role.Window: "window",
        role.WindowText: "text",
        role.Base: "surface",
        role.AlternateBase: "surface_alt",
        role.Text: "text",
        role.Button: "surface",
        role.ButtonText: "text",
        role.BrightText: "accent_text",
        role.Highlight: "accent",
        role.HighlightedText: "accent_text",
        role.ToolTipBase: "text",
        role.ToolTipText: "window",
        role.PlaceholderText: "text_muted",
        role.Link: "accent",
        role.Mid: "border",
        role.Midlight: "hover",
        role.Light: "surface",
        role.Dark: "border",
        role.Shadow: "border",
        role.Accent: "accent",
    }
    palette = QPalette()
    for color_role, token_name in role_tokens.items():
        palette.setColor(color_role, tokens.color(token_name))
    disabled_text = mix_colors(tokens.color("text"), tokens.color("window"), _DISABLED_TEXT_SHARE)
    for text_role in (role.WindowText, role.Text, role.ButtonText):
        palette.setColor(group.Disabled, text_role, disabled_text)
    return palette


def _build_template_values(theme: ThemeDefinition, tokens: ThemeTokens, is_dark: bool) -> dict[str, str]:
    """Every token, plus the values derived from them ($accent_hover, $scrollbar, ${radius}…)."""
    accent = tokens.color("accent")
    accent_hover = accent.lighter(112) if is_dark else accent.darker(112)
    scrollbar = mix_colors(tokens.color("text_muted"), tokens.color("surface"), 0.45)
    arrow_icons = write_arrow_icons(tokens.text_muted) if not theme.native_style else {}
    return {
        **asdict(tokens),
        **arrow_icons,
        "accent_hover": accent_hover.name(),
        "scrollbar": QColor(scrollbar).name(),
        "radius": str(theme.radius),
        "radius_small": str(max(theme.radius - 2, 0)),
    }
