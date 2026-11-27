"""The words of the user's file names and sound-design lines that the glossary does not know yet.

They are proposed in Tools ▸ Sound analysis… ("Words to check"), so the user can give each its English words and add
it to their glossary. A piece counts when it has at least `SHORTEST_WORD` letters and is neither known
(`file_name_words.is_known_word`: the glossary with its forms and typos, an English word, a generic word), nor a French
little word (`FRENCH_LITTLE_WORDS`), nor one of the words to ignore (e.g. the characters' names). Most frequent first.
"""

from collections import Counter

from easy_saga.core.application.sound_library.file_name_words import cut_pieces, is_known_word

SHORTEST_WORD = 3
FRENCH_LITTLE_WORDS = frozenset(
    {
        "les", "des", "une", "aux", "ils", "elle", "elles", "nous", "vous", "leur", "leurs", "son", "ses", "sur",
        "sous", "dans", "avec", "pour", "par", "sans", "chez", "vers", "entre", "qui", "que", "quoi", "dont", "est",
        "sont", "etait", "fait", "font", "tres", "plus", "moins", "puis", "alors", "mais", "donc", "comme", "tout",
        "tous", "toute", "toutes", "encore", "deja", "aussi", "bien", "peu", "trop", "lui", "eux", "cet", "cette",
        "ces", "mon", "ton", "mes", "tes", "notre", "votre", "nos", "vos", "ici", "ensuite", "pendant", "avant",
        "apres", "quand", "lorsque", "suite",
    }
)  # fmt: skip


def find_unknown_words(
    texts: list[str], user_glossary: dict[str, str], ignored_words: frozenset[str] = frozenset()
) -> list[tuple[str, int]]:
    """(word, how many times it was found) of the texts' unknown words, most frequent first, then alphabetically."""
    found_counts = Counter(
        piece
        for text in texts
        for piece in cut_pieces(text)
        if len(piece) >= SHORTEST_WORD and piece not in FRENCH_LITTLE_WORDS and piece not in ignored_words
    )
    unknown_counts = [(word, count) for word, count in found_counts.items() if not is_known_word(word, user_glossary)]
    return sorted(unknown_counts, key=lambda word_count: (-word_count[1], word_count[0]))
