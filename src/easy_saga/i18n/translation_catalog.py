"""The app's texts and their translations, as Language ▸ Edit translations… shows them, and the user's changes.

- `read_ts_entries`: every text of the app from the Qt Linguist source (`easy_saga_fr.ts`): where it is written in the
  code, its English original and its French translation.
- `TranslationOverrides`: the texts the user rewrote, in English or in French, kept in a JSON file of the app's data
  folder (they survive an update of the app). It is a translator installed last by `LanguageManager`, so it is asked
  first: a text it does not hold goes on to the app's translation (the .qm file), or stays the English original.
- `is_translation_safe`: a rewritten text keeps only the source's placeholders ("{0}"), else the app would fail to
  show it.
"""

import re
import xml.etree.ElementTree as ElementTree
from dataclasses import dataclass
from pathlib import Path

from PySide6.QtCore import QObject, QTranslator

from easy_saga.core.common.file_writing import read_json_or_none, write_json_atomically

TranslationKey = tuple[str, str, str]  # (context: the class, English source, comment: the disambiguation)
_PLACEHOLDER_PATTERN = re.compile(r"\{[^{}]*\}")
_GONE_TYPES = ("vanished", "obsolete")  # texts no longer in the code


@dataclass(frozen=True)
class TranslationEntry:
    """One text of the app.

    Attributes:
        context: The class (or translation context) that writes it.
        source: The English original.
        comment: The note that tells two same texts apart ("list tab"), often empty.
        translation: Its French translation in the app (empty when there is none).
        locations: Where the code writes it: (file path from `easy_saga/`, line).
    """

    context: str
    source: str
    comment: str
    translation: str
    locations: tuple[tuple[str, int], ...]

    @property
    def key(self) -> TranslationKey:
        """What a translator is asked for this text."""
        return (self.context, self.source, self.comment)


def read_ts_entries(ts_path: Path) -> list[TranslationEntry]:
    """The texts of a Qt Linguist source, in its order, without those gone from the code."""
    entries = []
    for context_element in ElementTree.parse(ts_path).getroot().iter("context"):
        context = context_element.findtext("name", "")
        for message in context_element.iter("message"):
            translation_element = message.find("translation")
            if translation_element is not None and translation_element.get("type") in _GONE_TYPES:
                continue
            locations = tuple(
                (location.get("filename", "").removeprefix("../"), int(location.get("line", "0")))
                for location in message.iter("location")
            )
            entries.append(
                TranslationEntry(
                    context,
                    message.findtext("source", ""),
                    message.findtext("comment", ""),
                    (translation_element.text or "") if translation_element is not None else "",
                    locations,
                )
            )
    return entries


def is_translation_safe(source: str, text: str) -> bool:
    """True when `text` has no placeholder ("{0}") that `source` lacks: the app fills only the source's."""
    return set(_PLACEHOLDER_PATTERN.findall(text)) <= set(_PLACEHOLDER_PATTERN.findall(source))


class TranslationOverrides(QTranslator):
    """The texts the user rewrote, per language; as a translator, it gives those of the app's language."""

    def __init__(self, file_path: Path | None, parent: QObject | None = None) -> None:
        """`file_path`: the JSON file of the user's texts (None: kept only while the app runs)."""
        super().__init__(parent)
        self._file_path = file_path
        self.language = ""  # the app's language: set by `LanguageManager` when it installs this translator
        self._texts_by_language: dict[str, dict[TranslationKey, str]] = {}
        self._load()

    def translate(
        self, context: str, source_text: str, disambiguation: str | None = None, _count: int = -1
    ) -> str | None:
        """The user's text in the app's language, or None: the next translator answers."""
        return self.get_text(self.language, (context, source_text, disambiguation or ""))

    def isEmpty(self) -> bool:
        """Never empty for Qt: installing it then tells every widget to show its texts again."""
        return False

    def get_text(self, language: str, key: TranslationKey) -> str | None:
        """The user's text for that language, or None when the user did not rewrite it."""
        return self._texts_by_language.get(language, {}).get(key)

    def count_texts(self) -> int:
        """How many texts the user rewrote, in every language."""
        return sum(len(texts) for texts in self._texts_by_language.values())

    def set_text(self, language: str, key: TranslationKey, text: str) -> None:
        """Keep the user's text (saved at once)."""
        self._texts_by_language.setdefault(language, {})[key] = text
        self._save()

    def remove_text(self, language: str, key: TranslationKey) -> None:
        """Back to the app's text (saved at once)."""
        if self._texts_by_language.get(language, {}).pop(key, None) is not None:
            self._save()

    def _load(self) -> None:
        saved = read_json_or_none(self._file_path, "translations") if self._file_path is not None else None
        if not isinstance(saved, dict):
            return
        for language, saved_texts in saved.items():
            if not isinstance(saved_texts, list):
                continue
            self._texts_by_language[language] = {
                (saved_text["context"], saved_text["source"], saved_text["comment"]): saved_text["text"]
                for saved_text in saved_texts
                if isinstance(saved_text, dict) and _is_saved_text(saved_text)
            }

    def _save(self) -> None:
        if self._file_path is None:
            return
        write_json_atomically(
            self._file_path,
            {
                language: [
                    {"context": context, "source": source, "comment": comment, "text": text}
                    for (context, source, comment), text in texts.items()
                ]
                for language, texts in self._texts_by_language.items()
            },
            indent=1,
        )


def _is_saved_text(saved_text: dict) -> bool:
    return all(isinstance(saved_text.get(field_name), str) for field_name in ("context", "source", "comment", "text"))
