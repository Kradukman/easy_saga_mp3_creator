"""The rush transcript panel's help with clips the speech to text cut or the user made: a new clip (lines joined, a
line split, a line written by hand) is linked at once between its neighbours' dialogs, and the lines that seem to
be one take are told to the view (a background and a tooltip) so the user joins them.

The rules are in `core/episode/rushes/new_clip_linking.py`; this collaborator gives them the casting and translates
what the view shows.
"""

from collections.abc import Callable

from PySide6.QtCore import QObject

from easy_saga.core.episode.rushes.dialog_coverage import find_excluded_speakers
from easy_saga.core.episode.rushes.new_clip_linking import find_split_takes, link_new_clip
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.rushes.script_dialogs import DialogLine

CastingGetter = Callable[[], dict[str, str]]  # the actor of each speaker of the script


class RushSplitTakes(QObject):
    """Links new clips and finds the split takes of one rush's transcript."""

    def __init__(self, parent: QObject) -> None:
        super().__init__(parent)
        self._get_casting: CastingGetter = dict

    def set_casting_getter(self, get_casting: CastingGetter) -> None:
        """Give what reads the casting (who plays whom)."""
        self._get_casting = get_casting

    def get_casting(self) -> dict[str, str]:
        """The actor of each speaker of the script ("" when not cast)."""
        return self._get_casting()

    def link_new_clips(
        self, transcript: RushTranscript, rows: tuple[int, ...], dialog_lines: tuple[DialogLine, ...]
    ) -> RushTranscript:
        """The transcript with these new clips linked, in order (each one is a place for the next)."""
        if not dialog_lines:
            return transcript
        excluded_by_voice = find_excluded_speakers(transcript, dialog_lines, self._get_casting())
        for row in rows:
            excluded = excluded_by_voice.get(transcript.clip_marks[row].voice, frozenset())
            transcript = link_new_clip(transcript, row, dialog_lines, excluded)
        return transcript

    def describe_split_takes(
        self, transcript: RushTranscript, dialog_lines: tuple[DialogLine, ...]
    ) -> list[tuple[int, int, str]]:
        """(first row, last row, tooltip) of each group of lines that seems to be one take."""
        if not dialog_lines:
            return []
        described = []
        for split_take in find_split_takes(transcript, dialog_lines):
            dialog_line = split_take.dialog_line
            tooltip = self.tr(
                "These lines seem to be one take of {0}: {1} ({2} %).\n"
                "Join them: right-click ▸ Join with the next line, then link the new line if needed."
            ).format(dialog_line.speaker, dialog_line.text, round(split_take.similarity * 100))
            described.append((split_take.first_row, split_take.last_row, tooltip))
        return described
