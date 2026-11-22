"""Fixtures of the script reader tests (test_docx_reader.py, test_pdf_reader.py…): not tests."""

from easy_saga.core.episode.script.script_line import ScriptLine

LONG_DIALOG_LINE = "Je te dis que la porte du grenier était ouverte quand je suis rentrée hier soir."


def _find_line(script_lines: tuple[ScriptLine, ...], text: str) -> ScriptLine:
    """Return the line with exactly this text (fails the test if it is missing)."""
    return next(script_line for script_line in script_lines if script_line.text == text)


def _get_run_texts(script_line: ScriptLine) -> list[str]:
    return [script_line.text[text_run.start : text_run.end] for text_run in script_line.runs]
