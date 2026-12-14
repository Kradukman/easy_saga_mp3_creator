"""Reaper's installed effect plugins, read from the lists in its resource folder (formats as Reaper writes them)."""

from pathlib import Path

from easy_saga.core.reaper.reaper_install import find_reaper_resource_folder
from easy_saga.core.reaper.reaper_plugins import (
    ALL_PLUGINS,
    CategoryGroup,
    PluginCategory,
    PluginKind,
    ReaperPlugin,
    read_plugin_catalog,
)
from reaper_plugins_fixtures import write_resource_folder


def test_every_effect_is_read_with_its_kind_developer_and_key_and_the_instruments_are_left_out(tmp_path):
    catalog = read_plugin_catalog(write_resource_folder(tmp_path / "REAPER"))

    assert [plugin.display_name for plugin in catalog.plugins] == [
        "AU: AUDelay (Apple)",
        "JS: Delay (Lo-Fi)",
        "JS: Loudness Meter Peak/RMS/LUFS (Cockos)",
        "VST3: Pro-Q 3 (FabFilter)",
        "VST: ReaEQ (Cockos)",
        "VST: ReaFir (FFT EQ+Dynamics Processor) (Cockos)",
    ]
    reaeq = next(plugin for plugin in catalog.plugins if plugin.name == "ReaEQ")
    assert reaeq == ReaperPlugin(PluginKind.VST, "ReaEQ", "Cockos", "reaeq.vst.dylib", "1919247729")
    pro_q = next(plugin for plugin in catalog.plugins if plugin.kind == PluginKind.VST3)
    assert pro_q.uid == "1234{ABCDEF0123456789ABCDEF0123456789}"
    loudness = next(plugin for plugin in catalog.plugins if plugin.key == "analysis/loudness_meter")
    assert loudness.developer == "Cockos"  # known from the VSTs; "(Lo-Fi)" stays in its name


def test_the_categories_are_all_the_kinds_the_developers_and_the_tags(tmp_path):
    catalog = read_plugin_catalog(write_resource_folder(tmp_path / "REAPER"))

    assert [(category.group, category.value) for category in catalog.list_categories()] == [
        (CategoryGroup.ALL, ""),
        (CategoryGroup.KIND, "VST"),
        (CategoryGroup.KIND, "VST3"),
        (CategoryGroup.KIND, "AU"),
        (CategoryGroup.KIND, "JS"),
        (CategoryGroup.DEVELOPER, "Apple"),
        (CategoryGroup.DEVELOPER, "Cockos"),
        (CategoryGroup.DEVELOPER, "FabFilter"),
        (CategoryGroup.CATEGORY, "EQ"),
        (CategoryGroup.CATEGORY, "Tools"),
    ]


def test_a_category_and_the_search_narrow_the_plugins(tmp_path):
    catalog = read_plugin_catalog(write_resource_folder(tmp_path / "REAPER"))

    eq_plugins = catalog.filter_plugins(PluginCategory(CategoryGroup.CATEGORY, "EQ"))
    assert [plugin.name for plugin in eq_plugins] == ["ReaEQ", "ReaFir (FFT EQ+Dynamics Processor)"]
    assert [plugin.name for plugin in catalog.filter_plugins(ALL_PLUGINS, "cockos lou")] == []
    assert [plugin.name for plugin in catalog.filter_plugins(ALL_PLUGINS, "LOUDNESS")] == [
        "Loudness Meter Peak/RMS/LUFS"
    ]
    cockos = catalog.filter_plugins(PluginCategory(CategoryGroup.DEVELOPER, "Cockos"))
    assert len(cockos) == 3


def test_no_reaper_folder_means_no_plugin(tmp_path):
    assert read_plugin_catalog(tmp_path / "nowhere").plugins == ()


def test_reapers_folder_on_each_system(tmp_path):
    assert find_reaper_resource_folder("darwin", tmp_path, {}) == tmp_path / "Library/Application Support/REAPER"
    assert find_reaper_resource_folder("win32", tmp_path, {"APPDATA": "C:/Users/Jo/AppData/Roaming"}) == Path(
        "C:/Users/Jo/AppData/Roaming/REAPER"
    )
    assert find_reaper_resource_folder("linux", tmp_path, {}) == tmp_path / ".config/REAPER"
