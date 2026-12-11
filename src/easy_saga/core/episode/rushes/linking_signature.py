"""What a linking of the clips was computed from, in one short text: the same signature at the next opening means the
saved links are already the linking's answer, so it is not run again (seconds saved on a big episode).

It covers everything the linking reads: the transcripts (their clips and the marks they hold, the user's included),
the script's dialogs, the casting (who plays whom), the matching settings, the configuration's rules, and whether the
text model was there for
the improvisations.
"""

import hashlib

from easy_saga.core.common.configuration.active import get_configuration
from easy_saga.core.common.configuration.rules_signature import sign_rules
from easy_saga.core.episode.rushes.dialog_matching import MatchingSettings
from easy_saga.core.episode.rushes.rush_transcript import RushTranscript
from easy_saga.core.episode.rushes.script_dialogs import DialogLine


def compute_linking_signature(
    transcripts: tuple[RushTranscript, ...],
    dialog_lines: tuple[DialogLine, ...],
    actor_ids_by_speaker: dict[str, str],
    matching_settings: MatchingSettings,
    is_text_model_used: bool,
) -> str:
    """The signature of everything a linking reads (see the module's docstring)."""
    linking_inputs = (
        transcripts,
        dialog_lines,
        sorted(actor_ids_by_speaker.items()),
        matching_settings,
        is_text_model_used,
    )
    rushes = get_configuration().rushes
    rules = sign_rules("linking", (rushes.matching, rushes.coverage, rushes.improvisation))
    if rules:  # not those of the first signatures: what was signed then is not linked again
        linking_inputs = (*linking_inputs, rules)
    return hashlib.sha1(repr(linking_inputs).encode("utf-8")).hexdigest()
