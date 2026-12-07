"""Every color icon of the app is drawn one way: filled, outlined, made once per color and shape."""

from easy_saga.ui.common.color_icons import DOT, SQUARE, build_color_icon, build_empty_icon


def test_a_square_and_a_dot_show_their_color_and_are_made_once(qapp):
    for shape in (SQUARE, DOT):
        icon_image = build_color_icon("#2e9e44", 16, shape).pixmap(16, 16).toImage()
        assert icon_image.pixelColor(icon_image.width() // 2, icon_image.height() // 2).name() == "#2e9e44"
    assert build_color_icon("#2e9e44", 16, DOT) is build_color_icon("#2e9e44", 16, DOT)


def test_the_empty_icon_is_transparent(qapp):
    empty_image = build_empty_icon(16).pixmap(16, 16).toImage()
    assert empty_image.pixelColor(8, 8).alpha() == 0


def test_a_symbol_is_drawn_on_the_color_in_black_or_white(qapp):
    plain_image = build_color_icon("#1f5fbf", 16).pixmap(16, 16).toImage()
    marked_image = build_color_icon("#1f5fbf", 16, symbol="✓").pixmap(16, 16).toImage()

    marked_pixels = {marked_image.pixelColor(x, y).name() for x in range(4, 12) for y in range(4, 12)} - {
        plain_image.pixelColor(8, 8).name()
    }
    assert marked_pixels  # the symbol changed the square
    assert build_color_icon("#1f5fbf", 16, symbol="✓") is build_color_icon("#1f5fbf", 16, symbol="✓")
