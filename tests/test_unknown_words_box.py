"""Tools ▸ Sound analysis… ▸ Words to check: find the unknown words, take the proposals, add them to the glossary."""

from types import SimpleNamespace

from PySide6.QtCore import Qt

from easy_saga.ui.application.sound_library import unknown_words_box
from easy_saga.ui.application.sound_library.sound_analysis_dialog import SoundAnalysisDialog
from easy_saga.ui.application.sound_library.sound_analysis_settings import get_glossary_text


def _build_dialog(qtbot, texts, monkeypatch, has_model):
    monkeypatch.setattr(unknown_words_box, "is_model_downloaded", lambda _spec, _folder: has_model)
    shared_models = SimpleNamespace(label_reranker=SimpleNamespace(model=None))
    monkeypatch.setattr(unknown_words_box, "get_shared_ai_models", lambda: shared_models)
    monkeypatch.setattr(
        unknown_words_box,
        "propose_english_words",
        lambda words, _answerer, on_proposed: {word: on_proposed(word, f"{word}-en") for word in words},
    )
    dialog = SoundAnalysisDialog()
    qtbot.addWidget(dialog)
    dialog.unknown_words_box.set_texts_getter(lambda: (texts, frozenset({"powel"})))
    return dialog


def _rows(box):
    table = box.word_table
    return [
        (table.item(row, 0).text(), table.item(row, 1).text(), table.item(row, 0).checkState() == Qt.CheckState.Checked)
        for row in range(table.rowCount())
    ]


def test_proposed_words_are_added_to_the_glossary(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, ["sabord_01", "sabord_02", "cambuse", "Powel", "porte"], monkeypatch, has_model=True)
    box = dialog.unknown_words_box
    box.find_button.click()
    qtbot.waitUntil(lambda: _rows(box) == [("sabord", "sabord-en", True), ("cambuse", "cambuse-en", True)])
    box.word_table.item(1, 1).setText("storeroom")  # the user corrects a proposal
    box.word_table.item(0, 0).setCheckState(Qt.CheckState.Unchecked)  # and keeps one only
    box.add_button.click()
    assert _rows(box) == [("sabord", "sabord-en", False)]
    assert dialog.tag_settings_box.glossary_field.toPlainText() == "cambuse = storeroom"
    qtbot.waitUntil(lambda: get_glossary_text() == "cambuse = storeroom")  # saved a moment later


def test_without_the_model_the_english_is_typed(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, ["sabord"], monkeypatch, has_model=False)
    box = dialog.unknown_words_box
    box.find_button.click()
    assert _rows(box) == [("sabord", "", False)]
    assert "Type the English" in box.status_label.text()
    box.word_table.item(0, 0).setCheckState(Qt.CheckState.Checked)
    box.add_button.click()  # no English: nothing added
    assert dialog.tag_settings_box.glossary_field.toPlainText() == ""


def test_nothing_unknown(qtbot, monkeypatch):
    dialog = _build_dialog(qtbot, ["pas_neige", "door"], monkeypatch, has_model=True)
    dialog.unknown_words_box.find_button.click()
    assert dialog.unknown_words_box.status_label.text().startswith("Every word")
