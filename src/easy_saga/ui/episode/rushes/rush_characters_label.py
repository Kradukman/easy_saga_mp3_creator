"""The characters of a rush, in its block's header: "Luc 93 % · MIKE POWEL 71 % +2", the most takes first.

The percentage is the character's completeness in the episode (its dialogs with a take, in any rush), shown once the
rush's completeness is analysed (its button, or automatically). A click on a character then asks for its missing
dialogs; "+N" opens a menu of the other characters. The tooltip lists every
character with its takes in this rush and its recorded dialogs.
"""

import html

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QCursor
from PySide6.QtWidgets import QLabel, QMenu

from easy_saga.core.episode.rushes.character_completeness import CharacterCompleteness
from easy_saga.ui.common.context_menu import show_menu
from easy_saga.ui.common.theme.style_state import set_text_role

SHOWN_CHARACTERS = 3  # names in the header; the others are counted ("+2")
_MORE_CHARACTERS_LINK = "more"


class RushCharactersLabel(QLabel):
    """The rush's characters with their completeness; a click on one asks for its missing dialogs."""

    missing_dialogs_requested = Signal(object)  # the CharacterCompleteness clicked

    def __init__(self) -> None:
        super().__init__()
        set_text_role(self, "section")
        self.setTextFormat(Qt.TextFormat.RichText)
        self.linkActivated.connect(self._on_link_clicked)
        self._speakers: list[tuple[str, int]] = []
        self._completeness_by_speaker: dict[str, CharacterCompleteness] = {}

    def show_speakers(self, speakers: list[tuple[str, int]]) -> None:
        """The characters of the rush's takes, with their takes, the most first."""
        self._speakers = speakers
        self.retranslate()

    def show_completeness(self, completenesses: list[CharacterCompleteness]) -> None:
        """Each character's completeness in the episode (from every rush)."""
        self._completeness_by_speaker = {completeness.speaker: completeness for completeness in completenesses}
        self.retranslate()

    def clear_completeness(self) -> None:
        """Not analysed (yet): the names only, a click does nothing."""
        self._completeness_by_speaker = {}
        self.retranslate()

    def get_speakers(self) -> list[str]:
        """The characters shown, in order."""
        return [speaker for speaker, _take_count in self._speakers]

    def get_plain_text(self) -> str:
        """What the label reads, without its links ("Luc 93 % · Han 10 % +2")."""
        names = [self._describe(speaker) for speaker in self.get_speakers()[:SHOWN_CHARACTERS]]
        hidden_count = len(self._speakers) - SHOWN_CHARACTERS
        return " · ".join(names) + (f" +{hidden_count}" if hidden_count > 0 else "")

    def retranslate(self) -> None:
        """Links once the completeness is analysed (a click shows the missing dialogs); plain names before."""
        if not self._completeness_by_speaker:
            self.setText(html.escape(self.get_plain_text()))
        else:
            name_links = [
                f'<a href="{speaker_index}">{html.escape(self._describe(speaker))}</a>'
                for speaker_index, speaker in enumerate(self.get_speakers()[:SHOWN_CHARACTERS])
            ]
            hidden_count = len(self._speakers) - SHOWN_CHARACTERS
            more_link = f' <a href="{_MORE_CHARACTERS_LINK}">+{hidden_count}</a>' if hidden_count > 0 else ""
            self.setText(" · ".join(name_links) + more_link)
        tooltip_lines = [self._describe_takes(speaker, take_count) for speaker, take_count in self._speakers]
        if self._speakers and self._completeness_by_speaker:
            tooltip_lines.append(self.tr("Click a character to see the dialogs still to record"))
        elif self._speakers:
            tooltip_lines.append(self.tr("Analyse completeness to see the dialogs still to record"))
        self.setToolTip("\n".join(tooltip_lines))

    def _describe(self, speaker: str) -> str:
        completeness = self._completeness_by_speaker.get(speaker)
        return speaker if completeness is None else f"{speaker} {completeness.percent} %"

    def _describe_takes(self, speaker: str, take_count: int) -> str:
        takes_text = self.tr("1 take") if take_count == 1 else self.tr("{0} takes").format(take_count)
        completeness = self._completeness_by_speaker.get(speaker)
        if completeness is None:
            return f"{speaker}: {takes_text}"
        return self.tr("{0}: {1}, {2} of {3} dialogs recorded").format(
            speaker, takes_text, completeness.recorded_count, completeness.total
        )

    def _on_link_clicked(self, link: str) -> None:
        """A name: its missing dialogs; "+N": a menu of the other characters."""
        if link != _MORE_CHARACTERS_LINK:
            self._request_missing_dialogs(self.get_speakers()[int(link)])
            return
        names_menu = QMenu(self)
        for speaker in self.get_speakers()[SHOWN_CHARACTERS:]:
            names_menu.addAction(self._describe(speaker), lambda chosen=speaker: self._request_missing_dialogs(chosen))
        show_menu(names_menu, QCursor.pos())

    def _request_missing_dialogs(self, speaker: str) -> None:
        if (completeness := self._completeness_by_speaker.get(speaker)) is not None:
            self.missing_dialogs_requested.emit(completeness)
