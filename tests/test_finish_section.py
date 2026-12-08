"""Finish: the finished episode's audio file shared by its tabs, the tags proposed and written, the subtitles
checked, saved as an SRT, and analysed from a saved transcript."""

from dataclasses import replace
from pathlib import Path

import numpy
import soundfile
from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDropEvent
from PySide6.QtWidgets import QFileDialog

from easy_saga.audio.srt_file import SubtitleSegment, read_srt
from easy_saga.core.episode.finish.episode_tags import EpisodeTags
from easy_saga.core.episode.finish.final_subtitles import FinalSubtitles, SubtitleRow, SubtitleStatus
from easy_saga.core.episode.finish.finish_script_items import SubtitleKind
from easy_saga.core.episode.finish.mp3_tags import read_mp3_tags
from easy_saga.core.episode.rushes.rush_transcript import build_rush_transcript
from easy_saga.core.project.project_model import Episode
from easy_saga.ui.episode.finish import final_analysis_runner
from easy_saga.ui.episode.finish import srt_page as srt_page_module
from easy_saga.ui.episode.finish.finish_section import FinishSection
from easy_saga.ui.episode.finish.tags_page import TagContext
from finish_script_fixtures import analyze_finish_script

_ROWS = (
    SubtitleRow(1.0, 3.0, SubtitleKind.DIALOG, SubtitleStatus.MATCHED, "Joris", "Bravo Ossatueur !", 4),
    SubtitleRow(3.5, 3.5, SubtitleKind.CHARACTER_SOUND, SubtitleStatus.SOUND_GUESSED, "Ossatueur", "(Cri)", 6,
                is_checked=False),
)  # fmt: skip


def _write_mp3(tmp_path: Path) -> Path:
    audio_path = tmp_path / "Episode 1.mp3"
    soundfile.write(str(audio_path), numpy.zeros(16000 * 4, dtype="float32"), 16000, format="MP3")
    return audio_path


def _bare_episode(tmp_path: Path) -> Episode:
    analyzed_script = analyze_finish_script(tmp_path)
    return Episode("e1", "Episode 1", analyzed_script, analyzed_script)


def _build_section(qtbot, tmp_path: Path, **finish_fields) -> FinishSection:
    analyzed_script = analyze_finish_script(tmp_path)
    episode = replace(Episode("e1", "Episode 1", analyzed_script, analyzed_script), **finish_fields)
    context = TagContext("La finale", 1, 3, [EpisodeTags(artist="Piwil", album="Pokémon")], "Projet", ["Fox", "Zoé"])
    section = FinishSection(episode, lambda: context)
    qtbot.addWidget(section)
    section.set_script(analyzed_script)
    return section


def test_an_audio_file_dropped_on_the_feature_is_the_episodes_for_both_tabs(qtbot, tmp_path: Path):
    section = _build_section(qtbot, tmp_path)
    audio_path = _write_mp3(tmp_path)
    mime_data = QMimeData()
    mime_data.setUrls([QUrl.fromLocalFile(str(audio_path))])
    drop_event = QDropEvent(QPointF(5, 5), Qt.DropAction.CopyAction, mime_data, Qt.MouseButton.LeftButton,
                            Qt.KeyboardModifier.NoModifier)  # fmt: skip

    with qtbot.waitSignal(section.changed):
        section.audio_box.file_drop.eventFilter(section, drop_event)

    assert section.save_into(_bare_episode(tmp_path)).final_audio_path == str(audio_path)
    assert section.tags_page.write_button.isEnabled()
    assert section.srt_page.analyse_button.isEnabled()


def test_the_tags_are_proposed_then_written_into_the_mp3(qtbot, tmp_path: Path):
    audio_path = _write_mp3(tmp_path)
    section = _build_section(qtbot, tmp_path, final_audio_path=str(audio_path))

    section.show_tab(0)
    section.tags_page.refresh_if_needed()
    section.tags_page.genre_field.setText("Audio drama")
    section.tags_page.genre_field.textEdited.emit("Audio drama")
    section.tags_page.write_button.click()

    assert read_mp3_tags(audio_path) == EpisodeTags(
        title="La finale", artist="Piwil", album="Pokémon", track_number=2, track_total=3, genre="Audio drama",
        actors=("Fox", "Zoé"),
    )  # fmt: skip
    assert "written" in section.tags_page.status_label.text()


def test_the_srt_is_saved_once_every_row_is_checked(qtbot, tmp_path: Path, monkeypatch):
    audio_path = _write_mp3(tmp_path)
    section = _build_section(qtbot, tmp_path, final_audio_path=str(audio_path), final_subtitles=FinalSubtitles(_ROWS))
    srt_page = section.srt_page
    assert not srt_page.export_button.isEnabled() and srt_page.next_button.isEnabled()

    srt_page.go_to_next_to_check()
    assert srt_page.table.chosen_row.index == 1
    with qtbot.waitSignal(srt_page.subtitles_changed):
        srt_page.table.checked_chosen.emit([1], True)
    assert srt_page.export_button.isEnabled()

    srt_path = tmp_path / "Episode 1.srt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_arguments: (str(srt_path), ""))
    with qtbot.waitSignal(srt_page.srt_path_changed):
        srt_page.export_button.click()

    texts = [segment.text for segment in read_srt(srt_path.read_text(encoding="utf-8"))]
    assert texts == ["Joris: Bravo Ossatueur !", "Ossatueur: (Cri)"]
    assert section.save_into(_bare_episode(tmp_path)).final_srt_path == str(srt_path)


def test_a_text_typed_in_the_table_is_saved(qtbot, tmp_path: Path):
    section = _build_section(qtbot, tmp_path, final_subtitles=FinalSubtitles(_ROWS))

    with qtbot.waitSignal(section.changed):
        section.srt_page.table.text_edited.emit(0, "Bravo !")

    saved_rows = section.save_into(_bare_episode(tmp_path)).final_subtitles.rows
    assert (saved_rows[0].text, saved_rows[0].is_edited) == ("Bravo !", True)


def test_the_analysis_of_a_transcribed_episode_finds_its_subtitles(qtbot, tmp_path: Path):
    audio_path = _write_mp3(tmp_path)
    transcript = replace(
        build_rush_transcript(audio_path, "fr", ()),
        segments=(SubtitleSegment(0.5, 2.0, "Bravo Ossatueur, on a gagné le tournoi !"),),
    )
    section = _build_section(qtbot, tmp_path, final_audio_path=str(audio_path), final_transcript=transcript)

    with qtbot.waitSignal(section.srt_page.subtitles_changed, timeout=10000):
        section.srt_page.analyse_button.click()

    shown = [row.build_shown_text() for row in section.srt_page.subtitles.rows]
    assert "Joris: Bravo Ossatueur, on a gagné le tournoi !" in shown
    assert section.srt_page.subtitles.signature


class _FakeVoiceEmbedder:
    """A voice per line: line N's signature is [N, 1] made unit (no real model)."""

    def __init__(self) -> None:
        self.computed_count = 0

    def compute_signatures(self, _audio_path, clip_times, on_progress, _is_cancelled):
        self.computed_count += 1
        on_progress(100)
        rows = numpy.array([[float(index), 1.0] for index in range(len(clip_times))], dtype="float32")
        return rows / numpy.linalg.norm(rows, axis=1, keepdims=True)


def test_who_speaks_each_line_is_found_once_and_saved_with_the_episode(qtbot, tmp_path: Path, monkeypatch):
    audio_path = _write_mp3(tmp_path)
    transcript = replace(
        build_rush_transcript(audio_path, "fr", ()),
        segments=(SubtitleSegment(0.5, 2.0, "Bravo Ossatueur, on a gagné le tournoi !"),),
    )
    fake_embedder = _FakeVoiceEmbedder()
    monkeypatch.setattr(final_analysis_runner, "is_voice_model_downloaded", lambda: True)
    monkeypatch.setattr(final_analysis_runner, "get_shared_voice_embedder", lambda: fake_embedder)
    section = _build_section(qtbot, tmp_path, final_audio_path=str(audio_path), final_transcript=transcript)

    with qtbot.waitSignal(section.srt_page.subtitles_changed, timeout=10000):
        section.srt_page.analyse_button.click()
    saved_voices = section.save_into(_bare_episode(tmp_path)).final_voices
    with qtbot.waitSignal(section.srt_page.subtitles_changed, timeout=10000):
        section.srt_page.analyse_button.click()

    assert saved_voices is not None and saved_voices.signatures.shape == (1, 2)
    assert fake_embedder.computed_count == 1  # reused the second time


def test_without_the_voice_model_the_analysis_goes_on_and_says_so(qtbot, tmp_path: Path, monkeypatch):
    audio_path = _write_mp3(tmp_path)
    transcript = replace(
        build_rush_transcript(audio_path, "fr", ()),
        segments=(SubtitleSegment(0.5, 2.0, "Bravo Ossatueur, on a gagné le tournoi !"),),
    )
    monkeypatch.setattr(final_analysis_runner, "is_voice_model_downloaded", lambda: False)
    monkeypatch.setattr(srt_page_module, "is_voice_model_downloaded", lambda: False)
    section = _build_section(qtbot, tmp_path, final_audio_path=str(audio_path), final_transcript=transcript)

    with qtbot.waitSignal(section.srt_page.subtitles_changed, timeout=10000):
        section.srt_page.analyse_button.click()

    assert section.save_into(_bare_episode(tmp_path)).final_voices is None
    assert "voice model" in section.srt_page.models_note_label.text()


_QUICK_ROWS = (
    SubtitleRow(61.42, 61.52, SubtitleKind.DIALOG, SubtitleStatus.MATCHED, "Joris", "Hein ? Que…", 4),
    SubtitleRow(61.52, 61.52, SubtitleKind.SOUND_DESIGN, SubtitleStatus.SOUND_FOUND, "", "(Bruit de sable)", 5),
)


def test_the_quick_lines_are_grouped_in_the_srt_unless_turned_off(qtbot, tmp_path: Path, monkeypatch):
    audio_path = _write_mp3(tmp_path)
    section = _build_section(
        qtbot, tmp_path, final_audio_path=str(audio_path), final_subtitles=FinalSubtitles(_QUICK_ROWS)
    )
    srt_page = section.srt_page
    srt_path = tmp_path / "Episode 1.srt"
    monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *_arguments: (str(srt_path), ""))

    srt_page.export_button.click()
    grouped = [segment.text for segment in read_srt(srt_path.read_text(encoding="utf-8"))]
    srt_page.grouping_choices.group_check_box.setChecked(False)
    srt_page.save_button.click()
    apart = [segment.text for segment in read_srt(srt_path.read_text(encoding="utf-8"))]

    assert grouped == ["- Joris: Hein ? Que…\n- (Bruit de sable)"]
    assert apart == ["Joris: Hein ? Que…", "(Bruit de sable)"]
