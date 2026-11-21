"""One line (paragraph) of a script, with the layout clues needed to classify it.

A line also keeps its rich formatting (`TextRun`: bold, italic, font... of a part of
the text), so the script can be shown again as the writer formatted it.
"""

from dataclasses import dataclass, replace

from easy_saga.core.episode.script.text_format import FormatRun


@dataclass(frozen=True)
class TextRun:
    """Formatting of a part of a line (only formatted parts get a run).

    Attributes:
        start: Index of the first character of the run in the line text.
        end: Index just after the last character (Python slice convention).
        is_bold, is_italic, is_underlined: Character formatting.
        font_family: Font chosen by the writer, "" when the file does not say.
        font_size: Size in points, 0 when the file does not say.
    """

    start: int
    end: int
    is_bold: bool = False
    is_italic: bool = False
    is_underlined: bool = False
    font_family: str = ""
    font_size: float = 0.0

    @property
    def has_formatting(self) -> bool:
        """True if the run changes anything compared to plain text."""
        return self.is_bold or self.is_italic or self.is_underlined or bool(self.font_family) or self.font_size > 0

    def has_same_format(self, other_run: "TextRun") -> bool:
        """True if both runs look the same (their positions may differ)."""
        return replace(self, start=0, end=0) == replace(other_run, start=0, end=0)


def locate_text_runs(line_text: str, formatted_pieces: list[tuple[str, TextRun]]) -> tuple[TextRun, ...]:
    """Place formatted pieces of text (as read from a file, in order) on the line text.

    Each piece is searched from the end of the previous one, so pieces missing from
    the line text (a hidden field...) are skipped instead of shifting the next runs.
    Pieces without formatting give no run; touching runs with the same format are joined
    (also over spaces between them, e.g. PDF word gaps).

    Args:
        line_text: Full text of the line.
        formatted_pieces: (piece text, run giving its format; start and end are ignored).
    """
    text_runs: list[TextRun] = []
    search_start = 0
    for piece_text, piece_format in formatted_pieces:
        piece_start = line_text.find(piece_text, search_start) if piece_text else -1
        if piece_start < 0:
            continue
        piece_end = piece_start + len(piece_text)
        search_start = piece_end
        if piece_format.has_formatting and piece_text.strip():
            _append_text_run(text_runs, line_text, replace(piece_format, start=piece_start, end=piece_end))
    return tuple(text_runs)


@dataclass(frozen=True)
class ScriptLine:
    """Text of one script line plus how it was laid out in the source file.

    Readers fill only the clues their format provides; the others keep their default.
    These clues are what lets the classifier tell a character name from dialog,
    an indication or a sound design line, whatever the writer's conventions.

    Attributes:
        text: Text of the line, without the line break.
        is_centered: The line is horizontally centered (docx, odt, pdf, fdx).
        is_bold: All the text of the line is bold (docx, odt, fdx).
        is_italic: All the text of the line is italic (docx, odt, fdx).
        is_indented: The line starts further right than normal text (docx, odt, pdf).
        style_name: Paragraph style given by the writer, e.g. "Character" (docx, odt).
        source_element_type: Element type stored in the file itself, e.g. "Dialogue" (fdx).
        continues_previous_line: The file wrapped this line out of the previous one: same paragraph, unless
            the analysis sees a new element start here (pdf, hard-wrapped txt). See `paragraph_joining`.
        runs: Formatted parts of the text, in order, not overlapping (docx, odt, fdx, pdf, fountain).
        format_runs: The user's own formatting of parts of the text (made in the editor).
    """

    text: str
    is_centered: bool = False
    is_bold: bool = False
    is_italic: bool = False
    is_indented: bool = False
    style_name: str = ""
    source_element_type: str = ""
    continues_previous_line: bool = False
    runs: tuple[TextRun, ...] = ()
    format_runs: tuple[FormatRun, ...] = ()

    @property
    def is_all_caps(self) -> bool:
        """True if the line has letters and all of them are upper case (e.g. "DUPONT")."""
        return self.text.isupper()

    @property
    def is_blank(self) -> bool:
        """True if the line has no visible text."""
        return not self.text.strip()

    def joined_with(self, next_line: "ScriptLine") -> "ScriptLine":
        """This line and the next one as one paragraph: texts joined by a space, the runs of both kept.

        The layout clues are this line's (where the paragraph starts), `continues_previous_line` too; bold /
        italic only if both are.
        """
        first_text = self.text.rstrip()
        second_text = next_line.text.lstrip()
        second_start = len(first_text) + 1  # + the joining space
        removed_leading_length = len(next_line.text) - len(second_text)
        joined_text = f"{first_text} {second_text}"
        joined_runs = list(clip_text_runs(self.runs, 0, len(first_text)))
        for text_run in clip_text_runs(next_line.runs, removed_leading_length, len(next_line.text)):
            shifted_run = replace(text_run, start=text_run.start + second_start, end=text_run.end + second_start)
            _append_text_run(joined_runs, joined_text, shifted_run)
        return replace(
            self,
            text=joined_text,
            is_bold=self.is_bold and next_line.is_bold,
            is_italic=self.is_italic and next_line.is_italic,
            runs=tuple(joined_runs),
        )

    def split_soft_line_breaks(self) -> list["ScriptLine"]:
        """Split a paragraph containing soft line breaks (Shift+Enter) into one line each.

        Writers often put a dialog and the next character cue in the same Word
        paragraph, separated by soft breaks: each part must be its own line.
        The parts keep the layout clues of the paragraph and their share of its runs.
        """
        if "\n" not in self.text:
            return [self]
        split_lines = []
        part_start = 0
        for part_text in self.text.split("\n"):
            part_runs = clip_text_runs(self.runs, part_start, part_start + len(part_text))
            split_lines.append(replace(self, text=part_text, runs=part_runs))
            part_start += len(part_text) + 1  # + the line break
        return split_lines


def clip_text_runs(text_runs: tuple[TextRun, ...], start: int, end: int) -> tuple[TextRun, ...]:
    """The runs inside text[start:end], with positions relative to `start` (for a part of a line)."""
    clipped_runs = []
    for text_run in text_runs:
        clipped_start, clipped_end = max(text_run.start, start), min(text_run.end, end)
        if clipped_start < clipped_end:
            clipped_runs.append(replace(text_run, start=clipped_start - start, end=clipped_end - start))
    return tuple(clipped_runs)


def _append_text_run(text_runs: list[TextRun], line_text: str, new_run: TextRun) -> None:
    """Add a run, joined to the previous one when they look the same and only spaces separate them."""
    if text_runs:
        previous_run = text_runs[-1]
        is_touching = not line_text[previous_run.end : new_run.start].strip()
        if is_touching and previous_run.has_same_format(new_run):
            text_runs[-1] = replace(previous_run, end=new_run.end)
            return
    text_runs.append(new_run)
