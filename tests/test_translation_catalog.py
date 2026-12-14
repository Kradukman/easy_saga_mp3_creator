"""The app's texts read from the Qt Linguist source, the placeholder check, and the texts the user rewrote: saved,
read back, and asked before the app's translation."""

from PySide6.QtCore import QCoreApplication

from easy_saga.i18n import LanguageManager
from easy_saga.i18n.translation_catalog import TranslationOverrides, is_translation_safe, read_ts_entries
from easy_saga.ui.application.translation_places import describe_code_places, describe_place, describe_text

SMALL_TS = """<?xml version="1.0" encoding="utf-8"?>
<!DOCTYPE TS>
<TS version="2.1" language="fr_FR">
<context>
    <name>ScriptEditorToolbar</name>
    <message>
        <location filename="../ui/episode/script/editor/script_editor_toolbar.py" line="12"/>
        <location filename="../ui/main_menus.py" line="40"/>
        <source>Bold</source>
        <translation>Gras</translation>
    </message>
    <message>
        <location filename="../ui/common/line_type_presentation.py" line="64"/>
        <source>Scene</source>
        <comment>list tab</comment>
        <translation>Scène</translation>
    </message>
    <message>
        <source>Two lines
of text</source>
        <translation>Deux lignes
de texte</translation>
    </message>
    <message>
        <source>Gone</source>
        <translation type="vanished">Parti</translation>
    </message>
</context>
</TS>
"""

MENU_FILE = ("MainMenus", "&File", "")


def test_the_texts_are_read_with_their_places_and_line_breaks(tmp_path):
    ts_path = tmp_path / "small.ts"
    ts_path.write_text(SMALL_TS, encoding="utf-8")

    bold, scene, two_lines = read_ts_entries(ts_path)  # the vanished text is left out

    assert bold.key == ("ScriptEditorToolbar", "Bold", "") and bold.translation == "Gras"
    assert describe_text(bold) == "Script editor toolbar"
    assert describe_place(bold) == "Episode ▸ Script ▸ Editor, Menu bar"
    assert describe_code_places(bold) == "ui/episode/script/editor/script_editor_toolbar.py:12\nui/main_menus.py:40"
    assert describe_text(scene) == "list tab" and describe_place(scene) == "Several places"
    assert two_lines.source == "Two lines\nof text" and two_lines.translation == "Deux lignes\nde texte"


def test_a_text_keeps_only_the_placeholders_of_its_original():
    assert is_translation_safe("Found {0} characters", "{0} personnages trouvés")
    assert is_translation_safe("Found {0} characters", "Des personnages trouvés")
    assert not is_translation_safe("Found {0} characters", "{1} personnages trouvés")


def test_the_users_texts_are_saved_and_read_back(tmp_path):
    file_path = tmp_path / "translations.json"
    overrides = TranslationOverrides(file_path)
    overrides.set_text("fr", MENU_FILE, "&Dossier")
    overrides.set_text("en", MENU_FILE, "&Files")
    overrides.remove_text("en", MENU_FILE)

    read_back = TranslationOverrides(file_path)
    assert read_back.get_text("fr", MENU_FILE) == "&Dossier"
    assert read_back.get_text("en", MENU_FILE) is None
    assert read_back.count_texts() == 1


def test_a_broken_file_gives_no_texts(tmp_path):
    file_path = tmp_path / "translations.json"
    file_path.write_text("{not json", encoding="utf-8")
    assert TranslationOverrides(file_path).count_texts() == 0


def test_the_users_text_is_asked_before_the_apps_translation(qapp):
    languages = LanguageManager()
    try:
        languages.set_language("fr")
        assert QCoreApplication.translate("MainMenus", "&File") == "&Fichier"
        languages.overrides.set_text("fr", MENU_FILE, "&Dossier")
        assert QCoreApplication.translate("MainMenus", "&File") == "&Dossier"
        assert QCoreApplication.translate("MainMenus", "&Go") == "&Aller"  # not rewritten: the app's translation
        languages.overrides.remove_text("fr", MENU_FILE)
        assert QCoreApplication.translate("MainMenus", "&File") == "&Fichier"
        languages.set_language("en")
        languages.overrides.set_text("en", MENU_FILE, "&Files")
        assert QCoreApplication.translate("MainMenus", "&File") == "&Files"  # English is rewritten too
    finally:
        languages.set_language("en")
        QCoreApplication.instance().removeTranslator(languages.overrides)
