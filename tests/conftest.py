"""Shared pytest setup: headless Qt and isolated settings."""

import gc
import os
import sys

import pytest
from PySide6.QtCore import QSettings, QStandardPaths, Qt, QThreadPool
from PySide6.QtGui import QGuiApplication, QPalette
from PySide6.QtWidgets import QMessageBox

from easy_saga.core.common.configuration.active import set_configuration
from easy_saga.ml.model_files import (
    SOUND_MODELS,
    SPEECH_MODEL,
    are_models_downloaded,
    get_model_folder,
    is_model_downloaded,
)
from easy_saga.ui.application.sound_library import reaper_export
from easy_saga.ui.common import model_download, speech_transcription
from easy_saga.ui.common.ai_models import MODELS_FOLDER_ENVIRONMENT_VARIABLE, get_models_folder
from easy_saga.ui.common.color_theme import COLOR_THEME_SETTING
from easy_saga.ui.common.reaper import reaper_osc_listener, reaper_settings
from easy_saga.ui.common.theme import active_theme

# Run Qt without opening real windows (works on CI and over SSH too).
# Set before pytest-qt creates the QApplication, which is all that matters.
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
if sys.platform == "win32" and "WINDIR" in os.environ:
    # Offscreen Qt on Windows looks for fonts in its own empty folder: without the system's, every letter is a box
    # (PDFs without text, widgets twice as wide).
    os.environ.setdefault("QT_QPA_FONTDIR", os.path.join(os.environ["WINDIR"], "Fonts"))


@pytest.fixture(autouse=True, scope="session")
def isolated_qt_settings(qapp):
    """Store QSettings written by tests apart from the user's real app settings."""
    qapp.setOrganizationName("EasySagaTests")
    qapp.setApplicationName("Easy Saga MP3 Creator Tests")


@pytest.fixture(autouse=True)
def isolated_app_data_folder(monkeypatch, tmp_path):
    """Files the app saves (e.g. type corrections) go to a temporary folder, not the user's."""
    app_data_folder = tmp_path / "app_data"
    monkeypatch.setattr(QStandardPaths, "writableLocation", lambda _location: str(app_data_folder))
    return app_data_folder


@pytest.fixture(autouse=True)
def shipped_configuration():
    """Each test starts with the values shipped with the app, whatever another test's project changed."""
    set_configuration(None)
    yield
    set_configuration(None)


@pytest.fixture(autouse=True)
def no_last_project():
    """Each test starts like a first launch: no setting left by another test (no last project, default shortcuts,
    tree, colors, panels, montage choices…). The tests' settings are their own (`isolated_qt_settings`)."""
    QSettings().clear()


@pytest.fixture(autouse=True)
def fresh_theme_list():
    """Each test reads the theme files again (a test may add a user theme)."""
    active_theme._themes.clear()
    yield
    active_theme._themes.clear()


@pytest.fixture(autouse=True)
def default_look_after_theme_tests(qapp):
    """A test that applied a theme (dark…) leaves the next tests the default look: no stylesheet, default palette."""
    yield
    if qapp.styleSheet() or active_theme._active_theme is not None:
        QSettings().remove("appearance")
        active_theme._active_theme = None
        qapp.setStyleSheet("")
        qapp.setPalette(QPalette())


@pytest.fixture(autouse=True)
def no_blocking_message_boxes(monkeypatch):
    """A message box would wait forever for a click (e.g. "Save the project?" when a test window closes).

    Tests that check the answer patch these again with their own.
    """
    monkeypatch.setattr(QMessageBox, "question", lambda *args: QMessageBox.StandardButton.Discard)
    monkeypatch.setattr(QMessageBox, "warning", lambda *args: QMessageBox.StandardButton.Ok)


@pytest.fixture(autouse=True)
def no_real_ai_models(monkeypatch):
    """GUI tests never run the real AI models (only `real_ai_models_folder` gives them)."""
    monkeypatch.delenv(MODELS_FOLDER_ENVIRONMENT_VARIABLE, raising=False)


@pytest.fixture(autouse=True)
def no_real_reaper(monkeypatch, tmp_path):
    """Tests never write to nor start the Reaper of this computer: its resource folder is an empty temporary one, its
    program is not there (Open in Reaper falls back to the system's app, which the tests replace)."""
    monkeypatch.setattr(reaper_export, "read_reaper_resource_folder", lambda: tmp_path / "no_reaper")
    monkeypatch.setattr(reaper_settings, "get_default_reaper_program", lambda: tmp_path / "no_reaper" / "reaper")


@pytest.fixture(autouse=True)
def fresh_reaper_osc_listener():
    """Each test gets its own Reaper listener (one for the whole app): the port is closed after the test."""
    yield
    if reaper_osc_listener._listener is not None:
        reaper_osc_listener._listener.stop()
    reaper_osc_listener._listener = None
    reaper_settings._notifier = None


@pytest.fixture(autouse=True, scope="session")
def garbage_collected_on_main_thread():
    """As in the app (ui/common/main_thread_garbage_collector.py): a background task must never collect Qt objects."""
    gc.disable()
    yield
    gc.enable()


@pytest.fixture(autouse=True)
def fresh_speech_transcription():
    """Each test gets its own speech-to-text queue and model download (they are shared by the whole app)."""
    yield
    if speech_transcription._shared_transcription is not None:
        speech_transcription._shared_transcription.cancel_all()
    speech_transcription._shared_transcription = None
    model_download._shared_download = None


@pytest.fixture(autouse=True)
def finished_background_tasks(qapp):
    """Wait for the background tasks of a test, then collect its garbage on the main thread."""
    yield
    QThreadPool.globalInstance().waitForDone()
    qapp.processEvents()
    gc.collect()


@pytest.fixture(scope="session")
def real_ai_models_folder(qapp):
    """Folder of the AI models downloaded by the app (or $EASY_SAGA_MODELS_FOLDER); skip when missing.

    Session scope: it runs before the per-test app data isolation, under the real app name.
    """
    qapp.setOrganizationName("EasySaga")
    qapp.setApplicationName("Easy Saga MP3 Creator")
    models_folder = get_models_folder()
    qapp.setOrganizationName("EasySagaTests")
    qapp.setApplicationName("Easy Saga MP3 Creator Tests")
    if not are_models_downloaded(models_folder):
        pytest.skip("AI models not downloaded (Tools > AI analysis…)")
    return models_folder


@pytest.fixture(scope="session")
def real_speech_model_folder(qapp):
    """Folder of the speech model downloaded by the app (Tools > Speech to text…); skip when missing."""
    qapp.setOrganizationName("EasySaga")
    qapp.setApplicationName("Easy Saga MP3 Creator")
    models_folder = get_models_folder()
    qapp.setOrganizationName("EasySagaTests")
    qapp.setApplicationName("Easy Saga MP3 Creator Tests")
    if not is_model_downloaded(SPEECH_MODEL, models_folder):
        pytest.skip("speech model not downloaded (Tools > Speech to text…)")
    return get_model_folder(SPEECH_MODEL, models_folder)


@pytest.fixture(scope="session")
def real_sound_models_folder(qapp):
    """Folder of the sound library's models (Tools > Sound analysis…); skip when missing."""
    qapp.setOrganizationName("EasySaga")
    qapp.setApplicationName("Easy Saga MP3 Creator")
    models_folder = get_models_folder()
    qapp.setOrganizationName("EasySagaTests")
    qapp.setApplicationName("Easy Saga MP3 Creator Tests")
    if not all(is_model_downloaded(model_spec, models_folder) for model_spec in SOUND_MODELS):
        pytest.skip("sound models not downloaded (Tools > Sound analysis…)")
    return models_folder


class RecordingStyleHints:
    """Stand-in for QStyleHints that remembers the last requested color scheme."""

    def __init__(self, real_style_hints) -> None:
        self.requested_color_scheme = None
        self._real_style_hints = real_style_hints

    def setColorScheme(self, color_scheme: Qt.ColorScheme) -> None:
        self.requested_color_scheme = color_scheme

    def accessibility(self):
        """The real accessibility hints (the system's contrast preference)."""
        return self._real_style_hints.accessibility()


@pytest.fixture
def recording_style_hints(monkeypatch, qapp):
    """The color scheme requests of the app, recorded (the offscreen platform ignores them)."""
    style_hints = RecordingStyleHints(QGuiApplication.styleHints())
    monkeypatch.setattr(QGuiApplication, "styleHints", lambda: style_hints)
    yield style_hints
    QSettings().remove(COLOR_THEME_SETTING)
