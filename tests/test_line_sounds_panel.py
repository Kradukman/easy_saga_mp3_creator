"""The chosen script lines and their players: in order, a few at a time, what plays goes on."""

from PySide6.QtWidgets import QWidget

from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.core.episode.sound_design.sound_cues import SoundCue
from easy_saga.ui.common.line_sounds.line_sounds_panel import LINES_PER_STEP, PLAYERS_PER_STEP, LineSoundsPanel
from easy_saga.ui.common.line_sounds.line_sounds_source import LineSoundsSource


class _FakePlayer(QWidget):
    def __init__(self, sound: str) -> None:
        super().__init__()
        self.sound = sound
        self.is_released = False

    def release(self) -> None:
        self.is_released = True


class _FakeSource(LineSoundsSource):
    """Its lines' sounds, by the line's text."""

    def __init__(self, line_class: type) -> None:
        super().__init__()
        self._line_class = line_class
        self.sounds: dict[str, list[str]] = {}
        self.shown_lines = []
        self.are_players_current = True

    def has_sounds_for(self, line):
        return isinstance(line, self._line_class)

    def list_sounds(self, line):
        return self.sounds.get(line.text, [])

    def get_player_key(self, sound):
        return sound

    def build_player(self, section, sound):
        return _FakePlayer(sound)

    def update_player(self, player, section, sound):
        return self.are_players_current

    def get_title(self, line, player_count):
        return f"{line.text} ({player_count})"

    def get_empty_text(self, line):
        return "nothing"

    def on_shown(self, line):
        self.shown_lines.append(line)


def _build_panel(qtbot):
    panel = LineSoundsPanel()
    takes, sounds = _FakeSource(DialogLine), _FakeSource(SoundCue)
    panel.sources += [takes, sounds]
    qtbot.addWidget(panel)
    panel.show()
    return panel, takes, sounds


def _dialogs(count):
    return tuple(DialogLine(number, "JOE", "", f"Oui {number}") for number in range(count))


def _list_sounds(panel):
    return [player.sound for player in panel.players]


def test_dialogs_and_sounds_each_from_its_source(qtbot):
    panel, takes, sounds = _build_panel(qtbot)
    assert panel.hint_label.isVisible()
    takes.sounds, sounds.sounds = {"Oui 0": ["take 1", "take 2"]}, {"porte": ["door"]}
    panel.show_lines((*_dialogs(2), SoundCue(4, "porte", ())))
    assert [section.header_button.text() for section in panel.sections] == ["Oui 0 (2)", "Oui 1 (0)", "porte (1)"]
    assert _list_sounds(panel) == ["take 1", "take 2", "door"]
    assert panel.sections[1].empty_label.text() == "nothing" and not panel.sections[0].empty_label.isVisible()
    assert not panel.hint_label.isVisible() and sounds.shown_lines == [SoundCue(4, "porte", ())]


def test_the_players_still_listed_stay_in_their_order_the_others_stop(qtbot):
    panel, takes, _sounds = _build_panel(qtbot)
    takes.sounds = {"Oui 0": ["a", "b", "c"]}
    panel.show_lines(_dialogs(1))
    first, second, third = panel.players
    takes.sounds = {"Oui 0": ["c", "new", "a"]}
    panel.refresh()
    assert panel.players[0] is third and panel.players[2] is first and second.is_released
    assert _list_sounds(panel) == ["c", "new", "a"]

    takes.are_players_current = False  # what they show has changed
    panel.refresh()
    assert third.is_released and _list_sounds(panel) == ["c", "new", "a"]


def test_a_line_moved_by_the_script_or_among_others_keeps_its_players(qtbot):
    panel, takes, _sounds = _build_panel(qtbot)
    takes.sounds = {"Oui 0": ["a"], "Oui 1": ["b"]}
    panel.show_lines(_dialogs(1))
    [player] = panel.players
    moved = DialogLine(8, "JOE", "", "Oui 0")
    panel.show_lines((moved,))
    assert panel.players == [player] and panel.sections[0].line == moved
    panel.show_lines((DialogLine(1, "JOE", "", "Oui 1"), moved))
    assert panel.players[1] is player
    panel.show_lines(())
    assert player.is_released and panel.sections == [] and panel.hint_label.isVisible()


def test_a_whole_script_is_shown_a_few_lines_at_a_time(qtbot):
    panel, takes, _sounds = _build_panel(qtbot)
    dialogs = _dialogs(200)
    takes.sounds = {dialog.text: [f"{dialog.text} {take}" for take in range(3)] for dialog in dialogs[:30]}
    panel.show_lines(dialogs[:30])
    assert PLAYERS_PER_STEP <= len(panel.players) < PLAYERS_PER_STEP + 3
    assert panel.more_button.text() == "Show more lines (23)"
    panel.more_button.click()
    assert len(panel.players) == 42
    panel.show_lines(dialogs[:30])  # shown again (an edit): as many stay
    assert len(panel.players) == 42
    takes.sounds = {}
    panel.show_lines(dialogs)
    assert len(panel.sections) <= LINES_PER_STEP


def test_all_the_players_of_one_line_are_shown(qtbot):
    panel, takes, _sounds = _build_panel(qtbot)
    takes.sounds = {"Oui 0": [str(number) for number in range(35)]}
    panel.show_lines(_dialogs(1))
    assert len(panel.players) == 35 and not panel.more_button.isVisible()
