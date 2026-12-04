"""The sound library's database added to Reaper's Media Explorer (reaper.ini), once, other lines untouched."""

from easy_saga.core.reaper.reaper_install import is_reaper_installed
from easy_saga.core.application.sound_library.reaper_database import (
    DATABASE_FILE_NAME,
    add_database_to_ini,
    get_database_path,
    is_database_registered,
    register_database,
)

REAPER_INI = (
    "[REAPER]\r\nlastproject=/a.rpp\r\n[reaper_sexplorer]\r\ndocked=0\r\nNbShortcuts=8\r\n"
    "Shortcut7=00.ReaperFileList\r\nShortcutT7=DB: unnamed database\r\nvisible=1\r\n[other]\r\nx=1\r\n"
)


def test_the_database_becomes_the_next_shortcut():
    registered_text = add_database_to_ini(REAPER_INI)
    assert registered_text == (
        "[REAPER]\r\nlastproject=/a.rpp\r\n[reaper_sexplorer]\r\ndocked=0\r\nNbShortcuts=9\r\n"
        "Shortcut7=00.ReaperFileList\r\nShortcutT7=DB: unnamed database\r\nvisible=1\r\n"
        f"Shortcut8={DATABASE_FILE_NAME}\r\nShortcutT8=DB: Easy Saga sound library\r\n[other]\r\nx=1\r\n"
    )
    assert add_database_to_ini(registered_text) is None


def test_a_missing_section_is_added():
    assert add_database_to_ini("[REAPER]\nx=1\n") == (
        f"[REAPER]\nx=1\n[reaper_sexplorer]\nNbShortcuts=1\nShortcut0={DATABASE_FILE_NAME}\n"
        "ShortcutT0=DB: Easy Saga sound library\n"
    )


def test_register_in_a_resource_folder(tmp_path):
    assert not is_reaper_installed(tmp_path)
    (tmp_path / "reaper.ini").write_bytes(REAPER_INI.encode())
    assert is_reaper_installed(tmp_path) and not is_database_registered(tmp_path)
    assert register_database(tmp_path)
    assert is_database_registered(tmp_path)
    assert not register_database(tmp_path)
    assert get_database_path(tmp_path) == tmp_path / "MediaDB" / DATABASE_FILE_NAME
