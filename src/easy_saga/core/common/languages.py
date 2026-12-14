"""The languages a script is written and dictated in, one list for the app: the spelling dictionaries, the dictation's
cues and spoken line-type names, the interface's languages and the translation editor all read it.

A new language starts here; then its dictionary (`spelling_dictionaries.py`), each line type's spoken names
(`LineTypeSpec.dictation_names`) and its interface translation (`i18n/`).
"""

ENGLISH, FRENCH = "en", "fr"
SCRIPT_LANGUAGES = (ENGLISH, FRENCH)
