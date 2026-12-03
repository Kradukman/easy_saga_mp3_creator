"""A track's effects as Reaper writes them in a project: its `<FXCHAIN>` chunk.

Each plugin is written as Reaper names and finds it (`core/common/reaper_plugins.py`), without saved settings: Reaper
loads it with its defaults. Per plugin: `BYPASS 0 0 0`, its chunk (`<VST "VST: ReaEQ (Cockos)" reaeq.vst.dylib 0 ""
1919247729 "">`, `<AU "AU: AUDelay (Apple)" "Apple: AUDelay" "">`, `<JS path "">`), then `FLOATPOS 0 0 0 0`, its
`FXID {guid}` and `WAK 0 0`.
"""

import uuid

from easy_saga.core.common.reaper_plugins import PluginKind, ReaperPlugin
from easy_saga.core.common.reaper_text import quote_for_reaper


def write_fx_chain(plugins: tuple[ReaperPlugin, ...], indent: str, indent_step: str) -> list[str]:
    """The `<FXCHAIN>` chunk of a track whose settings are indented by `indent` (nothing without plugins)."""
    if not plugins:
        return []
    inner_indent = indent + indent_step
    lines = [f"{indent}<FXCHAIN", f"{inner_indent}SHOW 0", f"{inner_indent}LASTSEL 0", f"{inner_indent}DOCKED 0"]
    for plugin in plugins:
        lines.extend(
            [
                f"{inner_indent}BYPASS 0 0 0",
                f"{inner_indent}{_write_plugin_opening(plugin)}",
                f"{inner_indent}>",
                f"{inner_indent}FLOATPOS 0 0 0 0",
                f"{inner_indent}FXID {{{str(uuid.uuid4()).upper()}}}",
                f"{inner_indent}WAK 0 0",
            ]
        )
    lines.append(f"{indent}>")
    return lines


def _write_plugin_opening(plugin: ReaperPlugin) -> str:
    """The first line of a plugin's chunk: what Reaper needs to find and load it."""
    display_name = quote_for_reaper(plugin.display_name)
    key = quote_for_reaper(plugin.key)
    if plugin.kind in (PluginKind.VST, PluginKind.VST3):
        return f'<VST {display_name} {key} 0 "" {plugin.uid} ""'
    if plugin.kind == PluginKind.AU:
        return f'<AU {display_name} {key} ""'
    return f'<JS {key} ""'
