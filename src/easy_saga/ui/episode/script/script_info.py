"""The texts of the info row below the script: where it comes from, and the writing convention found."""

from pathlib import Path

from PySide6.QtCore import QCoreApplication

from easy_saga.core.episode.script.analysis.character_cue_parsing import CharacterCueStyle
from easy_saga.core.episode.script.classified_script import AnalyzedScript
from easy_saga.core.project.project_model import EpisodeSource


def describe_script_source(source: EpisodeSource | None, is_text_edited: bool) -> str:
    """ "Imported from episode1.docx (edited)", or "Script typed in the app"."""
    if source is None:
        return QCoreApplication.translate("ScriptInfo", "Script typed in the app")
    edited_suffix = QCoreApplication.translate("ScriptInfo", " (edited)") if is_text_edited else ""
    source_name = Path(source.original_path).name
    return QCoreApplication.translate("ScriptInfo", "Imported from {0}").format(source_name) + edited_suffix


def describe_script_format(analyzed_script: AnalyzedScript) -> str:
    """The convention of the character cues found, and the number of characters."""
    format_profile = analyzed_script.format_profile
    cue_style_descriptions = {
        CharacterCueStyle.NAME_LINE_WITH_COLON: QCoreApplication.translate("ScriptInfo", "“Name :” on its own line"),
        CharacterCueStyle.CENTERED_NAME_LINE: QCoreApplication.translate("ScriptInfo", "centered names"),
        CharacterCueStyle.UPPERCASE_NAME_LINE: QCoreApplication.translate("ScriptInfo", "UPPERCASE names"),
        CharacterCueStyle.INLINE: QCoreApplication.translate("ScriptInfo", "“Name{0} dialog” on one line").format(
            format_profile.inline_separator.rstrip()
        ),
        CharacterCueStyle.NATIVE: QCoreApplication.translate(
            "ScriptInfo", "typed elements (editor, Fountain, Final Draft)"
        ),
        CharacterCueStyle.NONE: QCoreApplication.translate("ScriptInfo", "no character convention found"),
    }
    return QCoreApplication.translate("ScriptInfo", "Format: {0} · {1} characters").format(
        cue_style_descriptions[format_profile.cue_style], len(analyzed_script.character_names)
    )
