"""Small arrow images the stylesheet needs (combo boxes, spin boxes), in the theme's colors.

QSS can only draw an arrow from an image file: they are written once per color in the app's cache folder,
named after their color so a theme change never shows a cached image of the old color.
"""

from pathlib import Path

from PySide6.QtCore import QStandardPaths

_CHEVRON_PATHS = {
    "chevron_down": "M2 4 L6 8 L10 4",
    "chevron_up": "M2 8 L6 4 L10 8",
}
_SVG_TEMPLATE = (
    '<svg xmlns="http://www.w3.org/2000/svg" width="12" height="12" viewBox="0 0 12 12">'
    '<path d="{path}" fill="none" stroke="{color}" stroke-width="1.6" stroke-linecap="round" '
    'stroke-linejoin="round"/></svg>'
)


def write_arrow_icons(color_name: str) -> dict[str, str]:
    """The arrow images in this color ("#rrggbb"), as stylesheet paths by name ("chevron_down"…)."""
    icons_folder = _icons_folder()
    icons_folder.mkdir(parents=True, exist_ok=True)
    icon_paths = {}
    for icon_name, svg_path in _CHEVRON_PATHS.items():
        icon_path = icons_folder / f"{icon_name}_{color_name.lstrip('#')}.svg"
        if not icon_path.exists():
            icon_path.write_text(_SVG_TEMPLATE.format(path=svg_path, color=color_name), encoding="utf-8")
        icon_paths[icon_name] = icon_path.as_posix()
    return icon_paths


def _icons_folder() -> Path:
    return Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation)) / "theme_icons"
