"""Language detection and the matching PostgreSQL text search configuration."""

from functools import cache

from py3langid.langid import MODEL_FILE, LanguageIdentifier

# ISO 639-1 code -> built-in PostgreSQL text search configuration.
SEARCH_CONFIGS = {
    "ar": "arabic", "ca": "catalan", "da": "danish", "de": "german", "el": "greek",
    "en": "english", "es": "spanish", "eu": "basque", "fi": "finnish", "fr": "french",
    "ga": "irish", "hi": "hindi", "hu": "hungarian", "hy": "armenian", "id": "indonesian",
    "it": "italian", "lt": "lithuanian", "ne": "nepali", "nl": "dutch", "no": "norwegian",
    "pt": "portuguese", "ro": "romanian", "ru": "russian", "sr": "serbian", "sv": "swedish",
    "ta": "tamil", "tr": "turkish", "yi": "yiddish",
}  # fmt: skip

# Further common languages that are recognised but searched without stemming.
OTHER_LANGUAGES = ("bg", "cs", "et", "hr", "ja", "ko", "lv", "pl", "sk", "sl", "uk", "zh")

FALLBACK_CONFIG = "simple"
MIN_TEXT_LENGTH = 50


@cache
def _identifier() -> LanguageIdentifier:
    """The language model, limited to the languages above.

    The full model knows 97 languages, some of them rare; on short or mixed technical texts it
    often picks one of those (e.g. a Creole for a multilingual manual).
    """
    identifier = LanguageIdentifier.from_model_file(MODEL_FILE)
    known = set(identifier.labels)
    identifier.set_languages([c for c in (*SEARCH_CONFIGS, *OTHER_LANGUAGES) if c in known])
    return identifier


def detect_language(text: str) -> str | None:
    """Return the ISO 639-1 code of the main language of ``text``, or None if too short."""
    sample = " ".join(text.split())[:20000]
    if len(sample) < MIN_TEXT_LENGTH:
        return None
    code, _score = _identifier().classify(sample)
    return str(code)


def search_config(language: str | None) -> str:
    """Return the PostgreSQL text search configuration for a language code."""
    return SEARCH_CONFIGS.get(language or "", FALLBACK_CONFIG)
