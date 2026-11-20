"""Times as hh:mm:ss.mmm."""

from easy_saga.audio.time_code import format_time_code


def test_formats_hours_minutes_seconds_and_milliseconds():
    assert format_time_code(3723.0456) == "01:02:03.046"


def test_zero_and_negative_times():
    assert format_time_code(0) == "00:00:00.000"
    assert format_time_code(-2) == "00:00:00.000"
