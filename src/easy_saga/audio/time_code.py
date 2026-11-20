"""Times shown to the user as hh:mm:ss.mmm."""


def format_time_code(seconds: float) -> str:
    """`seconds` as hh:mm:ss.mmm (negative times count as 0)."""
    total_milliseconds = max(0, round(seconds * 1000))
    total_seconds, milliseconds = divmod(total_milliseconds, 1000)
    total_minutes, seconds_part = divmod(total_seconds, 60)
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d}.{milliseconds:03d}"
