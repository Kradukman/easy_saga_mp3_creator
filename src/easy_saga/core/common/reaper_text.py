"""Text written for Reaper's files (a project .rpp, a media explorer file list), quoted one way."""


def quote_for_reaper(text: str) -> str:
    """A string as Reaper reads it: in double quotes, or single quotes or backticks when it holds double quotes.
    Reaper has no escape character, so a text holding all three loses its backticks (turned into single quotes)."""
    for quote in ('"', "'", "`"):
        if quote not in text:
            return f"{quote}{text}{quote}"
    return "`" + text.replace("`", "'") + "`"
