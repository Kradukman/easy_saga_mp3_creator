"""Texts shipped with the app for the user to read in it, one Markdown file per language (`<name>.<language>.md`):
the accessibility statement (Help ▸ Accessibility…; the repository's docs/accessibility.md points to it)."""

from pathlib import Path

HELP_FOLDER = Path(__file__).parent
_FALLBACK_LANGUAGE = "en"


def read_help_text(name: str, language_code: str) -> str:
    """The Markdown text `name` in this language, in English when it has no such translation."""
    text_path = HELP_FOLDER / f"{name}.{language_code}.md"
    if not text_path.is_file():
        text_path = HELP_FOLDER / f"{name}.{_FALLBACK_LANGUAGE}.md"
    return text_path.read_text(encoding="utf-8")
