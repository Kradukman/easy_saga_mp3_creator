"""Theme files: the built-in themes load and are readable, a user theme adds or completes one."""

import json

import pytest

from easy_saga.ui.common.theme.theme_tokens import (
    BUILT_IN_THEMES_FOLDER,
    contrast_ratio,
    load_themes,
    user_themes_folder,
)
from theme_contrast import MINIMUM_TEXT_CONTRAST

BUILT_IN_THEME_IDS = sorted(theme_path.stem for theme_path in BUILT_IN_THEMES_FOLDER.glob("*.json"))


def _write_user_theme(file_name: str, theme_text: str) -> None:
    user_themes_folder().mkdir(parents=True, exist_ok=True)
    (user_themes_folder() / file_name).write_text(theme_text, encoding="utf-8")


def test_studio_classic_and_accessible_are_built_in():
    assert {"studio", "classic", "accessible"} <= set(load_themes())


@pytest.mark.parametrize("theme_id", BUILT_IN_THEME_IDS)
@pytest.mark.parametrize("is_dark", [False, True])
def test_built_in_themes_have_readable_text(theme_id, is_dark):
    tokens = load_themes()[theme_id].tokens(is_dark)
    if load_themes()[theme_id].native_style:
        pytest.skip("a native-style theme takes its text colors from the OS")

    for text_token, background_token in (("text", "window"), ("text", "surface"), ("accent_text", "accent")):
        contrast = contrast_ratio(tokens.color(text_token), tokens.color(background_token))
        assert contrast >= MINIMUM_TEXT_CONTRAST, f"{text_token} on {background_token}: {contrast:.2f}"


@pytest.mark.parametrize("theme_id", BUILT_IN_THEME_IDS)
@pytest.mark.parametrize("is_dark", [False, True])
def test_built_in_themes_have_visible_status_marks(theme_id, is_dark):
    """Red, orange and green marks (saturations, characters to record…) stand out from the lists (3:1, WCAG for
    graphics)."""
    tokens = load_themes()[theme_id].tokens(is_dark)
    for mark_token in ("danger", "warning", "success"):
        contrast = contrast_ratio(tokens.color(mark_token), tokens.color("surface"))
        assert contrast >= 3.0, f"{mark_token} on surface: {contrast:.2f}"


def test_a_user_theme_with_only_an_accent_takes_the_rest_from_studio():
    _write_user_theme("ocean.json", json.dumps({"name": "Ocean", "light": {"accent": "#0077b6"}}))

    themes = load_themes()

    assert themes["ocean"].name == "Ocean"
    assert themes["ocean"].light.accent == "#0077b6"
    assert themes["ocean"].light.window == themes["studio"].light.window
    assert themes["ocean"].dark == themes["studio"].dark


def test_a_broken_user_theme_is_skipped():
    _write_user_theme("broken.json", "{ not json")

    assert "broken" not in load_themes()


def test_the_accessibility_options_are_read_within_their_limits():
    _write_user_theme(
        "large.json", json.dumps({"name": "Large", "focus_width": 3, "text_scale": 1.3, "marks_with_symbols": True})
    )
    _write_user_theme("wrong.json", json.dumps({"name": "Wrong", "focus_width": 9, "text_scale": "big"}))

    themes = load_themes()

    assert (themes["large"].focus_width, themes["large"].text_scale, themes["large"].marks_with_symbols) == (
        3,
        1.3,
        True,
    )
    assert (themes["wrong"].focus_width, themes["wrong"].text_scale) == (1, 1.0)  # the plain look
    assert (themes["studio"].focus_width, themes["studio"].text_scale, themes["studio"].marks_with_symbols) == (
        1,
        1.0,
        False,
    )


_TEXT_PAIRS = [
    *((text, background) for text in ("text", "text_muted") for background in ("window", "surface", "surface_alt")),
    ("text", "hover"),
    ("text", "accent_soft"),
    ("accent_text", "accent"),
    ("match_text", "match"),
    ("match_text", "match_current"),
    *(
        (type_token, background)
        for type_token in (
            "type_scene",
            "type_character",
            "type_indication",
            "type_sound_design",
            "type_music",
            "type_place",
            "type_note",
        )
        for background in ("window", "surface")
    ),
]
_GRAPHIC_PAIRS = [
    (mark, background)
    for mark in ("border", "accent", "danger", "warning", "success")
    for background in ("window", "surface", "surface_alt")
]


@pytest.mark.parametrize("is_dark", [False, True])
def test_the_accessible_theme_meets_every_contrast_of_the_standard(is_dark):
    """Text 4.5:1, borders, focus (the accent) and marks 3:1 (EN 301 549 / WCAG 2.1 AA), light and dark."""
    tokens = load_themes()["accessible"].tokens(is_dark)
    too_low = [
        f"{first} on {second}: {contrast_ratio(tokens.color(first), tokens.color(second)):.2f}"
        for minimum, pairs in ((MINIMUM_TEXT_CONTRAST, _TEXT_PAIRS), (3.0, _GRAPHIC_PAIRS))
        for first, second in pairs
        if contrast_ratio(tokens.color(first), tokens.color(second)) < minimum
    ]
    assert not too_low


def test_the_accessible_theme_enlarges_the_text_the_focus_and_marks_its_colors():
    accessible = load_themes()["accessible"]
    assert (accessible.focus_width, accessible.text_scale, accessible.marks_with_symbols) == (3, 1.25, True)
    assert not accessible.fades_secondary_text and load_themes()["studio"].fades_secondary_text
