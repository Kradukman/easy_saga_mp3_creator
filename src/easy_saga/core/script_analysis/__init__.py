"""Script analysis: everything about reading and analyzing a saga script (no GUI code here)."""

from easy_saga.core.script_analysis.loaded_script import LoadedScript
from easy_saga.core.script_analysis.script_loader import (
    SUPPORTED_SCRIPT_EXTENSIONS,
    UnsupportedScriptFormatError,
    is_supported_script_file,
    load_script,
)
from easy_saga.core.script_analysis.script_line import ScriptLine

__all__ = [
    "SUPPORTED_SCRIPT_EXTENSIONS",
    "LoadedScript",
    "ScriptLine",
    "UnsupportedScriptFormatError",
    "is_supported_script_file",
    "load_script",
]
