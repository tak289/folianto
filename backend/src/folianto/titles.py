"""Readable document titles.

PDF title metadata is often useless: empty, a placeholder ("Untitled"), the name of the
layout file it was printed from, or an article number. Such titles are replaced by a title
derived from the file name. The metadata title itself is kept as it is.
"""

import re

# Titles that only name the kind of document, compared case-insensitively.
GENERIC_TITLES = frozenset(
    {
        "betriebsanleitung",
        "bedienungsanleitung",
        "datasheet",
        "datenblatt",
        "document",
        "dokument",
        "druck",
        "gebrauchsanleitung",
        "gebrauchsanweisung",
        "handbuch",
        "instruction manual",
        "instructions",
        "kurzanleitung",
        "manual",
        "owner's manual",
        "print",
        "quick start guide",
        "service manual",
        "title",
        "unbenannt",
        "untitled",
        "untitled document",
        "user guide",
        "user manual",
    }
)

# Words of print shops' layout tools ("manual", "outlined", "untitled", "contents").
PRODUCTION_WORDS = ("说明书", "转曲", "未命名", "目录")

# Prefixes that PDF printers put in front of a file name.
PRINTER_PREFIXES = ("microsoft word - ", "microsoft powerpoint - ", "microsoft excel - ")

FILE_NAME = re.compile(
    r"\.(ai|book|cdr|docx?|eps|fm|indd|odt|p65|pdf|pmd|pptx?|psd|qxd|qxp|rtf|txt|xlsx?)$",
    re.IGNORECASE,
)
ARTICLE_NUMBER = re.compile(r"\d{6,}")
MIN_LETTERS = 3


def is_junk_title(title: str | None) -> bool:
    """True if a metadata title says nothing about the document."""
    title = " ".join((title or "").split())
    folded = title.casefold()
    return (
        sum(character.isalpha() for character in title) < MIN_LETTERS
        or folded in GENERIC_TITLES
        or folded.startswith(PRINTER_PREFIXES)
        or "://" in title
        or "_" in title
        or FILE_NAME.search(title) is not None
        or ARTICLE_NUMBER.search(title) is not None
        or any(word in title.replace(" ", "") for word in PRODUCTION_WORDS)
        # A single word with digits is a model or article number, not a title.
        or (" " not in title and any(character.isdigit() for character in title))
    )


def title_from_path(path: str) -> str:
    """A title made from a file name: without extension, separators turned into spaces."""
    name = path.rsplit("/", 1)[-1]
    stem, dot, extension = name.rpartition(".")
    if not dot or not stem or "/" in extension:
        stem = name
    words = stem.replace("_", " ")
    if " " not in stem and "_" not in stem:
        # Hyphens are the separators only when there is no other.
        words = words.replace("-", " ")
    return " ".join(words.split()) or name


def display_title(metadata_title: str | None, path: str) -> str:
    """The metadata title if it is meaningful, otherwise a title from the file name."""
    if is_junk_title(metadata_title):
        return title_from_path(path)
    return " ".join((metadata_title or "").split())
