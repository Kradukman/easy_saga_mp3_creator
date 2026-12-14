"""Times shown to the user as hh:mm:ss.mmm."""


def format_time_code(seconds: float, decimal_separator: str = ".") -> str:
    """`seconds` as hh:mm:ss.mmm (negative times count as 0); an .srt file separates the milliseconds by ","."""
    total_milliseconds = max(0, round(seconds * 1000))
    total_seconds, milliseconds = divmod(total_milliseconds, 1000)
    total_minutes, seconds_part = divmod(total_seconds, 60)
    hours, minutes = divmod(total_minutes, 60)
    return f"{hours:02d}:{minutes:02d}:{seconds_part:02d}{decimal_separator}{milliseconds:03d}"


def parse_time_code(text: str) -> float | None:
    """Seconds from a time code typed by the user: hh:mm:ss.mmm, mm:ss.mmm or ss.mmm (a comma works as the decimal
    point, the decimals are optional: "1:54.5" is 114.5 s); None when it is not one."""
    parts = text.strip().replace(",", ".").split(":")
    if not 1 <= len(parts) <= 3 or not all(_is_time_number(part) for part in parts):
        return None
    *larger_parts, seconds_part = parts
    if any("." in part for part in larger_parts):
        return None  # only the seconds have decimals
    if larger_parts and float(seconds_part) >= 60:
        return None  # "1:75" is not a time code
    seconds = float(seconds_part)
    for unit_seconds, part in zip((60, 3600), reversed(larger_parts), strict=False):
        seconds += int(part) * unit_seconds
    return seconds


def _is_time_number(part: str) -> bool:
    """Digits, with at most one decimal point that has digits before it ("1.5", "12", not ".5" or "1.")."""
    whole, _point, decimals = part.partition(".")
    return whole.isdigit() and (decimals.isdigit() or not _point)
