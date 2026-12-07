"""Turn a theme's tokens into what Qt applies: the app stylesheet (QSS templates) and the app palette."""

from dataclasses import asdict
from pathlib import Path
from string import Template

from PySide6.QtGui import QColor, QPalette

from easy_saga.ui.common.theme.style_state import TITLE_FONT_SCALE
from easy_saga.ui.common.theme.theme_icons import write_arrow_icons
from easy_saga.ui.common.theme.theme_tokens import ThemeDefinition, ThemeTokens, mix_colors

_THEME_FOLDER = Path(__file__).parent
_BASE_TEMPLATE_PATH = _THEME_FOLDER / "theme_base.qss"  # every theme
_CUSTOM_TEMPLATE_PATH = _THEME_FOLDER / "theme_custom.qss"  # themes with their own look (not native_style)
_DISABLED_TEXT_SHARE = 0.45  # disabled text: this much of the text color blended into the background
# The paddings of theme_custom.qss, less the focus outline's extra width on focus (so nothing moves).
_BUTTON_PADDING = (5, 14)  # vertical, horizontal
_SMALL_PADDING = (3, 6)  # fields and tool buttons
_ARROW_PADDING = 20  # right of combo and spin boxes
_KEYBOARD_ROW_FOCUS_WIDTH = 2  # a row of review answers, always this wide or more
# Text whose size follows the theme's text_scale (the script's own text keeps the user's font).
_SCALED_TEXT_WIDGETS = (
    "QLabel, QAbstractButton, QLineEdit, QComboBox, QAbstractSpinBox, QTabBar, QMenu, QMenuBar, QAbstractItemView, "
    "QHeaderView, QGroupBox, QStatusBar, QToolTip"
)


def build_stylesheet(theme: ThemeDefinition, tokens: ThemeTokens, is_dark: bool, base_point_size: float = 0) -> str:
    """The QSS of the whole app: the base rules, plus the custom look unless the theme keeps the OS style, plus the
    interface text enlarged from `base_point_size` (the app font's) when the theme scales it."""
    template_paths = [_BASE_TEMPLATE_PATH] if theme.native_style else [_BASE_TEMPLATE_PATH, _CUSTOM_TEMPLATE_PATH]
    template_text = "\n".join(template_path.read_text(encoding="utf-8") for template_path in template_paths)
    stylesheet = Template(template_text).substitute(_build_template_values(theme, tokens, is_dark))
    return stylesheet + _build_text_size_rules(theme.text_scale, base_point_size)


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
        **_build_focus_values(theme.focus_width),
    }


def _build_focus_values(focus_width: int) -> dict[str, str]:
    """The focus outline's width, and the paddings that make room for it (equal to the plain ones at 1 px)."""
    extra = focus_width - 1
    return {
        "focus_width": str(focus_width),
        "focus_row_width": str(max(focus_width, _KEYBOARD_ROW_FOCUS_WIDTH)),
        "focus_button_padding": f"{_BUTTON_PADDING[0] - extra}px {_BUTTON_PADDING[1] - extra}px",
        "focus_small_padding": f"{_SMALL_PADDING[0] - extra}px {_SMALL_PADDING[1] - extra}px",
        "focus_arrow_padding": f"{_ARROW_PADDING - extra}px",
    }


def _build_text_size_rules(text_scale: float, base_point_size: float) -> str:
    """Nothing at the plain size (the OS fonts stay untouched); else the interface text, titles 1.25 times larger."""
    if text_scale == 1.0 or base_point_size <= 0:
        return ""
    point_size = base_point_size * text_scale
    title_size = point_size * TITLE_FONT_SCALE
    return (
        f"\n{_SCALED_TEXT_WIDGETS} {{ font-size: {point_size:.1f}pt; }}"
        f'\nQLabel[role="title"] {{ font-size: {title_size:.1f}pt; }}\n'
    )
