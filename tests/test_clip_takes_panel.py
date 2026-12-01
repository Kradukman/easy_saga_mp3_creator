"""The takes of the chosen dialogs: a heading each when there are several, shown a few at a time."""

from PySide6.QtWidgets import QWidget

from easy_saga.ui.episode.rushes.characters.clip_takes_panel import (
    DIALOGS_PER_STEP,
    TAKES_PER_STEP,
    ClipTakesPanel,
    DialogTakes,
)


class _FakeBlock(QWidget):
    def __init__(self, row: int) -> None:
        super().__init__()
        self.row = row

    def release(self) -> None:
        pass


def _build_panel(qtbot):
    panel = ClipTakesPanel(lambda _rush_path, row: _FakeBlock(row))
    qtbot.addWidget(panel)
    panel.show()
    return panel


def _dialogs(count, takes_per_dialog):
    return [
        DialogTakes(f"JOE: {number}", tuple(("/a.wav", number * 10 + take) for take in range(takes_per_dialog)))
        for number in range(count)
    ]


def test_several_dialogs_have_a_heading_each_those_without_a_take_say_it(qtbot):
    panel = _build_panel(qtbot)
    panel.show_takes([DialogTakes("JOE: Oui.", (("/a.wav", 1),)), DialogTakes("NELI: Non.", ())])
    assert [heading.text() for heading in panel._dialog_headings] == ["JOE: Oui.", "NELI: Non. (no take)"]
    assert [block.row for block in panel.clip_blocks] == [1] and not panel.hint_label.isVisible()
    assert not panel.more_button.isVisible()

    panel.show_takes([DialogTakes("NELI: Non.", ())])
    assert panel._dialog_headings == [] and panel.hint_label.isVisible()


def test_a_whole_script_selected_is_shown_a_few_takes_at_a_time(qtbot):
    panel = _build_panel(qtbot)
    dialogs = _dialogs(30, 3)
    panel.show_takes(dialogs)
    assert TAKES_PER_STEP <= len(panel.clip_blocks) < TAKES_PER_STEP + 3
    assert panel.more_button.text() == "Show more dialogs (23)"
    panel.more_button.click()
    shown_count = len(panel.clip_blocks)
    assert shown_count == 42
    panel.show_takes(dialogs)  # an edit of a take: as many stay shown
    assert len(panel.clip_blocks) == shown_count
    panel.show_takes(_dialogs(500, 0))
    assert len(panel._dialog_headings) == DIALOGS_PER_STEP


def test_all_the_takes_of_one_dialog_are_shown(qtbot):
    panel = _build_panel(qtbot)
    panel.show_takes(_dialogs(1, 35))
    assert len(panel.clip_blocks) == 35 and not panel.more_button.isVisible()
