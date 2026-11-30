"""Drops of files watched one way: which drags are accepted, the outline while hovering, pass-through to a text view."""

from pathlib import Path

from PySide6.QtCore import QMimeData, QPointF, Qt, QUrl
from PySide6.QtGui import QDragEnterEvent, QDropEvent
from PySide6.QtWidgets import QPlainTextEdit, QWidget

from easy_saga.ui.common.file_drop import FileDrop, list_local_dropped_paths


_kept_mime_data = []  # an event does not own its mime data: kept alive while the test reads it


def _mime_data(*urls):
    mime_data = QMimeData()
    _kept_mime_data.append(mime_data)
    mime_data.setUrls([QUrl(url) if "://" in url else QUrl.fromLocalFile(url) for url in urls])
    return mime_data


def _drag(mime_data):
    return QDragEnterEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, mime_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )


def _drop(mime_data):
    return QDropEvent(
        QPointF(10, 10), Qt.DropAction.CopyAction, mime_data, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier
    )


def _is_audio(path):
    return path.suffix == ".wav"


def test_only_local_files_all_accepted_are_dropped():
    both_audio = _drag(_mime_data("/a.wav", "/b.wav"))
    assert list_local_dropped_paths(both_audio, _is_audio) == [Path("/a.wav"), Path("/b.wav")]
    assert list_local_dropped_paths(_drag(_mime_data("/a.wav", "/b.txt")), _is_audio) == []
    assert list_local_dropped_paths(_drag(_mime_data("https://x.org/a.wav")), _is_audio) == []
    assert list_local_dropped_paths(_drag(_mime_data()), _is_audio) == []


def test_an_accepted_drag_outlines_the_target_and_its_drop_gives_the_files(qtbot):
    target = QWidget()
    qtbot.addWidget(target)
    file_drop = FileDrop(target, lambda event: list_local_dropped_paths(event, _is_audio))
    assert target.acceptDrops()

    refused_drag = _drag(_mime_data("/notes.txt"))
    assert file_drop.eventFilter(target, refused_drag)
    assert not refused_drag.isAccepted() and not target.property("dropTarget")

    file_drop.eventFilter(target, _drag(_mime_data("/rain.wav")))
    assert target.property("dropTarget")
    with qtbot.waitSignal(file_drop.files_dropped) as dropped:
        file_drop.eventFilter(target, _drop(_mime_data("/rain.wav")))
    assert dropped.args == [[Path("/rain.wav")]]
    assert not target.property("dropTarget")


def test_a_drag_refused_over_a_pass_through_widget_goes_on_to_it(qtbot):
    target = QWidget()
    text_view = QPlainTextEdit(target)
    qtbot.addWidget(target)
    file_drop = FileDrop(target, lambda event: list_local_dropped_paths(event, _is_audio))
    file_drop.watch(text_view, is_pass_through=True)
    text_data = QMimeData()
    _kept_mime_data.append(text_data)
    text_data.setText("copied lines")
    assert not file_drop.eventFilter(text_view, _drag(text_data))  # the text view takes it
    assert file_drop.eventFilter(text_view, _drag(_mime_data("/rain.wav")))  # files: the drop takes them
