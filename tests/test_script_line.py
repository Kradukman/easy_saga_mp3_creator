"""A script line: its formatted runs located in its text, split at soft line breaks, joined with another line."""

from easy_saga.core.episode.script.script_line import ScriptLine, TextRun, clip_text_runs, locate_text_runs


def test_locate_text_runs_skips_plain_pieces_and_joins_same_formats():
    bold_format = TextRun(0, 0, is_bold=True)
    formatted_pieces = [("Il est ", TextRun(0, 0)), ("très", bold_format), (" ", bold_format), ("fort", bold_format)]

    text_runs = locate_text_runs("Il est très fort", formatted_pieces)

    assert text_runs == (TextRun(7, 16, is_bold=True),)


def test_locate_text_runs_ignores_pieces_missing_from_the_text():
    italic_format = TextRun(0, 0, is_italic=True)

    text_runs = locate_text_runs("Bonjour", [("caché", italic_format), ("jour", italic_format)])

    assert text_runs == (TextRun(3, 7, is_italic=True),)


def test_soft_line_breaks_split_the_runs():
    script_line = ScriptLine(text="NELI\nOh non", runs=(TextRun(0, 4, is_bold=True), TextRun(8, 11, is_italic=True)))

    first_line, second_line = script_line.split_soft_line_breaks()

    assert first_line.runs == (TextRun(0, 4, is_bold=True),)
    assert second_line.runs == (TextRun(3, 6, is_italic=True),)
    assert clip_text_runs(script_line.runs, 2, 9) == (TextRun(0, 2, is_bold=True), TextRun(6, 7, is_italic=True))


def test_joined_line_keeps_the_runs_of_both_parts():
    first_line = ScriptLine(text="Il dit bonjour ", runs=(TextRun(3, 6, is_bold=True),))
    second_line = ScriptLine(text="  très fort.", runs=(TextRun(2, 6, is_italic=True),))

    joined_line = first_line.joined_with(second_line)

    assert joined_line.text == "Il dit bonjour très fort."
    assert [joined_line.text[run.start : run.end] for run in joined_line.runs] == ["dit", "très"]
    assert joined_line.runs[1].is_italic
