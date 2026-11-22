"""Rushes ▸ Characters: each character's dialogs with their takes, and a dialog's takes as clip blocks."""

from pathlib import Path

import numpy
import soundfile
from PySide6.QtCore import Qt
from PySide6.QtGui import QKeySequence
from PySide6.QtTest import QTest
from PySide6.QtWidgets import QApplication, QPushButton

from easy_saga.audio.srt_file import SubtitleSegment
from easy_saga.core.episode.rushes.rush_gain import GainPassage, RushGain, with_gain_added
from easy_saga.core.episode.rushes.rush_transcript import TakeKind, build_rush_transcript
from easy_saga.core.episode.script.editing.script_elements import ScriptElement, analyze_script_elements
from easy_saga.core.episode.script.script_element_type import ScriptElementType
from easy_saga.ui.common import speech_model_download
from easy_saga.core.episode.rushes.script_dialogs import DialogLine
from easy_saga.ui.common.theme.active_theme import current_tokens
from easy_saga.ui.episode.rushes.characters.similar_clips_table import (
    BUTTON_COLUMN,
    LINKED_TO_COLUMN,
    RUSH_COLUMN,
    SIMILARITY_COLUMN,
    START_COLUMN,
    TEXT_COLUMN,
)
from easy_saga.ui.episode.rushes.characters.character_dialog_lists import (
    LINE_TEXT_COLUMN,
    CharacterDialogLists,
    get_completeness_token,
)
from easy_saga.ui.episode.rushes.dialog_picker_dialog import DialogPickerDialog
from easy_saga.ui.episode.rushes.rushes_section import CHARACTERS_TAB_INDEX, RushesSection
from test_rushes_tab import _drag_up_on_waveform

SAMPLE_RATE = 16000
SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 1"),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Hello all."),
    ScriptElement(ScriptElementType.CHARACTER, "NELI"),
    ScriptElement(ScriptElementType.DIALOG, "Par ici, vite ! La porte est fermée."),
    ScriptElement(ScriptElementType.CHARACTER, "JOE"),
    ScriptElement(ScriptElementType.DIALOG, "Attends-moi, je ne vois rien."),
]
CLIPS = (
    SubtitleSegment(0.5, 1.5, "Hello all."),
    SubtitleSegment(2.0, 4.0, "Par ici, vite ! La porte est fermée."),
    SubtitleSegment(4.5, 5.5, "Par ici, vite"),  # a bad take of the same dialog
    SubtitleSegment(6.0, 7.5, "Attends-moi, je ne vois rien."),
)


def _build_section(qtbot, tmp_path, monkeypatch, script=SCRIPT, clips=CLIPS):
    monkeypatch.setattr(speech_model_download, "is_speech_model_downloaded", lambda: True)
    rush_path = tmp_path / "take.wav"
    rush_seconds = int(clips[-1].end_seconds) + 2
    soundfile.write(str(rush_path), numpy.zeros(SAMPLE_RATE * rush_seconds, dtype="float32"), SAMPLE_RATE)
    section = RushesSection((str(rush_path),), (build_rush_transcript(rush_path, "fr", clips),))
    qtbot.addWidget(section)
    section.resize(1200, 800)
    section.show()
    rushes_tab = section.rushes_tab
    qtbot.waitUntil(lambda: rushes_tab.blocks and rushes_tab.blocks[0].is_loaded(), timeout=10000)
    rushes_tab.set_script(analyze_script_elements(script, Path("episode.fountain")))
    rushes_tab.dialog_linking.link_now()
    qtbot.waitUntil(lambda: rushes_tab.get_rush_transcripts()[0].clip_marks[0].link is not None, timeout=5000)
    section.show_tab(CHARACTERS_TAB_INDEX)
    return section


def _view_rows(list_view):
    """The rows shown by a list view (sorted, filtered), as tuples of cell values."""
    proxy_model = list_view.model()
    return [
        tuple(proxy_model.index(row, column).data() for column in range(proxy_model.columnCount()))
        for row in range(proxy_model.rowCount())
    ]


def test_characters_are_listed_with_their_dialogs_and_takes(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    dialog_lists = section.characters_tab.dialog_lists

    assert _view_rows(dialog_lists.characters_view) == [("JOE", 2, 2), ("NELI", 1, 2)]
    assert section.view_selector.view_buttons["characters"].text() == "Characters (2)"
    assert section.view_selector.view_buttons["rushes"].text() == "Rushes (1)"

    section.characters_tab.select_character("NELI")

    assert _view_rows(dialog_lists.dialogs_view) == [("SCÈNE 1", "Par ici, vite ! La porte est fermée.", 2)]


def test_the_lists_look_and_search_like_script_characters(qtbot, tmp_path, monkeypatch):
    dialog_lists = _build_section(qtbot, tmp_path, monkeypatch).characters_tab.dialog_lists
    characters_view = dialog_lists.characters_view
    assert characters_view.alternatingRowColors() and characters_view.isSortingEnabled()

    dialog_lists.character_search_field.setText("ne")
    assert _view_rows(characters_view) == [("NELI", 1, 2)]

    dialog_lists.character_search_field.setText("")
    dialog_lists.select_character("JOE")
    dialog_lists.dialog_search_field.setText("attends")
    assert [row[1] for row in _view_rows(dialog_lists.dialogs_view)] == ["Attends-moi, je ne vois rien."]

    dialog_lists.dialogs_view.setCurrentIndex(dialog_lists.dialogs_view.model().index(0, LINE_TEXT_COLUMN))
    QTest.keySequence(dialog_lists.dialogs_view, QKeySequence(QKeySequence.StandardKey.Copy))
    assert QApplication.clipboard().text() == "Attends-moi, je ne vois rien."


def test_a_click_on_a_dialog_shows_its_takes_as_clip_blocks(qtbot, tmp_path, monkeypatch):
    characters_tab = _build_section(qtbot, tmp_path, monkeypatch).characters_tab
    characters_tab.select_character("NELI")

    characters_tab.choose_dialog(0)

    clip_blocks = characters_tab.takes_panel.clip_blocks
    assert [clip_block.segment.text for clip_block in clip_blocks] == [
        "Par ici, vite ! La porte est fermée.",
        "Par ici, vite",
    ]
    takes_title = characters_tab.takes_panel.takes_section.header_button.text()
    assert takes_title == "Takes of NELI: Par ici, vite ! La porte est fermée. (2)"
    good_take, bad_take = clip_blocks
    assert good_take.get_chosen_kind() == TakeKind.GOOD and bad_take.get_chosen_kind() == TakeKind.BAD
    visible_start, visible_end = good_take.waveform_view.get_visible_time_range()
    assert (visible_start, visible_end) == (1.0, 5.0)  # the clip and a second on each side
    assert good_take.waveform_view.get_clip_band() == (2.0, 4.0)


def test_a_clip_playing_past_its_end_goes_back_to_its_start(qtbot, tmp_path, monkeypatch):
    characters_tab = _build_section(qtbot, tmp_path, monkeypatch).characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    clip_block = characters_tab.takes_panel.clip_blocks[0]
    monkeypatch.setattr(clip_block.playback, "is_playing", lambda: True)

    clip_block._on_position_changed(4.02)  # just past the clip's end, while playing

    assert clip_block.playback.get_position_seconds() == 2.0  # back to its start


def test_kind_text_and_unlink_made_on_a_clip_go_to_the_rushes_transcript(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    good_take, bad_take = characters_tab.takes_panel.clip_blocks

    bad_take.kind_buttons.button(2).click()  # Not a take
    good_take.text_field.setText("Par ici, vite ! La porte est fermée à clé.")
    good_take.text_field.editingFinished.emit()

    transcript = section.rushes_tab.get_rush_transcripts()[0]
    assert (transcript.clip_marks[2].kind, transcript.clip_marks[2].is_kind_set_by_user) == (TakeKind.NOT_A_TAKE, True)
    assert transcript.segments[1].text == "Par ici, vite ! La porte est fermée à clé."

    bad_take.unlink_button.click()

    assert len(characters_tab.takes_panel.clip_blocks) == 1
    assert section.rushes_tab.get_rush_transcripts()[0].clip_marks[2].link is None


def test_a_take_kinded_blooper_leaves_the_dialogs_takes(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    _good_take, bad_take = characters_tab.takes_panel.clip_blocks
    assert [button.text() for button in bad_take.kind_buttons.buttons()][4:] == ["Outtake", "Blooper"]

    bad_take.kind_buttons.button(5).click()  # Blooper: set aside, kept for the bloopers

    assert [clip_block.segment.text for clip_block in characters_tab.takes_panel.clip_blocks] == [
        "Par ici, vite ! La porte est fermée."
    ]
    assert section.rushes_tab.get_rush_transcripts()[0].clip_marks[2].kind == TakeKind.BLOOPER


def _drop_clip_edge(clip_block, edge_index, seconds):
    """Drag an edge of the clip band to `seconds` and let it go."""
    clip_edge = clip_block.waveform_view._clip_band.lines[edge_index]
    clip_edge.setValue(seconds)
    clip_edge.sigPositionChangeFinished.emit(clip_edge)


def test_shortening_a_clip_saves_its_new_end_in_the_transcript(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    good_take = characters_tab.takes_panel.clip_blocks[0]

    _drop_clip_edge(good_take, 1, 3.5)  # half a second shorter

    assert section.rushes_tab.get_rush_transcripts()[0].segments[1] == SubtitleSegment(
        2.0, 3.5, "Par ici, vite ! La porte est fermée."
    )
    assert good_take.times_label.text().startswith("00:00:02.000 – 00:00:03.500")
    rushes_table = section.rushes_tab.blocks[0].transcript_panel.transcript_view
    assert rushes_table.item(1, 1).text() == "00:00:03.500"  # the Rushes tab shows it too


def test_extending_a_clip_past_the_view_shows_more_of_the_waveform(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    good_take = characters_tab.takes_panel.clip_blocks[0]
    assert good_take.waveform_view.get_visible_time_range() == (1.0, 5.0)

    _drop_clip_edge(good_take, 0, 0.5)  # extended to before the view's start

    visible_start, _visible_end = good_take.waveform_view.get_visible_time_range()
    assert visible_start < 0.5
    assert section.rushes_tab.get_rush_transcripts()[0].segments[1].start_seconds == 0.5


def _row_button(similar_clips_table, row, text):
    """The Play or Link here button of a row of the similar clips."""
    buttons = similar_clips_table.cellWidget(row, BUTTON_COLUMN).findChildren(QPushButton)
    return next(button for button in buttons if button.text() == text)


def test_a_similar_clip_not_linked_is_linked_here_in_one_click(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    rushes_tab = section.rushes_tab
    bad_take_row = 2
    rushes_tab.blocks[0].transcript_panel.unlink(bad_take_row)  # "Par ici, vite" left without a dialog
    characters_tab.refresh()
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    similar_clips_table = characters_tab.takes_panel.similar_clips_table
    assert len(characters_tab.takes_panel.clip_blocks) == 1
    assert similar_clips_table.rowCount() == 1
    assert similar_clips_table.item(0, TEXT_COLUMN).text() == "Par ici, vite"
    assert similar_clips_table.item(0, LINKED_TO_COLUMN).text() == "not linked"
    assert similar_clips_table.item(0, SIMILARITY_COLUMN).text() == "60 %"
    assert not characters_tab.takes_panel.similar_clips_section.header_button.isChecked()  # it has a take: folded

    _row_button(similar_clips_table, 0, "Link here").click()

    assert len(characters_tab.takes_panel.clip_blocks) == 2
    assert rushes_tab.get_rush_transcripts()[0].clip_marks[bad_take_row].is_link_set_by_user


def test_move_to_another_line_links_the_clip_to_the_chosen_dialog(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    bad_take = characters_tab.takes_panel.clip_blocks[1]

    def choose_joes_last_dialog(picker):
        picker.dialogs_table.selectRow(2)  # JOE: Attends-moi, je ne vois rien.
        return True

    monkeypatch.setattr(DialogPickerDialog, "exec", choose_joes_last_dialog)

    bad_take.move_button.click()

    assert [clip_block.segment.text for clip_block in characters_tab.takes_panel.clip_blocks] == [
        "Par ici, vite ! La porte est fermée."
    ]
    moved_link = section.rushes_tab.get_rush_transcripts()[0].clip_marks[2].link
    assert moved_link.line_text == "Attends-moi, je ne vois rien."


def test_the_time_codes_of_a_clip_and_its_playback_can_be_selected(qtbot, tmp_path, monkeypatch):
    characters_tab = _build_section(qtbot, tmp_path, monkeypatch).characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    clip_block = characters_tab.takes_panel.clip_blocks[0]

    assert clip_block.times_label.textInteractionFlags() & Qt.TextInteractionFlag.TextSelectableByMouse
    assert not clip_block.transport_bar.time_code_field.isReadOnly()  # a field: selectable, and a time can be typed


def test_a_time_typed_in_a_clip_block_counts_from_the_clips_start(qtbot, tmp_path, monkeypatch):
    characters_tab = _build_section(qtbot, tmp_path, monkeypatch).characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    clip_block = characters_tab.takes_panel.clip_blocks[0]  # 2.0 to 4.0 s in its rush
    time_code_field = clip_block.transport_bar.time_code_field

    time_code_field.setText("0.5")
    time_code_field.returnPressed.emit()

    qtbot.waitUntil(lambda: clip_block.playback.get_position_seconds() == 2.5, timeout=5000)


def test_a_clip_shows_its_rushs_volume_and_a_drag_changes_only_its_passage(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    rushes_tab = section.rushes_tab
    rush_path = rushes_tab.blocks[0].rush_path
    rushes_tab.set_rush_gain(rush_path, with_gain_added(RushGain(), 0.0, 1.0, 3.0))
    characters_tab = section.characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    good_take, bad_take = characters_tab.takes_panel.clip_blocks
    assert good_take.volume.rush_gain.passages == (GainPassage(0.0, 1.0, 3.0),)

    good_take.waveform_view.gain_change_requested.emit(2.0, 4.0, 6.0, True)  # a drag on the clip (2.0–4.0)

    expected_passages = (GainPassage(0.0, 1.0, 3.0), GainPassage(2.0, 4.0, 6.0))
    assert rushes_tab.get_rush_gain(rush_path).passages == expected_passages  # the Rushes tab's block too
    assert bad_take.volume.rush_gain.passages == expected_passages  # the other clip of the same rush
    assert good_take.waveform_view._get_gain_span() == (2.0, 4.0)

    reset_clip = next(
        action for action in good_take.build_waveform_menu().actions() if action.text() == "Reset volume of the clip"
    )
    reset_clip.trigger()
    assert rushes_tab.get_rush_gain(rush_path).passages == (GainPassage(0.0, 1.0, 3.0),)


def test_a_real_vertical_drag_on_a_clip_changes_its_volume(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    good_take = characters_tab.takes_panel.clip_blocks[0]
    qtbot.waitUntil(lambda: good_take.waveform_view.isVisible())  # laid out on screen, as when the user sees it

    _drag_up_on_waveform(good_take.waveform_view, 3.0, 24)  # the mouse hovers the clip band, then drags up

    (passage,) = good_take.volume.rush_gain.passages
    assert (passage.start_seconds, passage.end_seconds) == (2.0, 4.0)
    assert 4.5 <= passage.gain_db <= 7.0
    rush_path = section.rushes_tab.blocks[0].rush_path
    assert section.rushes_tab.get_rush_gain(rush_path) == good_take.volume.rush_gain


COMPLETENESS_DIALOGS = (
    DialogLine(2, "JOE", "SCÈNE 1", "Hello all."),
    DialogLine(4, "NELI", "SCÈNE 1", "Par ici !"),
    DialogLine(6, "JOE", "SCÈNE 1", "On y va."),
    DialogLine(8, "LUC", "SCÈNE 1", "Trois jedis."),
    DialogLine(10, "JOE", "SCÈNE 1", "Attends-moi."),
)
COMPLETENESS_TAKES = {4: [("/take.wav", 1)], 2: [("/take.wav", 0), ("/take.wav", 2)]}  # JOE: 1 of 3, NELI: all


def _completeness_lists(qtbot):
    dialog_lists = CharacterDialogLists()
    qtbot.addWidget(dialog_lists)
    dialog_lists.set_dialogs(COMPLETENESS_DIALOGS, COMPLETENESS_TAKES)
    return dialog_lists


def test_a_character_is_red_without_takes_orange_when_some_dialogs_miss_green_when_all_are_recorded(qtbot):
    assert [get_completeness_token(*counts) for counts in ((0, 2), (1, 3), (2, 2))] == ["danger", "warning", "success"]
    dialog_lists = _completeness_lists(qtbot)

    name_items = [dialog_lists.characters_model.item(row, 0) for row in range(3)]
    marks = [name_item.icon().pixmap(16, 16).toImage().pixelColor(8, 8).name() for name_item in name_items]
    assert marks == [current_tokens().warning, current_tokens().success, current_tokens().danger]  # JOE, NELI, LUC
    assert name_items[0].toolTip() == "1 of 3 dialogs recorded"


def test_next_missing_dialog_goes_through_the_characters_dialogs_without_a_take(qtbot):
    dialog_lists = _completeness_lists(qtbot)
    chosen_texts = []
    dialog_lists.dialog_chosen.connect(lambda dialog_line: dialog_line and chosen_texts.append(dialog_line.text))
    dialog_lists.select_character("JOE")
    assert dialog_lists.next_missing_button.text() == "Next missing dialog (2)"

    for _click in range(3):
        dialog_lists.next_missing_button.click()

    assert chosen_texts == ["On y va.", "Attends-moi.", "On y va."]  # back to the first after the last
    dialog_lists.select_character("NELI")
    assert not dialog_lists.next_missing_button.isEnabled()


LUC_SCRIPT = [
    ScriptElement(ScriptElementType.SCENE, "SCÈNE 1"),
    ScriptElement(ScriptElementType.CHARACTER, "LUC"),
    ScriptElement(ScriptElementType.DIALOG, "Tu viens avec moi sur la planète rouge ?"),
    ScriptElement(ScriptElementType.CHARACTER, "LUC"),
    ScriptElement(ScriptElementType.DIALOG, "Et maintenant ? Où va-t'on ?"),
    ScriptElement(ScriptElementType.CHARACTER, "LUC"),
    ScriptElement(ScriptElementType.DIALOG, "Il faut réparer le vaisseau avant demain."),
]
LUC_CLIPS = (
    SubtitleSegment(0.0, 3.0, "Tu viens avec moi sur la planète rouge ?"),
    SubtitleSegment(5.0, 8.4, "Et alors maintenant"),  # reworded, in two lines: no take of the dialog is found
    SubtitleSegment(9.1, 10.1, "Où est-ce qu'on va ?"),
    SubtitleSegment(13.0, 16.0, "Il faut réparer le vaisseau avant demain."),
)


def test_a_dialog_without_take_shows_its_possible_takes_to_play_and_link(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch, LUC_SCRIPT, LUC_CLIPS)
    characters_tab = section.characters_tab
    characters_tab.select_character("LUC")
    characters_tab.dialog_lists.next_missing_button.click()  # "Et maintenant ? Où va-t'on ?"
    takes_panel = characters_tab.takes_panel
    similar_clips_table = takes_panel.similar_clips_table
    texts = [similar_clips_table.item(row, TEXT_COLUMN).text() for row in range(similar_clips_table.rowCount())]

    assert takes_panel.similar_clips_section.header_button.isChecked()  # open: the dialog has no take
    assert takes_panel.similar_clips_section.header_button.text().startswith("Possible takes (")
    assert texts[0] == "Et alors maintenant + Où est-ce qu'on va ?"  # the best: the two lines together
    played = []
    monkeypatch.setattr(section.rushes_tab.blocks[0], "play_clip", lambda start, end: played.append((start, end)))
    _row_button(similar_clips_table, 0, "Play").click()
    assert played == [(5.0, 10.1)]

    _row_button(similar_clips_table, 0, "Link here").click()

    joined_transcript = section.rushes_tab.get_rush_transcripts()[0]
    assert joined_transcript.segments[1].text == "Et alors maintenant Où est-ce qu'on va ?"
    assert joined_transcript.clip_marks[1].link.line_text == "Et maintenant ? Où va-t'on ?"
    assert len(takes_panel.clip_blocks) == 1


def test_a_similar_clip_says_where_it_is_and_the_dialog_it_is_linked_to(qtbot, tmp_path, monkeypatch):
    section = _build_section(qtbot, tmp_path, monkeypatch)
    characters_tab = section.characters_tab
    joes_last_dialog = section.rushes_tab.dialog_linking.dialog_lines[-1]
    section.rushes_tab.blocks[0].transcript_panel.link_to(2, joes_last_dialog)  # "Par ici, vite": not NELI's now
    characters_tab.refresh()
    characters_tab.select_character("NELI")
    characters_tab.choose_dialog(0)
    similar_clips_table = characters_tab.takes_panel.similar_clips_table

    assert similar_clips_table.item(0, RUSH_COLUMN).text() == "take.wav"
    assert similar_clips_table.item(0, START_COLUMN).text() == "00:00:04.500"
    assert similar_clips_table.item(0, LINKED_TO_COLUMN).text() == "JOE: Attends-moi, je ne vois rien."
