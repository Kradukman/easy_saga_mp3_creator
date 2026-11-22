"""Times as hh:mm:ss.mmm."""

from easy_saga.audio.time_code import format_time_code, parse_time_code


def test_formats_hours_minutes_seconds_and_milliseconds():
    assert format_time_code(3723.0456) == "01:02:03.046"


def test_zero_and_negative_times():
    assert format_time_code(0) == "00:00:00.000"
    assert format_time_code(-2) == "00:00:00.000"


def test_a_typed_time_code_with_hours_minutes_or_seconds_only():
    assert parse_time_code("00:01:54.000") == 114.0
    assert parse_time_code(" 1:54.5 ") == 114.5
    assert parse_time_code("1:02:03,25") == 3723.25
    assert parse_time_code("90") == 90.0
    assert parse_time_code(format_time_code(3723.046)) == 3723.046


def test_text_that_is_not_a_time_code():
    for text in ("", "abc", "1:75", "1.5:20", "1::2", "-3", ".5", "1:2:3:4"):
        assert parse_time_code(text) is None, text
